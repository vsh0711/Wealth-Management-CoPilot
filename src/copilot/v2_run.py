"""Train V2 of one or more roles, score each saved epoch and apply the V2 rules.

    uv run python -m copilot.v2_run --role router judge      # one laptop
    uv run python -m copilot.v2_run --role writer            # the other

Safe to run again after a stop: finished steps are skipped and training resumes. The base
model of each role is the one in use (config/models.toml). Only validation rows are scored.
V2 is not installed here; the results say whether it may replace V1.
"""

import argparse
import sys
from pathlib import Path

from copilot import paths, v2rules
from copilot.domain.errors import DataError, DomainError
from copilot.registry import load_registry
from copilot.router.pipeline import _command, _read, bundle, ensure_trained
from copilot.training import data, trainer

ROLES = ("router", "judge", "writer")
RUN = "v2"
OUT_DIR = paths.ARTIFACTS_DIR / "v2_results"


class Steps:
    """The two expensive actions. Tests replace them."""

    def __init__(self, role: str, runs_dir: Path, out_dir: Path):
        self.role, self.runs_dir, self.out_dir = role, runs_dir, out_dir

    def train(self, model: str, run_id: str, compare: bool, resume: bool) -> None:
        extra = ["--resume"] if resume else []
        _command("copilot.training.run", "--role", self.role, "--model", model, "--run-id",
                 run_id, "--out", str(self.runs_dir), *extra)

    def evaluate(self, model: str, checkpoint: str) -> None:
        # The writer evaluator always scores the model in use.
        chosen = [] if self.role == "writer" else ["--model", model]
        _command(f"copilot.{self.role}.evaluate", *chosen, "--run-id", RUN, "--checkpoint",
                 checkpoint, "--runs", str(self.runs_dir), "--out", str(self.out_dir))


def result_file(model: str, checkpoint: str) -> str:
    return f"{model}__{RUN}__{checkpoint}.json"


def scored(steps: Steps, model: str, checkpoint: str, record: dict, log) -> dict:
    """Reuse a saved score only if it was made from these weights."""
    target = steps.out_dir / result_file(model, checkpoint)
    expected = {n: f["sha256"] for n, f in record["checkpoints"][checkpoint]["files"].items()}
    if target.is_file() and _read(target).get("files") == expected:
        log(f"{target.name}: already scored")
        return _read(target)
    steps.evaluate(model, checkpoint)
    return _read(target)


def run(steps: Steps, log=print) -> dict:
    role, rules = steps.role, v2rules.load_rules()
    model = load_registry().active(role).key
    hashes = data.load_splits(role).hashes
    if len(hashes) < 3:
        raise DataError(f"the extra {role} validation rows are not frozen")
    steps.out_dir.mkdir(parents=True, exist_ok=True)
    record = ensure_trained(steps, model, RUN, False, log)
    if record["fixed"]["data"] != hashes:
        raise DataError(f"{model}/{RUN} was trained on different data; move it away and rerun")
    saved = sorted((n for n in record["checkpoints"] if n.startswith("epoch-")),
                   key=lambda n: int(n.split("-")[1]))
    if not saved:
        raise DataError(f"{model}/{RUN} saved no epoch checkpoint")
    results = [scored(steps, model, name, record, log) for name in saved]
    choice = v2rules.choose(role, results, rules)
    before = v2rules.v1(rules)[role]
    decision = {"role": role, "model": model, "run_id": RUN, **choice, "v1": before,
                **v2rules.promotion(before, choice, rules),
                "epochs_completed": record["epochs_completed"], "data": hashes}
    trainer.write_json(steps.out_dir / "v2.json", decision)
    log(f"{role}: V2 {choice['checkpoint']} scores {choice['score']} (V1 {before['score']}); "
        + ("may replace V1" if decision["replace_v1"]
           else "V1 stays: " + "; ".join(decision["reasons"])))

    run_dir = steps.runs_dir / model / RUN
    files = [(f, f.name) for f in sorted(steps.out_dir.glob("*.json"))]
    files += [(run_dir / n, f"run/{n}") for n in ("run.json", "history.csv", "loss.png")]
    bundle(steps.out_dir.parent / f"s9_{role}_results.zip", files)
    folder = run_dir / choice["checkpoint"]
    bundle(steps.out_dir.parent / f"s9_{role}_checkpoint.zip",
           [(f, f"{model}/{RUN}/{choice['checkpoint']}/{f.name}")
            for f in sorted(folder.iterdir())], compress=False)
    return decision


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--role", required=True, nargs="+", choices=ROLES)
    parser.add_argument("--runs", type=Path, default=trainer.RUNS_DIR)
    parser.add_argument("--out", type=Path, default=OUT_DIR)
    args = parser.parse_args(argv)
    try:
        for role in args.role:
            run(Steps(role, args.runs, args.out / role))
    except (DomainError, ValueError, OSError) as exc:
        print(f"stopped: {exc}")
        return 1
    print(f"done. Results are in {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
