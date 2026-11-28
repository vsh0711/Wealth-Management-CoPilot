"""Sheets a person fills in by hand. An existing sheet is never overwritten.

    uv run python -m copilot.cases.sheets answers       # 30 V2 writer answers
    uv run python -m copilot.cases.sheets citations     # after an approved case run
"""

import argparse
import json
import sys
from pathlib import Path

from copilot import paths
from copilot.domain.errors import DataError, DomainError
from copilot.writer import data as writer_data
from copilot.writer import evaluate as writer_evaluate
from copilot.writer import pipeline

ANSWERS = paths.EVAL_DIR / "writer" / "review_v2_answers.md"
CITATIONS = paths.EVAL_DIR / "cases" / "review_citations.md"
WANTED = 20  # citations offered; at least 10 are required


def cell(text: str) -> str:
    return str(text).replace("|", "/").replace("\n", "<br>")


def citation_sheet(record: dict, wanted: int = WANTED) -> str:
    """Cited sources of V2 case replies, spread over the cases: first one each, then more."""
    queues = []
    for case_id, result in sorted(record["results"]["v2"].items()):
        response = result.get("response")
        if response and response["evidence"]:
            queues.append([(case_id, response, e) for e in response["evidence"]])
    chosen, depth = [], 0
    while len(chosen) < wanted and any(len(q) > depth for q in queues):
        chosen += [q[depth] for q in queues if len(q) > depth][:wanted - len(chosen)]
        depth += 1
    lines = ["# Citations for your judgement", "",
             "For each row: does the cited source support what the reply says? Write yes, partly",
             "or no, with a short note where it is not yes. At least 10 rows are needed.", "",
             "| No | Case | Reply | Cited source | Source text | Supports | Note |",
             "|---|---|---|---|---|---|---|"]
    lines += [f"| {n} | {case} | {cell(r['answer'])} | {cell(e['source'])} | {cell(e['text'])} "
              "| | |" for n, (case, r, e) in enumerate(chosen, 1)]
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("what", choices=("answers", "citations"))
    args = parser.parse_args(argv)
    target = ANSWERS if args.what == "answers" else CITATIONS
    try:
        if target.exists():
            raise DataError(f"{target} already exists and is not overwritten")
        if args.what == "answers":
            rows, _ = writer_data.validation()
            settings = writer_evaluate.load_writer_settings()
            saved = _saved_v2()
            text = pipeline.review_sheet(rows, saved["replies"],
                                         settings["review"]["per_status"])
        else:
            record = paths.EVAL_DIR / "cases" / "results.json"
            if not record.is_file():
                raise DataError("run the cases first")
            text = citation_sheet(json.loads(record.read_text(encoding="utf-8")))
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8", newline="\n")
    except (DomainError, DataError, OSError, KeyError, ValueError) as exc:
        print(f"stopped: {exc}")
        return 1
    print(f"written: {target}")
    return 0


def _saved_v2() -> dict:
    """The Mac scoring of the V2 checkpoint in use, found through the settings."""
    from copilot.engine.settings import load_runtime
    from copilot.registry import load_registry

    run, checkpoint = load_runtime()["artifacts"]["writer"].split("/")
    name = writer_evaluate.result_name(load_registry().active("writer").key, None, run,
                                       checkpoint)
    return json.loads((paths.EVAL_DIR / "writer" / "mac" / name).read_text(encoding="utf-8"))


if __name__ == "__main__":
    sys.exit(main())
