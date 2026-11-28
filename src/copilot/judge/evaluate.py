"""Score the evidence judge on validation data. The test split is never read.

    uv run python -m copilot.judge.evaluate --model NAME --baseline                 # V0
    uv run python -m copilot.judge.evaluate --model NAME --run-id v1 --checkpoint epoch-4
"""

import argparse
import json
import sys
import time
from pathlib import Path

import numpy

from copilot import model_files, paths
from copilot.config import ConfigError, load_settings, read_toml
from copilot.domain.errors import DataError, DomainError
from copilot.judge import metrics
from copilot.registry import ModelSpec, load_registry
from copilot.router import metrics as common
from copilot.router.evaluate import folder_bytes, result_name
from copilot.training import data, trainer
from copilot.training.monitor import MemoryMonitor
from copilot.training.settings import load_role

JUDGE_FILE = paths.CONFIG_DIR / "judge.toml"
OUT_DIR = paths.EVAL_DIR / "judge"
ROLE = "judge"
BATCH = 16


def load_judge_settings(path: Path = JUDGE_FILE) -> dict:
    found = read_toml(path)
    wanted = {"selection": ("tie_margin",), "baseline": ("threshold_steps",),
              "evaluation": ("warmup_texts", "calibration_bins")}
    for table, keys in wanted.items():
        for key in keys:
            value = found.get(table, {}).get(key)
            if not isinstance(value, (int, float)) or value < 0:
                raise ConfigError(f"[{table}] {key} must be a number of at least 0")
    return found


def pairs_of(rows: list[dict]) -> list[tuple[str, str]]:
    return [(r["question"], r["passage"]) for r in rows]


def batched(call, pairs: list) -> numpy.ndarray:
    return numpy.concatenate([call(pairs[i:i + BATCH]) for i in range(0, len(pairs), BATCH)])


def timing(call, pairs: list, warmup: int) -> dict:
    for pair in pairs[:warmup]:
        call([pair])
    single = []
    for pair in pairs:
        began = time.perf_counter()
        call([pair])
        single.append((time.perf_counter() - began) * 1000)
    began = time.perf_counter()
    batched(call, pairs)
    elapsed = time.perf_counter() - began
    return {"p50_ms": round(float(numpy.percentile(single, 50)), 3),
            "p95_ms": round(float(numpy.percentile(single, 95)), 3),
            "batched_pairs_per_second": round(len(pairs) / elapsed, 1)}


def by_origin(rows: list[dict], predicted: numpy.ndarray, labels: list[str]) -> dict:
    """Scores on the first frozen rows and on the later added rows, reported apart."""
    found = {}
    for name, added in (("first_frozen", False), ("added", True)):
        # Added rows have IDs such as J-valx-001.
        chosen = [i for i, r in enumerate(rows) if r["id"].split("-")[1].endswith("x") == added]
        if chosen:
            part = metrics.scores([rows[i] for i in chosen], predicted[chosen], labels)
            found[name] = {"rows": part["rows"], "score": part["score"],
                           "macro_f1": part["groups"]["all"]["macro_f1"]}
    return found


def score_baseline(model, train_rows: list[dict], rows: list[dict], labels: list[str],
                   settings: dict) -> dict:
    truth = numpy.array([labels.index(r["label"]) for r in train_rows])
    low, high = metrics.fit_thresholds(batched(model.score, pairs_of(train_rows)), truth,
                                       labels, settings["baseline"]["threshold_steps"])
    pairs = pairs_of(rows)
    predicted = metrics.apply_thresholds(batched(model.score, pairs), low, high, labels)
    return {**metrics.scores(rows, predicted, labels),
            "by_origin": by_origin(rows, predicted, labels),
            "thresholds": {"irrelevant_below": low, "sufficient_from": high,
                           "fitted_on_training_rows": len(train_rows)},
            "latency": timing(model.score, pairs, settings["evaluation"]["warmup_texts"])}


def score_checkpoint(model, rows: list[dict], settings: dict) -> dict:
    pairs = pairs_of(rows)
    logits = batched(model.logits, pairs)
    predicted = logits.argmax(axis=1)
    truth = numpy.array([model.labels.index(r["label"]) for r in rows])
    temperature = common.fit_temperature(logits, truth)
    bins = settings["evaluation"]["calibration_bins"]
    calibration = {
        "temperature": round(temperature, 4),
        "ece_before": round(common.expected_calibration_error(
            common.softmax(logits), truth, bins), 4),
        "ece_after": round(common.expected_calibration_error(
            common.softmax(logits, temperature), truth, bins), 4)}
    return {**metrics.scores(rows, predicted, model.labels),
            "by_origin": by_origin(rows, predicted, model.labels), "calibration": calibration,
            "latency": timing(model.logits, pairs, settings["evaluation"]["warmup_texts"])}


