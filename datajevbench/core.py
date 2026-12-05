"""Pinned DataJevBench v0.5 task checks, model runs and scoring."""

from __future__ import annotations

import copy
import errno
import hashlib
import importlib
import io
import json
import math
import os
import time
from collections import Counter
from collections.abc import Callable
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

from .contract_v05 import PROBABILITY_SUM_ABS_TOL, model_input, score_predictions, validate


ROOT = Path(__file__).resolve().parents[1]
RELEASE_VERSION = "0.5"
RELEASE = ROOT / "releases" / "v0.5"
if not (RELEASE / "manifest.json").is_file():
    RELEASE = Path(__file__).with_name("_data")
SCORER = Path(__file__).with_name("contract_v05.py")


class CriticalInferenceError(RuntimeError):
    """A model or service failure that stops the run."""

    def __init__(self, message: str, attempts: list[dict] | None = None):
        super().__init__(message)
        self.attempts = attempts or []


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def json_hash(value: object) -> str:
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True,
                                     separators=(",", ":"), allow_nan=False).encode()).hexdigest()


def read_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def read_jsonl(path: Path) -> list[dict]:
    with path.open(encoding="utf-8") as stream:
        return list(_jsonl_rows(stream, path))


def _jsonl_rows(stream, path: Path):
    for line_no, line in enumerate(stream, 1):
        if not line.strip():
            continue
        try:
            row = json.loads(line)
        except json.JSONDecodeError as exc:
            raise ValueError(f"{path}:{line_no}: invalid JSON") from exc
        if not isinstance(row, dict):
            raise ValueError(f"{path}:{line_no}: expected object")
        yield row


def write_json(path: Path, value: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".tmp")
    temporary.write_text(json.dumps(value, ensure_ascii=False, indent=2,
                                    sort_keys=True, allow_nan=False) + "\n", encoding="utf-8")
    temporary.replace(path)


def verify_assets(dataset: Path, inputs: Path, manifest_path: Path = RELEASE / "manifest.json") -> dict:
    manifest = read_json(manifest_path)
    for path, name in ((dataset, "data-jevbench-v0.5.jsonl"), (inputs, "inputs.jsonl")):
        expected = manifest["files"][name]["sha256"]
        if sha256(path) != expected:
            raise ValueError(f"{name}: SHA256 differs from v0.5 task release")
    if manifest_path == RELEASE / "manifest.json" and sha256(SCORER) != manifest["files"]["contract.py"]["sha256"]:
        raise ValueError("Bundled v0.5 scorer differs from the release manifest")

    tasks, requests = read_jsonl(dataset), read_jsonl(inputs)
    if len(tasks) != manifest["records"] or len(requests) != len(tasks):
        raise ValueError("Dataset/input row count differs from the release")
    task_ids = set()
    subset_counts = Counter()
    for task in tasks:
        validate(task)
        if task["id"] in task_ids:
            raise ValueError(f"Duplicate task id: {task['id']}")
        task_ids.add(task["id"])
        subset_counts[task["provenance"]["subset"]] += 1
    if dict(subset_counts) != manifest["by_subset"]:
        raise ValueError("Subset counts differ from release manifest")
    request_ids = set()
    by_id = {task["id"]: task for task in tasks}
    for request in requests:
        if set(request) != {"id", "state", "question", "labels"}:
            raise ValueError("Model input contains extra or missing fields")
        iid = request["id"]
        if iid in request_ids or iid not in by_id:
            raise ValueError(f"Duplicate or unknown input id: {iid}")
        request_ids.add(iid)
        if request != model_input(by_id[iid]):
            raise ValueError(f"Input differs from gold-free projection: {iid}")
    if "publication" in manifest:
        from .publication import validate_publication
        validate_publication(tasks, requests, manifest["publication"])
    return {"tasks": tasks, "inputs": requests, "manifest": manifest,
            "dataset_sha256": sha256(dataset), "inputs_sha256": sha256(inputs),
            "scorer_sha256": sha256(SCORER)}


