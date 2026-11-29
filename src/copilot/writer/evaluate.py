"""Score the writer on validation data. The test split is never read.

    uv run python -m copilot.writer.evaluate --baseline plain            # V0, same prompt
    uv run python -m copilot.writer.evaluate --baseline instructed       # V0, with layout
    uv run python -m copilot.writer.evaluate --run-id v1-facts --checkpoint epoch-4
"""

import argparse
import json
import sys
from pathlib import Path

import numpy

from copilot import model_files, paths
from copilot.config import ConfigError, load_settings, read_toml
from copilot.domain.errors import DataError, DomainError
from copilot.registry import ModelSpec, load_registry
from copilot.router.evaluate import folder_bytes
from copilot.training import trainer
from copilot.training.monitor import MemoryMonitor
from copilot.writer import checks, metrics, output
from copilot.writer import data as writer_data

WRITER_FILE = paths.CONFIG_DIR / "writer.toml"
OUT_DIR = paths.EVAL_DIR / "writer"
BASELINES = ("plain", "instructed")


def load_writer_settings(path: Path = WRITER_FILE) -> dict:
    found = read_toml(path)
    wanted = {"selection": {"tie_margin": (int, float)},
              "generation": {"max_new_tokens": int, "warmup_texts": int},
              "review": {"per_status": int}, "citations": {"min_overlap": (int, float)},
              "fallback": {"message": str}, "baseline": {"instructions": str}}
    for table, keys in wanted.items():
        for key, kind in keys.items():
            if not isinstance(found.get(table, {}).get(key), kind):
                raise ConfigError(f"{path.name}: [{table}] {key} is missing or of the wrong type")
    return found


def result_name(spec_key: str, baseline: str | None, run_id: str | None,
                checkpoint: str | None) -> str:
    what = f"V0-{baseline}" if run_id is None else f"{run_id}__{checkpoint}"
    return f"{spec_key}__{what}.json"


def trained_files(run_dir: Path, checkpoint: str, hashes: dict) -> dict:
    """Check that the adapter matches its run log and was trained on today's data."""
    record = json.loads((run_dir / "run.json").read_text(encoding="utf-8"))
    saved = record["checkpoints"].get(checkpoint)
    if record["status"] != "complete" or saved is None:
        raise DataError(f"{run_dir.name} has no finished checkpoint {checkpoint}")
    for name, facts in saved["files"].items():
        file = run_dir / checkpoint / name
        if not file.is_file() or model_files.sha256(file) != facts["sha256"]:
            raise DataError(f"{file} is missing or differs from the run log")
    trained = record["fixed"]["data"]
    if any(trained[name] != found for name, found in hashes.items() if name in trained):
        raise DataError("the data changed since this checkpoint was trained")
    return {name: f["sha256"] for name, f in saved["files"].items()}


def score(writer, rows: list[dict], settings: dict, training_answers: set[str]) -> dict:
    limit = settings["generation"]["max_new_tokens"]
    for row in rows[:settings["generation"]["warmup_texts"]]:
        writer.reply(row, limit)
    made = [writer.reply(row, limit) for row in rows]
    replies = [output.parse(m["raw"]) for m in made]
    fallen = [checks.with_fallback(r, p, settings["fallback"]["message"])
              for r, p in zip(rows, replies)]
    items = []
    for row, m, reply, (_, reason) in zip(rows, made, replies, fallen):
        items.append({
            "id": row["id"], "expected": row["status"], "status": reply.status,
            "valid": reply.valid, "unsupported": checks.unsupported(row, reply.text),
            "citations": checks.citations(row["evidence"], reply.text,
                                          settings["citations"]["min_overlap"]),
            "fallback": reason, **m})
    times = [m["ms"] for m in made]
    new_tokens = sum(m["output_tokens"] for m in made)
    return {
        **metrics.measure(rows, replies),
        "with_fallback": {**metrics.measure(rows, [f for f, _ in fallen]),
                          "used": sum(reason is not None for _, reason in fallen)},
        "repetition": metrics.repetition(rows, replies, training_answers),
        "groups": metrics.groups(rows, replies),
        "latency": {"p50_ms": round(float(numpy.percentile(times, 50)), 3),
                    "p95_ms": round(float(numpy.percentile(times, 95)), 3),
                    "output_tokens_per_second": round(new_tokens / (sum(times) / 1000), 1)},
        "tokens": {"source": "actual",
                   "input": sum(m["input_tokens"] for m in made), "output": new_tokens,
                   "cut_off": sum(m["cut_off"] for m in made)},
        "replies": items}


