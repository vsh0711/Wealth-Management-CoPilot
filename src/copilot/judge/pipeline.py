"""Train both judge candidates for the full budget and choose V1. Safe to run again.

    uv run python -m copilot.judge.pipeline

1. V0: score every candidate's untrained base.
2. Train every candidate and score each saved epoch.
3. Pick each candidate's best epoch, then the winning candidate, by the rule in
   config/judge.toml. Both candidates keep their weights.
4. Zip the results, and separately the chosen checkpoint.
"""

import argparse
import sys
from pathlib import Path

from copilot import paths
from copilot.domain.errors import DataError, DomainError
from copilot.judge import evaluate
from copilot.registry import load_registry
from copilot.router import select
from copilot.router.pipeline import Steps, _command, bundle, ensure_scored, ensure_trained
from copilot.training import data, trainer

ROLE = "judge"
RUN = "v1"
OUT_DIR = paths.ARTIFACTS_DIR / "judge_results"


class JudgeSteps(Steps):
    def train(self, model: str, run_id: str, compare: bool, resume: bool) -> None:
        extra = ["--resume"] if resume else []
        _command("copilot.training.run", "--role", ROLE, "--model", model, "--run-id", run_id,
                 "--out", str(self.runs_dir), *extra)

    def evaluate(self, model: str, run_id: str | None, checkpoint: str | None) -> None:
        what = ["--baseline"] if run_id is None else ["--run-id", run_id,
                                                      "--checkpoint", checkpoint]
        _command("copilot.judge.evaluate", "--model", model, "--runs", str(self.runs_dir),
                 "--out", str(self.out_dir), *what)


def run(steps: Steps, log=print) -> dict:
    margin = evaluate.load_judge_settings()["selection"]["tie_margin"]
    models = [spec.key for spec in load_registry().candidates(ROLE)]
    hashes = data.load_splits(ROLE).hashes
    if len(hashes) < 3:
        raise DataError("the extra judge validation rows are not frozen yet; "
                        "approve and freeze them before training")
    steps.out_dir.mkdir(parents=True, exist_ok=True)
    for model in models:
        ensure_scored(steps, model, None, None, hashes, log)

    best, per_model = [], {}
    for model in models:
        record = ensure_trained(steps, model, RUN, False, log)
        saved = sorted((n for n in record["checkpoints"] if n.startswith("epoch-")),
                       key=lambda n: int(n.split("-")[1]))
        scored = [ensure_scored(steps, model, RUN, name, hashes, log) for name in saved]
        choice = select.rank(scored, margin)
        per_model[model] = choice
        best.append(next(r for r in scored if r["checkpoint"] == choice["checkpoint"]))
    decision = {**select.rank(best, margin), "run_id": RUN, "per_model": per_model,
                "data": hashes}
    trainer.write_json(steps.out_dir / "v1.json", decision)
    winner, chosen = decision["winner"], decision["checkpoint"]
    log(f"V1: {winner} {chosen} ({decision['reason']})")

    files = [(f, f.name) for f in sorted(steps.out_dir.glob("*.json"))]
    for model in models:
        for run_dir in sorted((steps.runs_dir / model).glob("*")):
            files += [(run_dir / n, f"runs/{model}/{run_dir.name}/{n}")
                      for n in ("run.json", "history.csv", "loss.png")]
    bundle(steps.out_dir / "s7_results.zip", files)
    folder = steps.runs_dir / winner / RUN / chosen
    bundle(steps.out_dir / "s7_v1_checkpoint.zip",
           [(f, f"{winner}/{RUN}/{chosen}/{f.name}") for f in sorted(folder.iterdir())],
           compress=False)
    return decision


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--runs", type=Path, default=trainer.RUNS_DIR)
    parser.add_argument("--out", type=Path, default=OUT_DIR)
    args = parser.parse_args(argv)
    try:
        run(JudgeSteps(args.runs, args.out))
    except (DomainError, ValueError, OSError) as exc:
        print(f"stopped: {exc}")
        return 1
    print(f"done. Results: {args.out / 's7_results.zip'}")
    print(f"      Chosen model: {args.out / 's7_v1_checkpoint.zip'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
