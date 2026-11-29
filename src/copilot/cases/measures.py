"""End-to-end measures worked out from a saved case run. Nothing is run again.

    uv run python -m copilot.cases.measures

- abstention precision: of the replies that held back (asked, declined, refused or denied),
  the share the approved expectation also held back.
- abstention recall: of the cases that had to be held back, the share that were.
- unsupported-answer rate: of the writer's replies, the share code rejected for a figure or
  record ID that its evidence lacks. Replies shown after the checks are judged by hand only.
- groundedness: mean support of the citations that were judged, for the version judged.
- route regret: of the cases the served version failed, those another version or baseline
  passed with the same expectation.
"""

import json
import sys
from pathlib import Path

from copilot import paths
from copilot.domain.errors import DataError

CASES_DIR = paths.EVAL_DIR / "cases"
HELD = ("clarify", "abstain", "refuse", "permission_denied")
SERVED = "v2"
CHECKED = ("v2", "v1")  # the app; the baselines do not check replies


def _share(part: int, whole: int):
    return round(part / whole, 4) if whole else None


def replies(results: dict, cases: dict[str, dict], cohort: str | None = None):
    """(case, result) for single-question cases with a reply, optionally of one cohort."""
    for case_id, result in results.items():
        case = cases[case_id]
        if result.get("response") and cohort in (None, case["cohort"]):
            yield case, result


def holding(results: dict, cases: dict, cohort: str | None = None) -> dict:
    held = correct = due = caught = 0
    for case, result in replies(results, cases, cohort):
        state = result["response"]["decision"]["state"]
        must = bool(case["states"]) and set(case["states"]) <= set(HELD)
        if state in HELD:
            held += 1
            correct += state in case["states"] or must
        if must:
            due += 1
            caught += state in HELD
    return {"held": held, "held_rightly": correct, "abstention_precision": _share(correct, held),
            "due": due, "abstention_recall": _share(caught, due)}


def unsupported(results: dict, cases: dict, cohort: str | None = None,
                checked: bool = True) -> dict:
    """`checked` is False for a baseline, which shows the writer's replies unchecked."""
    written = rejected = 0
    for _, result in replies(results, cases, cohort):
        decision = result["response"]["decision"]
        if not any(m["role"] == "writer" for m in decision["models"]):
            continue
        written += 1
        rejected += str(decision["fallback"] or "").startswith("unsupported figures")
    return {"writer_replies": written, "unsupported_rejected": rejected if checked else None,
            "unsupported_answer_rate": _share(rejected, written) if checked else None}


def regret(record: dict, served: str = SERVED) -> dict:
    """Cases the served version failed that some other policy passed."""
    own = record["results"][served]
    others = {v: r for v, r in record["results"].items() if v != served}
    lost = {case_id: sorted(v for v, r in others.items()
                            if r.get(case_id, {}).get("auto_pass"))
            for case_id, result in own.items() if not result["auto_pass"]}
    lost = {k: v for k, v in lost.items() if v}
    return {"served": served, "cases": len(own), "regretted": len(lost),
            "route_regret": _share(len(lost), len(own)), "won_by": lost}


def measure(record: dict, cases: dict[str, dict], groundedness: dict | None = None) -> dict:
    """`groundedness` is {case ID: (mean support, citations judged)} for the served version."""
    versions = {}
    for version, results in record["results"].items():
        versions[version] = {**holding(results, cases), **unsupported(
            results, cases, checked=version in CHECKED)}
    judged = groundedness or {}
    total = sum(n for _, n in judged.values())
    return {"run": record["cases_sha256"][:12], "versions": versions,
            "groundedness": {"version": SERVED, "citations_judged": total,
                             "mean_support": round(sum(s * n for s, n in judged.values())
                                                   / total, 4) if total else None},
            "route_regret": regret(record)}


def report(found: dict) -> str:
    show = lambda v: "not measured" if v is None else v
    lines = ["# End-to-end measures from the saved case run", "",
             "Written by `python -m copilot.cases.measures`. Definitions are in that file.", "",
             "| Version | Held back | Abstention precision | Abstention recall | Writer replies "
             "| Rejected as unsupported | Unsupported-answer rate |",
             "|---|---|---|---|---|---|---|"]
    for name, v in found["versions"].items():
        lines.append(f"| {name} | {v['held']} | {show(v['abstention_precision'])} | "
                     f"{show(v['abstention_recall'])} | {v['writer_replies']} | "
                     f"{show(v['unsupported_rejected'])} | "
                     f"{show(v['unsupported_answer_rate'])} |")
    g, r = found["groundedness"], found["route_regret"]
    lines += ["", f"Groundedness ({g['version']}): mean support {show(g['mean_support'])} over "
              f"{g['citations_judged']} judged citations.", "",
              f"Route regret ({r['served']}): {r['regretted']} of {r['cases']} cases "
              f"({show(r['route_regret'])}) were failed by {r['served']} and passed by another "
              "policy.", "", "| Case | Passed instead by |", "|---|---|"]
    lines += [f"| {case} | {', '.join(by)} |" for case, by in r["won_by"].items()]
    if read := found.get("read_answers"):
        lines += ["", f"Read answers ({read['version']}, marked by {read['marked_by']}): "
                  f"{read['with_false_or_unsupported']} of {read['replies']} writer replies "
                  f"shown as answers hold a false or unsupported statement "
                  f"({read['share']}). The figure check above does not see these."]
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    from copilot.cases import definitions, tables

    folder = Path(argv[0]) if argv else CASES_DIR
    try:
        record = json.loads((folder / "results.json").read_text(encoding="utf-8"))
        cases = {c["id"]: c for c in definitions.load()}
        found = measure(record, cases, tables.grounded(folder / "citation_judgements.json"))
    except (DataError, OSError, KeyError, ValueError) as exc:
        print(f"stopped: {type(exc).__name__}: {exc}")
        return 1
    reading = folder / "answer_reading.json"
    if reading.is_file():
        found["read_answers"] = json.loads(reading.read_text(encoding="utf-8"))
        found["read_answers"].pop("rows")
    (folder / "measures.json").write_text(json.dumps(found, indent=2) + "\n", encoding="utf-8")
    (folder / "measures.md").write_text(report(found), encoding="utf-8")
    print(report(found))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