def evaluate(spec: ModelSpec, baseline: str | None = None, run_id: str | None = None,
             checkpoint: str | None = None, runs_dir: Path = trainer.RUNS_DIR,
             out_dir: Path = OUT_DIR, model_folder: Path | None = None,
             train_dir: Path | None = None) -> dict:
    """`train_dir` names the training set the answers are checked against for copying."""
    project, settings = load_settings(), load_writer_settings()
    from copilot.runtime import cap_threads

    cap_threads(project.threads)
    from copilot.writer.generate import Writer

    rows, hashes = writer_data.validation()
    folder = model_folder or model_files.verify(spec)
    identity = {"model": spec.key, "base_model": spec.hf_id, "revision": spec.revision,
                "version": "V0", "baseline": baseline, "run_id": run_id, "checkpoint": checkpoint}
    adapter, instructions = None, ""
    if run_id is None:
        if baseline not in BASELINES:
            raise ConfigError(f"the baseline must be one of {', '.join(BASELINES)}")
        if baseline == "instructed":
            instructions = settings["baseline"]["instructions"]
    else:
        adapter = runs_dir / spec.key / run_id / checkpoint
        identity.update(version="trained", files=trained_files(
            adapter.parent, checkpoint, hashes))
    with MemoryMonitor(project.ram_cap_gb) as memory:
        writer = Writer(folder, adapter, instructions)
        result = score(writer, rows, settings, writer_data.training_answers(
            **({"train_dir": train_dir} if train_dir else {})))
        memory.check()
    result = {**identity, "split": "validation", "data": hashes,
              "model_bytes": folder_bytes(folder),
              "adapter_bytes": folder_bytes(adapter) if adapter else 0,
              "peak_ram_gib": round(memory.peak_gib, 3), **result,
              "environment": trainer.environment(),
              "code_sha256": trainer.code_fingerprint()["sha256"]}
    out_dir.mkdir(parents=True, exist_ok=True)
    trainer.write_json(out_dir / result_name(spec.key, baseline, run_id, checkpoint), result)
    return result


def summary(result: dict) -> str:
    name = result["checkpoint"] or f"V0 {result['baseline']}"
    return (f"{result['model']} {name}: score {result['score']:.3f} | status F1 "
            f"{result['status_macro_f1']:.3f}, layout {result['format_validity']:.3f}, facts "
            f"{result['facts_stated']:.3f}, supported {result['supported']:.3f} | p50 "
            f"{result['latency']['p50_ms']:.0f} ms")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    what = parser.add_mutually_exclusive_group(required=True)
    what.add_argument("--baseline", choices=BASELINES)
    what.add_argument("--run-id")
    parser.add_argument("--checkpoint")
    parser.add_argument("--runs", type=Path, default=trainer.RUNS_DIR)
    parser.add_argument("--out", type=Path, default=OUT_DIR)
    parser.add_argument("--model", help="registry entry; default is the writer in use")
    parser.add_argument("--train-dir", type=Path)
    args = parser.parse_args(argv)
    if bool(args.run_id) != bool(args.checkpoint):
        parser.error("--run-id and --checkpoint go together")
    registry = load_registry()
    spec = registry.models.get(args.model) if args.model else registry.active("writer")
    if spec is None or spec.role != "writer":
        parser.error(f"{args.model} is not a registered writer model")
    try:
        result = evaluate(spec, args.baseline, args.run_id, args.checkpoint, args.runs,
                          args.out, train_dir=args.train_dir)
    except (DomainError, ValueError, OSError) as exc:
        print(f"stopped: {exc}")
        return 1
    print(summary(result))
    return 0


if __name__ == "__main__":
    sys.exit(main())
