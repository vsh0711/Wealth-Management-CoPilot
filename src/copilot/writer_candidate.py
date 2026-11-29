"""Train and score a candidate writer base on one machine.

    uv run python -m copilot.writer_candidate --stage trial    # download, short memory trial
    uv run python -m copilot.writer_candidate --stage full     # V1, V2, scoring, bundles

The candidate is named in config/writer_swap.toml. It is trained on the same approved data as
the writer in use: V0 (base, with and without instructions), V1 and V2. Only validation rows
are scored. Safe to run again: finished steps are skipped and training resumes. Nothing in
use is changed.
"""

import argparse
import sys
from pathlib import Path

from copilot import model_files, paths, v2rules
from copilot.config import read_toml
from copilot.domain.errors import DataError, DomainError
from copilot.registry import load_registry
from copilot.router.pipeline import _command, _read, bundle, ensure_trained
from copilot.training import data, trainer
from copilot.training.settings import load_role
from copilot.writer import evaluate
from copilot.writer.pipeline import choose

SWAP_FILE = paths.CONFIG_DIR / "writer_swap.toml"
OUT_DIR = paths.ARTIFACTS_DIR / "writer_candidate"
V1_DATA = paths.ROOT / "data" / "train" / "v1"
RUNS = {"v1": V1_DATA, "v2": None}  # run ID to training folder (None: the current sets)
TRIAL = "trial"


class Steps:
    """The expensive actions. Tests replace them."""

    def __init__(self, runs_dir: Path = trainer.RUNS_DIR, out_dir: Path = OUT_DIR):
        self.runs_dir, self.out_dir = runs_dir, out_dir
        self.train_dir: Path | None = None
        self.like: Path | None = None

    def fetch(self, spec) -> None:
        model_files.download(spec)

    def trial(self, model: str) -> None:
        _command("copilot.training.run", "--role", "writer", "--model", model, "--smoke",
                 "--run-id", TRIAL, "--out", str(self.runs_dir))

    def train(self, model: str, run_id: str, compare: bool, resume: bool) -> None:
        extra = ["--resume"] if resume else []
        if self.train_dir:
            extra += ["--train-dir", str(self.train_dir)]
        if self.like:
            extra += ["--like", str(self.like)]
        _command("copilot.training.run", "--role", "writer", "--model", model, "--run-id",
                 run_id, "--out", str(self.runs_dir), *extra)

    def evaluate(self, model: str, what: list[str]) -> None:
        _command("copilot.writer.evaluate", "--model", model, *what, "--runs",
                 str(self.runs_dir), "--out", str(self.out_dir))


def scored(steps: Steps, model: str, baseline: str | None, run_id: str | None,
           checkpoint: str | None, record: dict | None, log) -> dict:
    """Reuse a saved score only if it was made from these weights."""
    target = steps.out_dir / evaluate.result_name(model, baseline, run_id, checkpoint)
    if target.is_file():
        found = _read(target)
        wanted = None if record is None else {
            n: f["sha256"] for n, f in record["checkpoints"][checkpoint]["files"].items()}
        if found.get("files") == wanted:
            log(f"{target.name}: already scored")
            return found
    if run_id is None:
        what = ["--baseline", baseline]
    else:
        what = ["--run-id", run_id, "--checkpoint", checkpoint]
        if RUNS[run_id]:
            what += ["--train-dir", str(RUNS[run_id])]
    steps.evaluate(model, what)
    return _read(target)


def v1_record() -> Path:
    """The run log of the compared writer's V1, whose rounds the candidate's V1 repeats."""
    tables = read_toml(paths.CONFIG_DIR / "evaluation.toml")["replaced"]["writer"]
    return paths.EVAL_DIR / tables["V1"][1] / "run.json"


def v1_minutes(v2_minutes: float) -> float:
    """V1 from the V2 estimate: fewer rows and fewer rounds."""
    rows = {name: len(data.load_splits(
        "writer", **({"train_dir": folder} if folder else {})).train)
        for name, folder in RUNS.items()}
    rounds = _read(v1_record())["fixed"]["settings"]["epochs"]
    return round(v2_minutes * rows["v1"] / rows["v2"] * rounds / load_role("writer").epochs, 1)