def validate_response(request: dict, output: object) -> dict:
    if not isinstance(output, dict) or "answer" not in output:
        raise ValueError("Engine must return an object with answer")
    answer = str(output["answer"])
    labels = request["labels"]
    if answer not in labels:
        raise ValueError("Answer is not an allowed label")
    prediction = {"id": request["id"], "answer": answer}
    if "probabilities" in output and output["probabilities"] is not None:
        probs = output["probabilities"]
        if not isinstance(probs, dict) or set(probs) != set(labels):
            raise ValueError("Probabilities must cover every label")
        if any(type(p) not in (float, int) or not math.isfinite(p) or not 0 <= p <= 1 for p in probs.values()):
            raise ValueError("Probabilities must be finite numbers in [0, 1]")
        if not math.isclose(sum(probs.values()), 1, rel_tol=0.0, abs_tol=PROBABILITY_SUM_ABS_TOL):
            raise ValueError("Probabilities must sum to one")
        if answer != min(probs, key=lambda key: (-probs[key], key)):
            raise ValueError("Answer and probability argmax disagree")
        prediction["probabilities"] = probs
    return prediction


def load_engine(spec: str, options: dict):
    if ":" not in spec:
        raise ValueError("Engine must use module:factory syntax")
    module_name, attribute = spec.split(":", 1)
    factory = getattr(importlib.import_module(module_name), attribute)
    engine = factory(**options)
    if not callable(engine):
        raise TypeError("Engine factory must return a callable")
    return engine


def latest_events(path: Path, known_ids: set[str], *,
                  request_hashes: dict[str, str] | None = None) -> dict[str, dict]:
    return _index_events(read_jsonl(path) if path.exists() else (), known_ids, request_hashes)


def _index_events(events, known_ids: set[str],
                  request_hashes: dict[str, str] | None = None, *,
                  retain: Callable[[dict], dict] | None = None) -> dict[str, dict]:
    latest = {}
    for event in events:
        iid = event.get("id")
        if iid not in known_ids or event.get("status") not in {"ok", "error"}:
            raise ValueError("Run log contains an unknown id or status")
        if request_hashes is not None and event.get("input_sha256") != request_hashes[iid]:
            raise ValueError(f"Request hash differs for {iid}")
        previous = latest.get(iid, {})
        attempt = event.get("attempt")
        if type(attempt) is not int or attempt != previous.get("attempt", 0) + 1:
            raise ValueError(f"Run log attempt sequence invalid for {iid}")
        if previous.get("status") == "ok":
            raise ValueError(f"Run log contains an attempt after success for {iid}")
        latest[iid] = retain(event) if retain is not None else event
    return latest


class _JournalSnapshot(io.RawIOBase):
    """Stream and hash the prefix present when a run log is opened."""

    def __init__(self, stream):
        super().__init__()
        self.stream = stream
        self.remaining = os.fstat(stream.fileno()).st_size
        self.digest = hashlib.sha256()

    def readable(self):
        return True

    def readinto(self, buffer):
        if not self.remaining or not buffer:
            return 0
        chunk = memoryview(buffer)[:self.remaining]
        size = self.stream.readinto(chunk)
        if not size:
            raise ValueError("Run log was truncated while scoring")
        self.digest.update(chunk[:size])
        self.remaining -= size
        return size


def _read_scores(path: Path, requests: dict[str, dict], identity: dict,
                 request_hashes: dict[str, str]) -> tuple[dict[str, dict], str]:
    def retain(event):
        summary = {key: event[key] for key in ("status", "attempt")}
        summary["fatal"] = bool(event.get("fatal"))
        if event["status"] == "ok":
            predictions, identities = _verify_predictions({event["id"]: event}, requests, identity)
            summary["prediction"] = predictions[0]
            if identities:
                summary["service_identity"] = identities[0]
        return summary

    with path.open("rb") as stream:
        snapshot = _JournalSnapshot(stream)
        with io.TextIOWrapper(io.BufferedReader(snapshot), encoding="utf-8") as text:
            latest = _index_events(
                _jsonl_rows(text, path), set(requests), request_hashes, retain=retain,
            )
    return latest, snapshot.digest.hexdigest()