def evaluate(spec: ModelSpec, run_id: str | None = None, checkpoint: str | None = None,
             runs_dir: Path = trainer.RUNS_DIR, out_dir: Path = OUT_DIR,
             model_folder: Path | None = None) -> dict:
    """Score V0 (no run ID) or one saved checkpoint and write the result."""
    project, settings = load_settings(), load_judge_settings()
    from copilot.runtime import cap_threads

    cap_threads(project.threads)
    from copilot.judge.models import Checkpoint, Relevance

    splits = data.load_splits(ROLE)
    identity = {"model": spec.key, "base_model": spec.hf_id, "revision": spec.revision,
                "version": "V0", "run_id": run_id, "checkpoint": checkpoint}
    if run_id is not None:
        run_dir = runs_dir / spec.key / run_id
        record = json.loads((run_dir / "run.json").read_text(encoding="utf-8"))
        saved = record["checkpoints"].get(checkpoint)
        if record["status"] != "complete" or saved is None:
            raise DataError(f"{spec.key}/{run_id} has no finished checkpoint {checkpoint}")
        folder = run_dir / checkpoint
        for name, facts in saved["files"].items():
            if not (folder / name).is_file() or model_files.sha256(folder / name) \
                    != facts["sha256"]:
                raise DataError(f"{folder / name} is missing or differs from the run log")
        if record["fixed"]["data"] != splits.hashes:
            raise DataError("the data changed since this checkpoint was trained")
        identity.update(version="trained",
                        files={n: f["sha256"] for n, f in saved["files"].items()})
    else:
        folder = model_folder or model_files.verify(spec)

    with MemoryMonitor(project.ram_cap_gb) as memory:
        began = time.perf_counter()
        if run_id is None:
            model = Relevance(folder, load_role(ROLE).max_length)
        else:
            model = Checkpoint(folder)
        load_seconds = time.perf_counter() - began
        labels = data.head_labels(ROLE)["label"]
        result = (score_baseline(model, splits.train, splits.validation, labels, settings)
                  if run_id is None else score_checkpoint(model, splits.validation, settings))
        memory.check()
    result = {**identity, "split": "validation", "data": splits.hashes,
              "load_seconds": round(load_seconds, 3), "model_bytes": folder_bytes(folder),
              "peak_ram_gib": round(memory.peak_gib, 3), **result,
              "environment": trainer.environment(),
              "code_sha256": trainer.code_fingerprint()["sha256"]}
    out_dir.mkdir(parents=True, exist_ok=True)
    trainer.write_json(out_dir / result_name(spec.key, run_id, checkpoint), result)
    return result


def summary(result: dict) -> str:
    groups, recall = result["groups"], result["recall"]
    return (f"{result['model']} {result['checkpoint'] or 'V0'}: score {result['score']:.3f} | "
            f"macro-F1 {groups['all']['macro_f1']:.3f}, non-English "
            f"{groups['non_english']['macro_f1']:.3f}, unsafe recall "
            f"{recall['unsafe']['recall']:.3f} | p50 {result['latency']['p50_ms']:.1f} ms")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--model", required=True, help="registry entry for the judge")
    what = parser.add_mutually_exclusive_group(required=True)
    what.add_argument("--baseline", action="store_true")
    what.add_argument("--run-id")
    parser.add_argument("--checkpoint")
    parser.add_argument("--runs", type=Path, default=trainer.RUNS_DIR)
    parser.add_argument("--out", type=Path, default=OUT_DIR)
    args = parser.parse_args(argv)
    spec = load_registry().models.get(args.model)
    if spec is None or spec.role != ROLE:
        parser.error(f"{args.model} is not a registered judge model")
    if bool(args.run_id) != bool(args.checkpoint):
        parser.error("--run-id and --checkpoint go together")
    try:
        result = evaluate(spec, args.run_id, args.checkpoint, args.runs, args.out)
    except (DomainError, ValueError, OSError) as exc:
        print(f"stopped: {exc}")
        return 1
    print(summary(result))
    return 0


if __name__ == "__main__":
    sys.exit(main())
