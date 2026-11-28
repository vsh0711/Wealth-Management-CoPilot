"""Score the router on validation data. The test split is never read.

    uv run python -m copilot.router.evaluate --model NAME --baseline                 # V0
    uv run python -m copilot.router.evaluate --model NAME --run-id v1 --checkpoint epoch-3
"""

import argparse
import json
import sys
import time
from pathlib import Path

import numpy

from copilot import model_files, paths
from copilot.config import ConfigError, load_settings, read_toml
from copilot.datasets import heldout
from copilot.domain.errors import DataError, DomainError
from copilot.registry import ModelSpec, load_registry
from copilot.retrieval.language import detect, load_words
from copilot.retrieval.settings import load_retrieval_settings
from copilot.router import metrics
from copilot.training import data, trainer
from copilot.training.monitor import MemoryMonitor
from copilot.training.settings import load_role

ROUTER_FILE = paths.CONFIG_DIR / "router.toml"
OUT_DIR = paths.EVAL_DIR / "router"
ROLE = "router"
BATCH = 16


def load_router_settings(path: Path = ROUTER_FILE) -> dict:
    found = read_toml(path)
    wanted = {"selection": ("tie_margin",), "baseline": ("similarity_scale",),
              "evaluation": ("warmup_texts", "calibration_bins")}
    for table, keys in wanted.items():
        for key in keys:
            value = found.get(table, {}).get(key)
            if not isinstance(value, (int, float)) or value < 0:
                raise ConfigError(f"[{table}] {key} must be a number of at least 0")
    return found


def descriptions() -> dict[str, dict[str, str]]:
    labels = heldout.load_labels()
    return {head: dict(labels[table][column])
            for head, (table, column) in data.HEADS[ROLE].items()}


def result_name(model: str, run_id: str | None, checkpoint: str | None) -> str:
    return f"{model}__V0.json" if run_id is None else f"{model}__{run_id}__{checkpoint}.json"


def timing(router, texts: list[str], warmup: int) -> dict:
    for text in texts[:warmup]:
        router.logits([text])
    single = []
    for text in texts:
        began = time.perf_counter()
        router.logits([text])
        single.append((time.perf_counter() - began) * 1000)
    began = time.perf_counter()
    for start in range(0, len(texts), BATCH):
        router.logits(texts[start:start + BATCH])
    batched = time.perf_counter() - began
    return {"p50_ms": round(float(numpy.percentile(single, 50)), 3),
            "p95_ms": round(float(numpy.percentile(single, 95)), 3),
            "batched_texts_per_second": round(len(texts) / batched, 1)}


def language_routing(rows: list[dict], predicted: list[str]) -> dict:
    """Which finds non-English text better: the model's language label or the word list?"""
    words = load_words()
    minimum = load_retrieval_settings().hinglish_min_words
    truth = [r["language"] != "en" for r in rows]
    options = {
        "model_language_label": [p != "en" for p in predicted],
        "word_list": [detect(r["text"], words, minimum).hinglish for r in rows],
    }
    options["either"] = [a or b for a, b in zip(*options.values())]
    return {name: {
        "accuracy": round(sum(t == f for t, f in zip(truth, found)) / len(rows), 4),
        "missed_non_english": sum(t and not f for t, f in zip(truth, found)),
        "english_taken_as_non_english": sum(f and not t for t, f in zip(truth, found))}
        for name, found in options.items()}


def score(router, rows: list[dict], settings: dict) -> dict:
    texts = [r["text"] for r in rows]
    parts = [router.logits(texts[i:i + BATCH]) for i in range(0, len(texts), BATCH)]
    logits = {head: numpy.concatenate([p[head] for p in parts]) for head in router.labels}
    found = metrics.evaluate(rows, logits, router.labels,
                             settings["evaluation"]["calibration_bins"])
    found["latency"] = timing(router, texts, settings["evaluation"]["warmup_texts"])
    found["language_routing"] = language_routing(
        rows, [router.labels["language"][i] for i in logits["language"].argmax(axis=1)])
    return found


def folder_bytes(folder: Path) -> int:
    return sum(f.stat().st_size for f in folder.iterdir()
               if f.is_file() and f.name != "manifest.json")


def evaluate(spec: ModelSpec, run_id: str | None = None, checkpoint: str | None = None,
             runs_dir: Path = trainer.RUNS_DIR, out_dir: Path = OUT_DIR,
             model_folder: Path | None = None) -> dict:
    """Score V0 (no run ID) or one saved checkpoint and write the result."""
    project, settings = load_settings(), load_router_settings()
    from copilot.runtime import cap_threads

    cap_threads(project.threads)
    from copilot.router.models import Baseline, Checkpoint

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
        identity.update(version="trained", files={n: f["sha256"]
                                                  for n, f in saved["files"].items()})
    else:
        folder = model_folder or model_files.verify(spec)

    with MemoryMonitor(project.ram_cap_gb) as memory:
        began = time.perf_counter()
        if run_id is None:
            router = Baseline(spec, folder, descriptions(), load_role(ROLE).max_length,
                              settings["baseline"]["similarity_scale"])
        else:
            router = Checkpoint(folder)
        load_seconds = time.perf_counter() - began
        result = score(router, splits.validation, settings)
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
    everyone = result["groups"]["all"]["heads"]
    heads = " ".join(f"{h} {v['macro_f1']:.3f}" for h, v in everyone.items())
    return (f"{result['model']} {result['checkpoint'] or 'V0'}: score {result['score']:.3f} | "
            f"{heads} | non-English intent "
            f"{result['groups']['non_english']['heads']['intent']['macro_f1']:.3f} | "
            f"p50 {result['latency']['p50_ms']:.1f} ms")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--model", required=True, help="registry entry for the router")
    what = parser.add_mutually_exclusive_group(required=True)
    what.add_argument("--baseline", action="store_true")
    what.add_argument("--run-id")
    parser.add_argument("--checkpoint")
    parser.add_argument("--runs", type=Path, default=trainer.RUNS_DIR)
    parser.add_argument("--out", type=Path, default=OUT_DIR)
    args = parser.parse_args(argv)
    spec = load_registry().models.get(args.model)
    if spec is None or spec.role != ROLE:
        parser.error(f"{args.model} is not a registered router model")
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