def _read_resume_log(stream, path: Path, request_hashes: dict[str, str]):
    """Read the journal before deciding whether its final bytes are appendable."""
    stream.seek(0)
    bad_tail = 0
    needs_newline = False

    def records():
        nonlocal bad_tail, needs_newline
        for line_no, raw in enumerate(stream, 1):
            needs_newline = not raw.endswith(b"\n")
            try:
                line = raw.decode("utf-8")
                if not line.strip():
                    continue
                event = json.loads(line)
            except (UnicodeDecodeError, json.JSONDecodeError) as exc:
                if needs_newline:
                    bad_tail = len(raw)
                    return
                raise ValueError(f"{path}:{line_no}: invalid JSON") from exc
            if not isinstance(event, dict):
                raise ValueError(f"{path}:{line_no}: expected object")
            yield event

    latest = _index_events(records(), set(request_hashes), request_hashes)
    return latest, bad_tail, needs_newline


@contextmanager
def _run_directory_lock(directory: Path):
    # Keep the same file after closing so another process cannot lock an old inode.
    with (directory / ".run.lock").open("a+b") as stream:
        try:
            if os.name == "nt":
                import msvcrt

                stream.seek(0)
                msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl

                fcntl.flock(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            if exc.errno in {errno.EACCES, errno.EAGAIN}:
                raise ValueError(f"Run directory is already in use: {directory}") from exc
            raise
        yield


def _validate_limit(limit: int | None, task_count: int) -> None:
    if limit is not None and (type(limit) is not int or limit < 1):
        raise ValueError("limit must be a positive integer")
    if limit is not None and limit >= task_count:
        raise ValueError("Diagnostic limit must be smaller than the full task set")


def run_evaluation(assets: dict, out: Path, engine, identity: dict, resume: bool = False,
                   limit: int | None = None, *, prepare_engine: Callable[[], None] | None = None) -> dict:
    _validate_limit(limit, len(assets["inputs"]))
    out.mkdir(parents=True, exist_ok=True)
    with _run_directory_lock(out):
        return _run_evaluation(assets, out, engine, identity, resume, limit, prepare_engine)


def _run_evaluation(assets: dict, out: Path, engine, identity: dict, resume: bool,
                    limit: int | None, prepare_engine) -> dict:
    metadata_path, results_path = out / "environment.json", out / "results.jsonl"
    metadata = {"schema": "datajevbench.run.v1", "release": RELEASE_VERSION,
                "dataset_sha256": assets["dataset_sha256"], "inputs_sha256": assets["inputs_sha256"],
                "scorer_sha256": assets["scorer_sha256"], "identity": identity}
    if limit is not None:
        metadata["limit"] = limit
    existing_run = metadata_path.exists()
    if existing_run:
        if not resume or read_json(metadata_path) != metadata:
            raise ValueError("Run directory exists; use --resume with identical identity and assets")
    elif results_path.exists():
        raise ValueError("Run log exists without environment.json")
    else:
        if prepare_engine is not None:
            prepare_engine()
        write_json(metadata_path, metadata)
    selected = assets["inputs"] if limit is None else assets["inputs"][:limit]
    requests = {request["id"]: request for request in selected}
    request_hashes = {iid: json_hash(request) for iid, request in requests.items()}
    newline = os.linesep.encode("ascii")
    with results_path.open("a+b") as stream:
        latest, bad_tail, needs_newline = (
            _read_resume_log(stream, results_path, request_hashes) if resume else ({}, 0, False)
        )
        if latest:
            _verify_predictions(latest, requests, identity, engine=engine)
        pinned = [event["raw_output"]["_service_identity"] for event in latest.values()
                  if event["status"] == "ok" and isinstance(event.get("raw_output"), dict)
                  and "_service_identity" in event["raw_output"]]
        if pinned:
            if len({json_hash(value) for value in pinned}) != 1:
                raise ValueError("Run log contains multiple service identities")
            if hasattr(engine, "bind_identity"):
                engine.bind_identity(pinned[0])
        pending = [request for request in selected if latest.get(request["id"], {}).get("status") != "ok"]
        if existing_run and pending and prepare_engine is not None:
            prepare_engine()
        if bad_tail:
            stream.truncate(stream.tell() - bad_tail)
        elif needs_newline:
            stream.write(newline)
        if bad_tail or needs_newline:
            stream.flush()
        for request in pending:
            iid = request["id"]
            start = time.perf_counter()
            event = {"id": iid, "attempt": latest.get(iid, {}).get("attempt", 0) + 1,
                     "input_sha256": request_hashes[iid], "started_utc": datetime.now(timezone.utc).isoformat()}
            critical_error = None
            try:
                output = engine(copy.deepcopy(request))
                prediction = validate_response(request, output)
                json.dumps(output, ensure_ascii=False, allow_nan=False)
                event.update({"status": "ok", "prediction": prediction, "raw_output": output})
            except Exception as exc:
                event.update({"status": "error", "error": f"{type(exc).__name__}: {exc}"})
                if getattr(exc, "attempts", None):
                    event["transport_attempts"] = exc.attempts
                if isinstance(exc, CriticalInferenceError):
                    critical_error = exc
                    event["fatal"] = True
            event["wall_ms"] = round((time.perf_counter() - start) * 1000, 3)
            event["completed_utc"] = datetime.now(timezone.utc).isoformat()
            stream.write(json.dumps(event, ensure_ascii=False, allow_nan=False).encode("utf-8") + newline)
            stream.flush()
            latest[iid] = event
            if critical_error is not None:
                raise critical_error
    result = {"attempted": len(latest), "valid": sum(event["status"] == "ok" for event in latest.values()),
              "total": len(selected), "results": str(results_path)}
    if bad_tail:
        result["discarded_partial_result_bytes"] = bad_tail
    return result


def score_run(assets: dict, run_dir: Path, write: bool = True) -> dict:
    if write:
        with _run_directory_lock(run_dir):
            return _score_run(assets, run_dir, write=True)
    return _score_run(assets, run_dir, write=False)


def _score_run(assets: dict, run_dir: Path, write: bool) -> dict:
    metadata_path, results_path = run_dir / "environment.json", run_dir / "results.jsonl"
    metadata_bytes = metadata_path.read_bytes()
    metadata = json.loads(metadata_bytes.decode("utf-8"))
    if metadata.get("schema") != "datajevbench.run.v1" or metadata.get("release") != RELEASE_VERSION:
        raise ValueError("Unsupported run metadata")
    for field in ("dataset_sha256", "inputs_sha256", "scorer_sha256"):
        if metadata.get(field) != assets[field]:
            raise ValueError(f"Run {field} differs from verified release")
    limit = metadata.get("limit")
    _validate_limit(limit, len(assets["inputs"]))
    requests = {row["id"]: row for row in assets["inputs"][:limit]}
    request_hashes = {iid: json_hash(request) for iid, request in requests.items()}
    latest, results_sha256 = _read_scores(results_path, requests, metadata["identity"], request_hashes)
    predictions = [event["prediction"] for event in latest.values() if event["status"] == "ok"]
    service_identities = [event["service_identity"] for event in latest.values() if "service_identity" in event]
    _validate_service_identities(service_identities)
    tasks = assets["tasks"]
    overall = score_predictions(tasks, predictions)
    by_subset = {}
    for subset in sorted(assets["manifest"]["by_subset"]):
        rows = [task for task in tasks if task["provenance"]["subset"] == subset]
        ids = {task["id"] for task in rows}
        by_subset[subset] = score_predictions(rows, [p for p in predictions if p["id"] in ids])
    result = {"schema": "datajevbench.scores.v1", "release": RELEASE_VERSION,
              "dataset_sha256": assets["dataset_sha256"], "inputs_sha256": assets["inputs_sha256"],
              "scorer_sha256": assets["scorer_sha256"], "environment_sha256": hashlib.sha256(metadata_bytes).hexdigest(),
              "results_sha256": results_sha256, "identity": metadata["identity"],
              "complete": len(latest) == len(assets["inputs"]), "attempted": len(latest),
              "errors": sum(event["status"] == "error" for event in latest.values()),
              "fatal_errors": sum(bool(event.get("fatal")) for event in latest.values()),
              "overall": overall, "by_subset": by_subset}
    if service_identities:
        result["service_identity"] = service_identities[0]
    if write:
        write_json(run_dir / "scores.json", result)
    return result


def _verify_predictions(latest: dict[str, dict], requests: dict[str, dict],
                        identity: dict, *, engine=None) -> tuple[list[dict], list[dict]]:
    """Replay committed predictions before spending more inference or aggregating scores."""
    predictions = []
    service_identities = []
    http_run = identity.get("engine") == "datajevbench.engines:create_http"
    predict_run = identity.get("engine") == "datajevbench.predict:create_predict"
    for iid, event in latest.items():
        if event["status"] == "ok":
            raw_output = event.get("raw_output")
            if not isinstance(raw_output, dict):
                raise ValueError(f"Saved model output is not an object: {iid}")
            if http_run:
                service_identity = raw_output.get("_service_identity")
                if not isinstance(service_identity, dict):
                    raise ValueError(f"HTTP result lacks service identity: {iid}")
                from .engines import SystemOneHTTP
                replayed = SystemOneHTTP.normalize_response(raw_output.get("_http_response"), requests[iid])
                for field in ("answer", "probabilities", "_service_identity"):
                    if replayed.get(field) != raw_output.get(field):
                        raise ValueError(f"HTTP normalization differs from saved raw response: {iid}")
                options = identity.get("engine_options") or {}
                model_id = options.get("model_id")
                pins = options.get("expected_returned_models")
                if model_id is None and isinstance(engine, SystemOneHTTP):
                    # Programmatic callers may supply the engine configuration directly.
                    model_id = engine.model_id
                    pins = engine.expected_returned_models
                if not model_id:
                    raise ValueError("HTTP run is missing the configured request model")
                if pins and service_identity["model"] not in pins:
                    raise ValueError(f"HTTP returned model differs from configured pins: {iid}")
                wire = SystemOneHTTP.wire_payload(requests[iid], model_id)
                request_bytes = json.dumps(wire, ensure_ascii=False, separators=(",", ":"),
                                           allow_nan=False).encode()
                if raw_output.get("_http_receipt", {}).get("request_sha256") != hashlib.sha256(request_bytes).hexdigest():
                    raise ValueError(f"HTTP request hash differs from frozen projection: {iid}")
                service_identities.append(service_identity)
            if predict_run:
                from .engines import normalize_answers
                replayed = normalize_answers(raw_output.get("_predict_response"), requests[iid])
                if any(replayed.get(field) != raw_output.get(field) for field in ("answer", "probabilities")):
                    raise ValueError(f"Predict normalization differs from saved raw response: {iid}")
            prediction = validate_response(requests[iid], raw_output)
            if event.get("prediction") != prediction:
                raise ValueError(f"Saved prediction differs from raw response for {iid}")
            predictions.append(prediction)
    _validate_service_identities(service_identities)
    return predictions, service_identities


def _validate_service_identities(service_identities: list[dict]) -> None:
    if len({json_hash(value) for value in service_identities}) > 1:
        raise ValueError("HTTP results contain multiple service identities")
