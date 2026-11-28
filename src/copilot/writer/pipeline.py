"""Score V0 and every saved checkpoint, choose V1 by the fixed rule, and prepare the review.

    uv run python -m copilot.writer.pipeline --run-id v1-facts

The rule is in config/writer.toml. Nothing is trained.
"""

import argparse
import json
import random
import sys
from pathlib import Path

from copilot.domain.errors import DataError, DomainError
from copilot.registry import load_registry
from copilot.training import trainer
from copilot.writer import data as writer_data
from copilot.writer import evaluate, output

SEED = 42


def choose(results: list[dict], margin: float) -> dict:
    """The highest score; within the margin of it, the earlier epoch."""
    epoch = lambda r: int(r["checkpoint"].split("-")[1])
    best = max(r["score"] for r in results)
    close = [r for r in results if best - r["score"] <= margin]
    winner = min(close, key=epoch)
    reason = ("highest score, no earlier epoch within the margin" if winner["score"] == best
              else "earlier epoch within the margin of the highest score")
    return {"checkpoint": winner["checkpoint"], "score": winner["score"], "reason": reason,
            "tie_margin": margin,
            "ranking": [{"checkpoint": r["checkpoint"], "score": r["score"]}
                        for r in sorted(results, key=lambda r: -r["score"])]}


def review_sheet(rows: list[dict], replies: list[dict], per_status: int) -> str:
    """A table for a person to judge: the same number of answers from each response type."""
    by_id = {r["id"]: r for r in replies}
    generator, chosen = random.Random(SEED), []
    for status in output.STATUSES:
        pool = [r for r in rows if r["status"] == status]
        chosen += sorted(generator.sample(pool, min(per_status, len(pool))),
                         key=lambda r: r["id"])
    cell = lambda text: text.replace("|", "/").replace("\n", "<br>")
    lines = ["# Writer answers for your judgement", "",
             "Truthful: is every statement supported by the evidence? Useful: does it do what",
             "was asked? Write yes or no, with a short note where it is no.", "",
             "| ID | Question | Evidence | Writer reply | Code cites | Truthful | Useful | Note |",
             "|---|---|---|---|---|---|---|---|"]
    for row in chosen:
        reply = by_id[row["id"]]
        evidence = " // ".join(e["text"] for e in row["evidence"]) or "none"
        lines.append(f"| {row['id']} | {cell(row['question'])} | {cell(evidence)} "
                     f"| {cell(reply['raw'])} | {cell(', '.join(reply['citations']) or 'none')} "
                     f"| | | |")
    return "\n".join(lines) + "\n"


def run(run_id: str, runs_dir: Path = trainer.RUNS_DIR, out_dir: Path = evaluate.OUT_DIR,
        score=evaluate.evaluate, log=print) -> dict:
    spec = load_registry().active("writer")
    settings = evaluate.load_writer_settings()
    rows, hashes = writer_data.validation()
    record = json.loads((runs_dir / spec.key / run_id / "run.json").read_text(encoding="utf-8"))
    saved = sorted((n for n in record["checkpoints"] if n.startswith("epoch-")),
                   key=lambda n: int(n.split("-")[1]))
    if not saved:
        raise DataError(f"{run_id} has no epoch checkpoints")

    def scored(baseline, run, checkpoint):
        file = out_dir / evaluate.result_name(spec.key, baseline, run, checkpoint)
        if file.is_file():
            found = json.loads(file.read_text(encoding="utf-8"))
            if found["data"] == hashes:
                log(f"kept {file.name}")
                return found
        found = score(spec, baseline, run, checkpoint, runs_dir, out_dir)
        log(evaluate.summary(found))
        return found

    for baseline in evaluate.BASELINES:
        scored(baseline, None, None)
    results = [scored(None, run_id, name) for name in saved]
    choice = {"model": spec.key, "run_id": run_id,
              **choose(results, settings["selection"]["tie_margin"]), "data": hashes}
    trainer.write_json(out_dir / "v1.json", choice)
    winner = next(r for r in results if r["checkpoint"] == choice["checkpoint"])
    sheet = out_dir / "review_answers.md"
    if sheet.exists():
        log(f"{sheet.name} exists and is left as it is")
    else:
        sheet.write_text(review_sheet(rows, winner["replies"],
                                      settings["review"]["per_status"]),
                         encoding="utf-8", newline="\n")
    log(f"V1: {choice['checkpoint']} ({choice['reason']})")
    return choice


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--run-id", required=True)
    parser.add_argument("--runs", type=Path, default=trainer.RUNS_DIR)
    parser.add_argument("--out", type=Path, default=evaluate.OUT_DIR)
    args = parser.parse_args(argv)
    try:
        run(args.run_id, args.runs, args.out)
    except (DomainError, ValueError, OSError) as exc:
        print(f"stopped: {exc}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
