"""End-to-end checks for task validation, inference, resume and scoring."""

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from datajevbench.core import CriticalInferenceError, read_json, run_evaluation, score_run, sha256, validate_response, verify_assets
from datajevbench.contract_v05 import score_predictions


def task(iid, expected, subset):
    return {"id": iid, "family": "policy", "state": "Read this whole state.",
            "question": {"type": "choice", "instructions": "Choose.",
                         "criteria": {"A": "first", "B": "second"}},
            "labels": ["A", "B"], "expected": expected, "split": "public", "group": None,
            "provenance": {"subset": subset}}


class PipelineTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        release = self.root / "releases" / "v0.5"
        release.mkdir(parents=True)
        self.dataset = self.root / "tasks.jsonl"
        self.inputs = self.root / "inputs.jsonl"
        tasks = [task("one", "A", "D1"), task("two", "B", "D2")]
        inputs = [{key: row[key] for key in ("id", "state", "question", "labels")} for row in tasks]
        for path, rows in ((self.dataset, tasks), (self.inputs, inputs)):
            path.write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")
        manifest = {"version": "0.5", "records": 2, "by_subset": {"D1": 1, "D2": 1},
                    "files": {"data-jevbench-v0.5.jsonl": {"sha256": sha256(self.dataset)},
                              "inputs.jsonl": {"sha256": sha256(self.inputs)},
                              "contract.py": {"sha256": self.assets_scorer_sha()}}}
        self.manifest = release / "manifest.json"
        self.manifest.write_text(json.dumps(manifest), encoding="utf-8")
        self.assets = verify_assets(self.dataset, self.inputs, self.manifest)
        self.identity = {"model_id": "toy", "model_revision": "r1", "backend": "toy-python",
                         "backend_revision": "r1", "engine": "test:Toy", "engine_options": {},
                         "settings": {"prompt": "toy"}}

    @staticmethod
    def assets_scorer_sha():
        from datajevbench.core import SCORER
        return sha256(SCORER)

    def tearDown(self):
        self.temp.cleanup()

    def test_gold_free_run_resume_score(self):
        seen = []
        attempts = {"two": 0}

        def engine(request):
            self.assertEqual(set(request), {"id", "state", "question", "labels"})
            seen.append(request["id"])
            if request["id"] == "two":
                attempts["two"] += 1
                if attempts["two"] == 1:
                    raise RuntimeError("temporary failure")
                return {"answer": "B", "probabilities": {"A": 0.2, "B": 0.8}}
            return {"answer": "A", "probabilities": {"A": 0.6, "B": 0.4}}

        run_dir = self.root / "run"
        first = run_evaluation(self.assets, run_dir, engine, self.identity)
        self.assertEqual(first["valid"], 1)
        score = score_run(self.assets, run_dir)
        self.assertTrue(score["complete"])
        self.assertEqual(score["overall"]["accuracy"], 0.5)
        self.assertIsNone(score["overall"]["ece"])
        second = run_evaluation(self.assets, run_dir, engine, self.identity, resume=True)
        self.assertEqual(second["valid"], 2)
        self.assertEqual(seen, ["one", "two", "two"])
        score = score_run(self.assets, run_dir)
        self.assertEqual(score["overall"]["accuracy"], 1.0)
        self.assertIsNotNone(score["overall"]["ece"])
        self.assertEqual(set(score["by_subset"]), {"D1", "D2"})

    def test_tampering_and_invalid_probabilities_rejected(self):
        request = self.assets["inputs"][0]
        with self.assertRaises(ValueError):
            validate_response(request, {"answer": "A", "probabilities": {"A": 1.0}})
        with self.assertRaises(ValueError):
            validate_response(request, {"answer": "A", "probabilities": {"A": 0.2, "B": 0.8}})
        original = self.inputs.read_text(encoding="utf-8")
        self.inputs.write_text(original.replace('"id": "one"', '"id": "changed"', 1), encoding="utf-8")
        with self.assertRaises(ValueError):
            verify_assets(self.dataset, self.inputs, self.manifest)

    def test_probability_sum_tolerance_and_original_values(self):
        request = self.assets["inputs"][0]
        rounded = {"answer": "A", "probabilities": {"A": 0.600017, "B": 0.4}}
        prediction = validate_response(request, rounded)
        self.assertEqual(prediction["probabilities"], rounded["probabilities"])
        from datajevbench.contract_v05 import score_predictions
        direct = score_predictions([self.assets["tasks"][0]], [prediction])
        self.assertEqual(direct["correct"], 1)
        self.assertAlmostEqual(direct["brier"], (0.600017 - 1) ** 2 + 0.4 ** 2)
        run_dir = self.root / "rounded-run"
        run_evaluation(self.assets, run_dir, lambda _: rounded, self.identity, limit=1)
        score = score_run(self.assets, run_dir)
        self.assertEqual(score["release"], "0.5")
        self.assertEqual(score["overall"]["correct"], 1)
        for a in (0.6011, 0.59):
            invalid = {"answer": "A", "probabilities": {"A": a, "B": 0.4}}
            with self.assertRaises(ValueError):
                validate_response(request, invalid)
            with self.assertRaises(ValueError):
                score_predictions([self.assets["tasks"][0]], [{"id": request["id"], **invalid}])

    def test_scorer_hash_binds_score_and_resume(self):
        run_dir = self.root / "old-scorer"
        engine = lambda _: {"answer": "A"}
        run_evaluation(self.assets, run_dir, engine, self.identity)
        metadata = read_json(run_dir / "environment.json")
        metadata["scorer_sha256"] = "0" * 64
        (run_dir / "environment.json").write_text(json.dumps(metadata), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "scorer_sha256"):
            score_run(self.assets, run_dir)
        with self.assertRaises(ValueError):
            run_evaluation(self.assets, run_dir, engine, self.identity, resume=True)

    def test_fatal_backend_error_stops_run(self):
        def engine(request):
            if request["id"] == "two":
                raise CriticalInferenceError("returned model changed")
            return {"answer": "A"}

        run_dir = self.root / "fatal-run"
        with self.assertRaises(CriticalInferenceError):
            run_evaluation(self.assets, run_dir, engine, self.identity)
        score = score_run(self.assets, run_dir)
        self.assertTrue(score["complete"])
        self.assertEqual(score["fatal_errors"], 1)

    def test_diagnostic_limit_is_preserved_on_resume(self):
        run_dir = self.root / "smoke"
        result = run_evaluation(self.assets, run_dir, lambda _: {"answer": "A"}, self.identity, limit=1)
        self.assertEqual(result["total"], 1)
        self.assertFalse(score_run(self.assets, run_dir)["complete"])
        with self.assertRaises(ValueError):
            run_evaluation(self.assets, run_dir, lambda _: {"answer": "A"}, self.identity, resume=True)

    def test_resume_checks_saved_prediction_before_retrying(self):
        run_dir = self.root / "inconsistent-run"
        log = run_dir / "results.jsonl"

        def interrupted(request):
            if request["id"] == "two":
                raise KeyboardInterrupt
            return {"answer": "A"}

        with self.assertRaises(KeyboardInterrupt):
            run_evaluation(self.assets, run_dir, interrupted, self.identity)
        event = json.loads(log.read_bytes())
        event["prediction"]["answer"] = "B"
        original = json.dumps(event).encode() + b'\n{"id":"two"'
        log.write_bytes(original)

        with self.assertRaisesRegex(ValueError, "Saved prediction differs"):
            run_evaluation(self.assets, run_dir, lambda request: self.fail(request["id"]), self.identity, resume=True)
        self.assertEqual(log.read_bytes(), original)

    def test_score_rejects_records_outside_the_diagnostic_limit(self):
        run_dir = self.root / "mixed-diagnostic-run"
        run_evaluation(self.assets, run_dir, lambda _: {"answer": "A"}, self.identity)
        environment = run_dir / "environment.json"
        metadata = read_json(environment)
        metadata["limit"] = 1
        environment.write_text(json.dumps(metadata), encoding="utf-8")

        for write in (True, False):
            with self.subTest(write=write), self.assertRaisesRegex(ValueError, "unknown id or status"):
                score_run(self.assets, run_dir, write=write)
        self.assertFalse((run_dir / "scores.json").exists())

    def test_resume_and_score_reject_attempts_after_success(self):
        run_dir = self.root / "duplicate-confirmed-result"
        log = run_dir / "results.jsonl"
        run_evaluation(self.assets, run_dir, lambda _: {"answer": "A"}, self.identity)
        committed = log.read_bytes()
        previous = json.loads(committed.splitlines()[0])
        for status in ("ok", "error"):
            with self.subTest(status=status):
                extra = {**previous, "attempt": 2, "status": status}
                if status == "error":
                    extra.pop("prediction")
                    extra.pop("raw_output")
                    extra["error"] = "result imported from another journal"
                invalid = committed + json.dumps(extra).encode() + b"\n"
                log.write_bytes(invalid)
                for write in (True, False):
                    with self.assertRaisesRegex(ValueError, "after success"):
                        score_run(self.assets, run_dir, write=write)
                with self.assertRaisesRegex(ValueError, "after success"):
                    run_evaluation(self.assets, run_dir, lambda _: self.fail("engine called"),
                                   self.identity, resume=True)
                self.assertEqual(log.read_bytes(), invalid)
                self.assertFalse((run_dir / "scores.json").exists())

    def test_score_checks_request_hash_of_superseded_attempts(self):
        run_dir = self.root / "mismatched-retry-history"
        log = run_dir / "results.jsonl"
        visited = set()

        def retry(request):
            if request["id"] not in visited:
                visited.add(request["id"])
                raise RuntimeError("retry required")
            return {"answer": "A"}

        run_evaluation(self.assets, run_dir, retry, self.identity)
        run_evaluation(self.assets, run_dir, retry, self.identity, resume=True)
        self.assertEqual(score_run(self.assets, run_dir)["overall"]["valid"], 2)
        scores = run_dir / "scores.json"
        prior_scores = scores.read_bytes()
        rows = log.read_bytes().splitlines(keepends=True)
        first = json.loads(rows[0])
        first["input_sha256"] = "0" * 64
        invalid = json.dumps(first).encode() + b"\n" + b"".join(rows[1:])
        log.write_bytes(invalid)
        for write in (True, False):
            with self.subTest(write=write), self.assertRaisesRegex(ValueError, "Request hash differs"):
                score_run(self.assets, run_dir, write=write)
        self.assertEqual(scores.read_bytes(), prior_scores)
        self.assertEqual(log.read_bytes(), invalid)

    def test_resume_repairs_partial_utf8_result_and_retains_committed_attempt(self):
        run_dir = self.root / "interrupted"
        log = run_dir / "results.jsonl"

        def interrupted(request):
            if request["id"] == "two":
                raise KeyboardInterrupt
            return {"answer": "A"}

        with self.assertRaises(KeyboardInterrupt):
            run_evaluation(self.assets, run_dir, interrupted, self.identity)
        committed = log.read_bytes()
        partial = b'{"id":"two","error":"\xe4\xb8'
        log.write_bytes(committed + partial)
        with self.assertRaises(ValueError):
            score_run(self.assets, run_dir)

        seen = []

        def resumed(request):
            seen.append(request["id"])
            return {"answer": "B"}

        result = run_evaluation(self.assets, run_dir, resumed, self.identity, resume=True)
        self.assertEqual(result["discarded_partial_result_bytes"], len(partial))
        self.assertEqual(seen, ["two"])
        self.assertTrue(log.read_bytes().startswith(committed))
        self.assertEqual(score_run(self.assets, run_dir)["overall"]["accuracy"], 1.0)

    def test_resume_preserves_valid_result_without_final_newline(self):
        run_dir = self.root / "unterminated"
        log = run_dir / "results.jsonl"

        def interrupted(request):
            if request["id"] == "two":
                raise KeyboardInterrupt
            return {"answer": "A"}

        with self.assertRaises(KeyboardInterrupt):
            run_evaluation(self.assets, run_dir, interrupted, self.identity)
        committed = log.read_bytes().rstrip(b"\r\n")
        log.write_bytes(committed)
        result = run_evaluation(self.assets, run_dir, lambda _: {"answer": "B"}, self.identity, resume=True)
        self.assertNotIn("discarded_partial_result_bytes", result)
        self.assertTrue(log.read_bytes().startswith(committed))
        self.assertEqual(score_run(self.assets, run_dir)["overall"]["accuracy"], 1.0)

    def test_resume_does_not_repair_a_framed_error_or_wrong_request_digest(self):
        run_dir = self.root / "invalid"
        log = run_dir / "results.jsonl"
        run_evaluation(self.assets, run_dir, lambda _: {"answer": "A"}, self.identity)
        committed = log.read_bytes()
        finished = json.loads(committed.splitlines()[0])
        finished["input_sha256"] = "0" * 64
        for invalid, error in ((committed + b'{"id":\n', "invalid JSON"),
                               (json.dumps(finished).encode() + b'\n{"id":', "Request hash differs")):
            with self.subTest(error=error):
                log.write_bytes(invalid)
                with self.assertRaisesRegex(ValueError, error):
                    run_evaluation(self.assets, run_dir, lambda _: self.fail("engine called"), self.identity, resume=True)
                self.assertEqual(log.read_bytes(), invalid)

    def test_active_writer_rejects_another_run_or_score(self):
        run_dir = self.root / "active"
        checked = []

        def engine(request):
            if not checked:
                with self.assertRaisesRegex(ValueError, "Run directory is already in use"):
                    run_evaluation(self.assets, run_dir, lambda _: self.fail("duplicate request"),
                                   self.identity, resume=True)
                with self.assertRaisesRegex(ValueError, "Run directory is already in use"):
                    score_run(self.assets, run_dir)
                checked.append(True)
            return {"answer": "A"}

        self.assertEqual(run_evaluation(self.assets, run_dir, engine, self.identity)["valid"], 2)
        self.assertEqual(checked, [True])
        self.assertTrue(score_run(self.assets, run_dir)["complete"])

    def test_read_only_score_hashes_its_snapshot(self):
        run_dir = self.root / "read-only"
        run_evaluation(self.assets, run_dir, lambda _: {"answer": "A"}, self.identity, limit=1)
        results = run_dir / "results.jsonl"
        previous_sha = sha256(results)

        def score_while_appending(*args):
            with results.open("ab") as stream:
                stream.write(b"\n")
            return score_predictions(*args)

        with patch("datajevbench.core.score_predictions", side_effect=score_while_appending):
            report = score_run(self.assets, run_dir, write=False)
        self.assertEqual(report["results_sha256"], previous_sha)
        self.assertNotEqual(report["results_sha256"], sha256(results))
        self.assertFalse((run_dir / "scores.json").exists())

    def test_streamed_score_preserves_exact_journal_bytes(self):
        run_dir = self.root / "mixed-newlines"
        run_evaluation(self.assets, run_dir, lambda _: {"answer": "A", "trace": "算" * 8192}, self.identity)
        results = run_dir / "results.jsonl"
        rows = results.read_bytes().splitlines()
        results.write_bytes(b"\r".join((rows[0], b"\t", rows[1])) + b"\r\n")
        previous_sha = sha256(results)
        read_only = score_run(self.assets, run_dir, write=False)
        persisted = score_run(self.assets, run_dir)
        self.assertEqual(read_only, persisted)
        self.assertEqual(persisted["results_sha256"], previous_sha)
        self.assertEqual(persisted["overall"]["valid"], 2)

    def test_read_only_score_excludes_appends_during_validation(self):
        from datajevbench.core import _verify_predictions

        run_dir = self.root / "append-during-score"
        run_evaluation(self.assets, run_dir, lambda _: {"answer": "A", "trace": "x" * 32768}, self.identity)
        results = run_dir / "results.jsonl"
        previous_sha = sha256(results)
        appended = False

        def validate_then_append(*args, **kwargs):
            nonlocal appended
            if not appended:
                with results.open("ab") as stream:
                    stream.write(b'{"id":"unknown"}\n')
                appended = True
            return _verify_predictions(*args, **kwargs)

        with patch("datajevbench.core._verify_predictions", side_effect=validate_then_append):
            report = score_run(self.assets, run_dir, write=False)
        self.assertTrue(appended)
        self.assertEqual(report["results_sha256"], previous_sha)
        self.assertEqual(report["overall"]["valid"], 2)
        with self.assertRaisesRegex(ValueError, "unknown id or status"):
            score_run(self.assets, run_dir)


if __name__ == "__main__":
    unittest.main()
