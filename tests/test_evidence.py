"""Recompute bundled compact predictions and bind them to published entries."""

import hashlib
import json
from pathlib import Path
import unittest

from datajevbench.contract_v05 import score_predictions
from datajevbench.core import verify_assets


ROOT = Path(__file__).resolve().parents[1]


class EvidenceTest(unittest.TestCase):
    def test_bundled_predictions_reproduce_published_scores(self):
        board = json.loads((ROOT / "results/leaderboard.json").read_text())
        assets = verify_assets(ROOT / "benchmark/records.jsonl", ROOT / "benchmark/inputs.jsonl")
        tasks = assets["tasks"]
        by_id = {task["id"]: task for task in tasks}
        reviewed = [row for row in board["entries"] if "predictions_path" in row["evidence"]]
        self.assertTrue(reviewed)
        for row in reviewed:
            with self.subTest(model=row["id"]):
                evidence = row["evidence"]
                path = ROOT / evidence["predictions_path"]
                self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(), evidence["predictions_sha256"])
                saved = json.loads(path.read_text())
                self.assertEqual(saved["schema"], "datajevbench.compact_evidence.v1")
                self.assertEqual(saved["inference"]["model_revision"], row["model_revision"])
                self.assertEqual(saved["inference"]["model_repo"], row["model_id"])
                self.assertEqual(saved["inference"], row["settings"])
                self.assertEqual(saved["evaluated_at"], row["evaluated_at"])
                for field in ("dataset_sha256", "inputs_sha256", "scorer_sha256"):
                    self.assertEqual(saved["benchmark"][field], assets[field])
                    self.assertEqual(evidence[field], assets[field])
                records = saved["predictions"]
                self.assertEqual(len(records), len(tasks))
                self.assertEqual({p["id"] for p in records}, set(by_id))
                predictions = []
                for record in records:
                    self.assertEqual(set(record), {"id", "answer", "probabilities"})
                    labels = by_id[record["id"]]["labels"]
                    self.assertEqual(len(record["probabilities"]), len(labels))
                    predictions.append({"id": record["id"], "answer": record["answer"],
                                        "probabilities": dict(zip(labels, record["probabilities"]))})
                for subset in ("overall", *row["by_subset"]):
                    selected = tasks if subset == "overall" else [
                        t for t in tasks if t["provenance"]["subset"] == subset]
                    ids = {task["id"] for task in selected}
                    actual = score_predictions(selected, [p for p in predictions if p["id"] in ids])
                    expected = row["overall"] if subset == "overall" else row["by_subset"][subset]
                    self.assertEqual(expected, saved["overall"] if subset == "overall" else saved["by_subset"][subset])
                    for metric, value in expected.items():
                        if metric in ("ece", "brier"):
                            self.assertAlmostEqual(actual[metric], value, delta=1e-12)
                        else:
                            self.assertEqual(actual[metric], value)


if __name__ == "__main__":
    unittest.main()