def trial(steps: Steps, spec, log=print) -> dict:
    steps.fetch(spec)
    run_dir = steps.runs_dir / spec.key / TRIAL
    if not (run_dir / "run.json").is_file() or _read(run_dir / "run.json")["status"] \
            != "complete":
        steps.trial(spec.key)
    record = _read(run_dir / "run.json")
    projection = record.get("projection", {})
    epochs = load_role("writer").epochs
    v2 = projection.get("estimated_minutes")
    log(f"trial: peak {record['peak_ram_gib']} GiB; V2 about {v2 or '?'} minutes for "
        f"{projection.get('epochs', epochs)} rounds (it may stop earlier)"
        + (f"; V1 about {v1_minutes(v2)} minutes" if v2 else ""))
    return record


def full(steps: Steps, spec, log=print) -> dict:
    model, rules = spec.key, v2rules.load_rules()
    margin = evaluate.load_writer_settings()["selection"]["tie_margin"]
    steps.fetch(spec)
    steps.out_dir.mkdir(parents=True, exist_ok=True)
    results, records = {}, {}
    for baseline in evaluate.BASELINES:
        results[f"V0-{baseline}"] = scored(steps, model, baseline, None, None, None, log)
    for run_id, folder in RUNS.items():
        steps.train_dir = folder
        steps.like = v1_record() if run_id == "v1" else None
        record = ensure_trained(steps, model, run_id, False, log)
        wanted = data.load_splits("writer", **({"train_dir": folder} if folder else {})).hashes
        if record["fixed"]["data"] != wanted:
            raise DataError(f"{model}/{run_id} was trained on different data")
        saved = sorted((n for n in record["checkpoints"] if n.startswith("epoch-")),
                       key=lambda n: int(n.split("-")[1]))
        if not saved:
            raise DataError(f"{model}/{run_id} saved no epoch checkpoint")
        found = [scored(steps, model, None, run_id, name, record, log) for name in saved]
        records[run_id] = record
        results[run_id] = choose(found, margin) if run_id == "v1" else \
            v2rules.choose("writer", found, rules)
        log(f"{run_id}: {results[run_id]['checkpoint']} scores {results[run_id]['score']}")
    summary = {"model": model, "v0": {b: results[f"V0-{b}"]["score"]
                                      for b in evaluate.BASELINES},
               "v1": results["v1"], "v2": results["v2"],
               "train_minutes": {r: records[r]["train_minutes"] for r in records},
               "peak_ram_gib": {r: records[r]["peak_ram_gib"] for r in records}}
    trainer.write_json(steps.out_dir / "summary.json", summary)
    pack(steps, spec, summary)
    return summary


def pack(steps: Steps, spec, summary: dict) -> None:
    """Three zips to carry back: results, chosen checkpoints and the base model files."""
    model, runs = spec.key, steps.runs_dir / spec.key
    files = [(f, f.name) for f in sorted(steps.out_dir.glob("*.json"))]
    for run_id in (*RUNS, TRIAL):
        files += [(runs / run_id / n, f"runs/{run_id}/{n}")
                  for n in ("run.json", "history.csv", "loss.png")
                  if (runs / run_id / n).is_file()]
    bundle(steps.out_dir.parent / "writer_candidate_results.zip", files)
    chosen = []
    for run_id in RUNS:
        folder = runs / run_id / summary[run_id]["checkpoint"]
        chosen += [(f, f"{model}/{run_id}/{folder.name}/{f.name}")
                   for f in sorted(folder.iterdir())]
    bundle(steps.out_dir.parent / "writer_candidate_checkpoints.zip", chosen, compress=False)
    base = model_files.folder_for(spec)
    if base.is_dir():
        bundle(steps.out_dir.parent / "writer_candidate_base.zip",
               [(f, f"{model}/{f.name}") for f in sorted(base.iterdir()) if f.is_file()],
               compress=False)


def candidate():
    name = read_toml(SWAP_FILE)["candidate"]
    spec = load_registry().models.get(name)
    if spec is None or spec.role != "writer":
        raise DataError(f"{name} is not a registered writer model")
    return spec


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--stage", required=True, choices=("trial", "full"))
    args = parser.parse_args(argv)
    try:
        {"trial": trial, "full": full}[args.stage](Steps(), candidate())
    except (DomainError, ValueError, OSError) as exc:
        print(f"stopped: {exc}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
