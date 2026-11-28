"""Compare the router candidates, then train the winner. Safe to run again after a stop.

    uv run python -m copilot.router.pipeline

1. V0: score every candidate's untrained base.
2. Train every candidate for the comparison budget and score it.
3. Choose the winner by the rule in config/router.toml; delete the other candidates'
   weights (their run logs, curves and file hashes stay).
4. Train the winner for the full budget and choose V1 among its saved epochs.
5. Zip the results, and separately the chosen checkpoint.
"""

import argparse
import json
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

from copilot import paths
from copilot.domain.errors import DataError, DomainError
from copilot.registry import load_registry
from copilot.router import evaluate, select
from copilot.training import data, trainer
from copilot.training.settings import for_comparison, load_role

ROLE = "router"
COMPARE_RUN = "s6-compare"
FINAL_RUN = "v1"
OUT_DIR = paths.ARTIFACTS_DIR / "router_results"


def _read(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def _command(module: str, *arguments: str) -> None:
    """Each step runs in its own process, so its memory figures are its own."""
    done = subprocess.run([sys.executable, "-m", module, *arguments])
    if done.returncode:
        raise DataError(f"{module} {' '.join(arguments)} failed")


class Steps:
    """The two expensive actions. Tests replace them with in-process versions."""

    def __init__(self, runs_dir: Path, out_dir: Path):
        self.runs_dir, self.out_dir = runs_dir, out_dir

    def train(self, model: str, run_id: str, compare: bool, resume: bool) -> None:
        extra = (["--compare"] if compare else []) + (["--resume"] if resume else [])
        _command("copilot.training.run", "--role", ROLE, "--model", model, "--run-id", run_id,
                 "--out", str(self.runs_dir), *extra)

    def evaluate(self, model: str, run_id: str | None, checkpoint: str | None) -> None:
        what = ["--baseline"] if run_id is None else ["--run-id", run_id,
                                                      "--checkpoint", checkpoint]
        _command("copilot.router.evaluate", "--model", model, "--runs", str(self.runs_dir),
                 "--out", str(self.out_dir), *what)


def ensure_trained(steps: Steps, model: str, run_id: str, compare: bool, log) -> dict:
    run_dir = steps.runs_dir / model / run_id
    record_file = run_dir / "run.json"
    if record_file.is_file() and _read(record_file)["status"] == "complete":
        log(f"{model}/{run_id}: already trained")
        return _read(record_file)
    resume = (run_dir / trainer.STATE).is_file()
    if run_dir.exists() and not resume:
        # Stopped before the first epoch finished: keep the log, start afresh.
        number = 1
        while (kept := run_dir.with_name(f"{run_id}.failed-{number}")).exists():
            number += 1
        run_dir.rename(kept)
    log(f"{model}/{run_id}: {'resuming' if resume else 'training'}")
    steps.train(model, run_id, compare, resume)
    return _read(record_file)


def ensure_scored(steps: Steps, model: str, run_id: str | None, checkpoint: str | None,
                  hashes: dict, log) -> dict:
    """Reuse a saved score only if it was made from the same weights and data."""
    target = steps.out_dir / evaluate.result_name(model, run_id, checkpoint)
    expected = None
    if run_id is not None:
        record = _read(steps.runs_dir / model / run_id / "run.json")
        expected = {n: f["sha256"] for n, f in record["checkpoints"][checkpoint]["files"].items()}
    if target.is_file():
        found = _read(target)
        if found["data"] == hashes and found.get("files") == expected:
            log(f"{target.name}: already scored")
            return found
    steps.evaluate(model, run_id, checkpoint)
    return _read(target)


def remove_weights(steps: Steps, model: str, log) -> None:
    run_dir = steps.runs_dir / model / COMPARE_RUN
    record = _read(run_dir / "run.json")
    for name in record["checkpoints"]:
        shutil.rmtree(run_dir / name, ignore_errors=True)
    record["checkpoint_files_removed"] = True
    trainer.write_json(run_dir / "run.json", record)
    log(f"{model}: weights removed (log and hashes kept)")


def bundle(target: Path, files: list[tuple[Path, str]], compress: bool = True) -> None:
    method = zipfile.ZIP_DEFLATED if compress else zipfile.ZIP_STORED
    with zipfile.ZipFile(target, "w", method) as archive:
        for source, name in files:
            if source.is_file():
                archive.write(source, name)


def run(steps: Steps, log=print) -> dict:
    settings = evaluate.load_router_settings()
    margin = settings["selection"]["tie_margin"]
    models = [spec.key for spec in load_registry().candidates(ROLE)]
    hashes = data.load_splits(ROLE).hashes
    budget = for_comparison(ROLE, load_role(ROLE)).epochs
    steps.out_dir.mkdir(parents=True, exist_ok=True)

    for model in models:
        ensure_scored(steps, model, None, None, hashes, log)

    decision_file = steps.out_dir / "comparison.json"
    if decision_file.is_file() and _read(decision_file)["data"] == hashes:
        decision = _read(decision_file)
        log(f"comparison already decided: {decision['winner']}")
    else:
        compared = []
        for model in models:
            ensure_trained(steps, model, COMPARE_RUN, True, log)
            compared.append(ensure_scored(steps, model, COMPARE_RUN, f"epoch-{budget}",
                                          hashes, log))
        decision = {**select.rank(compared, margin), "budget_epochs": budget, "data": hashes}
        trainer.write_json(decision_file, decision)
    winner = decision["winner"]
    log(f"winner: {winner} ({decision['reason']})")
    for model in models:
        if model != winner:
            remove_weights(steps, model, log)

    record = ensure_trained(steps, winner, FINAL_RUN, False, log)
    saved = sorted((n for n in record["checkpoints"] if n.startswith("epoch-")),
                   key=lambda n: int(n.split("-")[1]))
    scored = [ensure_scored(steps, winner, FINAL_RUN, name, hashes, log) for name in saved]
    version = {**select.rank(scored, margin), "run_id": FINAL_RUN,
               "epochs_completed": record["epochs_completed"], "data": hashes}
    trainer.write_json(steps.out_dir / "v1.json", version)
    log(f"V1: {winner} {version['checkpoint']} ({version['reason']})")

    files = [(f, f.name) for f in sorted(steps.out_dir.glob("*.json"))]
    for model in models:
        for run_dir in sorted((steps.runs_dir / model).glob("*")):
            files += [(run_dir / n, f"runs/{model}/{run_dir.name}/{n}")
                      for n in ("run.json", "history.csv", "loss.png")]
    bundle(steps.out_dir / "s6_results.zip", files)
    chosen = steps.runs_dir / winner / FINAL_RUN / version["checkpoint"]
    bundle(steps.out_dir / "s6_v1_checkpoint.zip",
           [(f, f"{winner}/{FINAL_RUN}/{version['checkpoint']}/{f.name}")
            for f in sorted(chosen.iterdir())], compress=False)
    return version


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--runs", type=Path, default=trainer.RUNS_DIR)
    parser.add_argument("--out", type=Path, default=OUT_DIR)
    args = parser.parse_args(argv)
    try:
        run(Steps(args.runs, args.out))
    except (DomainError, ValueError, OSError) as exc:
        print(f"stopped: {exc}")
        return 1
    print(f"done. Results: {args.out / 's6_results.zip'}")
    print(f"      Chosen model: {args.out / 's6_v1_checkpoint.zip'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
