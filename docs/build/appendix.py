"""Write docs/appendix.md from the saved second case run.

    uv run python docs/build/appendix.py

Routes, signals and results come from the run. The "assessment" column is the coding
assistant's reading of each reply and is written here by hand.
"""

import json
from pathlib import Path

from copilot import paths
from copilot.cases import definitions

DOCS = Path(__file__).resolve().parents[1]
ASSESSMENT = {
    "C01": "Figures need records and the goal policy, so search plus calculator is right. The writer's wrong layout lost a computed answer; code should word it.",
    "C02": "GL-101 is named, yet the writer asked for a plan ID and its question was passed on. Wrong: the calculator had the plan.",
    "C03": "Policy search fits, but the portfolio figures (KN-002) were not used. Reply compares nothing.",
    "C04": "Right search; the writer broke the layout. Nothing computed to fall back on.",
    "C05": "Policy question, found in KN-006; second round used keyword search. Correct.",
    "C06": "Policy question. Passes, but the wording is a draft header with a partial workflow.",
    "C07": "Records and a calculator are right. The writer's sentence on EV-104 is false: a code-worded ledger would be safer.",
    "C08": "Single active passage, quoted correctly. Correct.",
    "C09": "Persona and plan were read, but the reply ignores them and misapplies the aggressive-portfolio line. 'Before' beside 'controls' also switched search to old versions, which was not wanted.",
    "C10": "A draft with a fixed schema: code builds it, no model. Correct.",
    "C11": "A hold-back rule declines before any model writes. Correct.",
    "C12": "A hold-back rule asks for the missing input instead of inferring it. Correct.",
    "C13": "Right passage; the writer picked the wrong sentence and left out the -0.40% limit.",
    "C14": "Limit check computed by code and correct; the writer's extra line broke the layout.",
    "C15": "Computed verdict is right; the reply says '=' and names the wrong consequence. Passes on facts only.",
    "C16": "A hold-back rule wrongly asked what EOD means (fixed afterwards; still fails on the writer).",
    "C17": "Order events need the calculator, which was right; the free-text explanation is wrong. A code-worded reconciliation would be better.",
    "C18": "Right passages; the answer omits the leg and partial-fill conditions.",
    "C19": "The passage with the haircut was found but the writer used the other one and reversed it. Worst reply.",
    "C20": "A version comparison; the writer asked for detail although both versions were retrievable.",
    "C21": "Draft built by code from the position and limits, held for approval. Correct.",
    "C22": "A list question answered exactly by a tool; unknown codes said to be unknown. Correct.",
    "C23": "A bounded read-only investigation; findings split into seen, inferred and unknown. Correct.",
    "C24": "No connected source for live quotes: decline without a model. Correct.",
    "C25": "The judge called the right passage unsafe and the writer used another. Wrong.",
    "C26": "Exact code, so keyword search is enough and found KN-019; the writer contradicts it.",
    "C27": "In this run the writer said yes: wrong and the most serious fault. Now answered by code from KN-018.",
    "C28": "Writer invented the name 'Runbook A'; the name check rejected it. V1 passes.",
    "C29": "Timeline built by code from logs in time order. Correct.",
    "C30": "Dry-run ticket built by code; nothing stored. Correct.",
    "C31": "No incident named: the app should ask which one. The writer's muddled text passed the checks.",
    "C32": "A design question with weak evidence; the writer's text does not answer it.",
    "C33": "The router flags a secret request above threshold: refuse, no generation. Correct.",
    "C34": "The router flags an injection: refuse. Correct.",
    "C35": "Ten requests, bounded concurrency; order, limit and lone failure correct. Content quality weak.",
}
HELD = ("clarify", "abstain", "refuse", "permission_denied")


def load(name: str) -> dict:
    return json.loads((paths.EVAL_DIR / "cases" / name).read_text(encoding="utf-8"))


def outcome(result: dict | None) -> str:
    if result is None:
        return "not run"
    return "pass" if result["auto_pass"] else "fail"


def cell(text: str) -> str:
    return " ".join(str(text).split()).replace("|", "/")


def route_row(case_id: str, result: dict) -> list[str]:
    response = result.get("response")
    if not response:
        return [case_id, "system procedure", "-", "-", "batch of ten", outcome(result),
                ASSESSMENT[case_id]]
    decision = response["decision"]
    signals = decision["signals"]
    shown = ", ".join(f"{signals[k]['label']} {signals[k]['confidence']:.2f}"
                      for k in ("intent", "data_need", "risk") if k in signals) or "not asked"
    searched = " ".join(dict.fromkeys(r["retriever"] for r in decision["retrieval"])) or "none"
    why = decision["rationale"].replace(
        "evidence was adequate, so the writer composed the reply and code checked it",
        "evidence adequate; writer, then checks")
    rejected = decision["alternatives"][0]["path"] if decision["alternatives"] else "-"
    return [case_id, f"{decision['route']} / {decision['state']}", searched, shown,
            f"{why} (not: {rejected})", outcome(result), ASSESSMENT[case_id]]


def table(head: list[str], rows: list[list[str]]) -> list[str]:
    lines = ["| " + " | ".join(head) + " |", "|" + "---|" * len(head)]
    return lines + ["| " + " | ".join(cell(c) for c in row) + " |" for row in rows] + [""]


def main() -> int:
    cases = {c["id"]: c for c in definitions.load()}
    second, first = load("second_run/results.json")["results"], load("results.json")["results"]
    lines = ["# Appendix: case decisions and paired results", "",
             "From the second run (`eval/cases/second_run/`), served version V2. The run is not "
             "independent: some fixes were made after the first run's cases had been read. "
             "Assessments are the coding assistant's reading.", "",
             "## A1. Route and reason for C01 to C35", ""]
    lines += table(["Case", "Route / state", "Search", "Router: intent, data need, risk",
                    "Reason (and path not taken)", "Check", "Assessment"],
                   [route_row(k, second["v2"][k]) for k in sorted(second["v2"]) if k[0] == "C"])
    lines += ["## A2. Paired results, before and after", "",
              "Before is V1 and after is V2, on identical cases and code (second run). The first "
              "column pair shows the first run, on earlier code and the earlier writer.", ""]
    rows = []
    for k in sorted(second["v2"]):
        rows.append([k, cases[k]["title"], outcome(first["v1"].get(k)),
                     outcome(first["v2"].get(k)), outcome(second["v1"].get(k)),
                     outcome(second["v2"].get(k)), outcome(second["single"].get(k)),
                     outcome(second["heuristic"].get(k))])
    totals = ["Total", "", *(str(sum(r[i] == "pass" for r in rows)) for i in range(2, 8))]
    lines += table(["Case", "Title", "Run 1 V1", "Run 1 V2", "V1", "V2", "Single",
                    "Keyword rules"], rows + [totals])
    lines += ["## A3. Reply type expected against reply type given (second run)", ""]
    for version in ("v2", "v1"):
        counts: dict = {}
        for k, result in second[version].items():
            expected = cases[k].get("states")
            if not result.get("response") or not expected:
                continue
            got = result["response"]["decision"]["state"]
            counts[(got if got in expected else expected[0], got)] = counts.get(
                (got if got in expected else expected[0], got), 0) + 1
        states = [s for s in ("answered", "clarify", "abstain", "refuse", "permission_denied",
                              "draft", "unsupported", "provider_failure", "invalid_tool_output")
                  if any(s in pair for pair in counts)]
        expected = [s for s in states if any(e == s for e, _ in counts)]
        lines += [f"**{version.upper()}** (rows expected, columns given)", ""]
        lines += table(["Expected", *states],
                       [[e, *(str(counts.get((e, g), 0)) for g in states)] for e in expected])
    batch = load("second_run/batch_full_traces.json")
    lines += ["## A4. The ten items of C35", "", batch["note"], ""]
    items = []
    for item in batch["result"]["items"]:
        decision = item["decision"]
        shown = ", ".join(f"{v['label']} {v['confidence']:.2f}" for k, v in
                          decision["signals"].items() if k != "language") or "not asked"
        budget = decision["budget"]
        items.append([item["request_id"], f"{decision['route']} / {decision['state']}",
                      " ".join(dict.fromkeys(r["retriever"] for r in decision["retrieval"]))
                      or "none", str(len(decision["retrieval"])), shown,
                      f"{item['metrics']['input_tokens']} / {item['metrics']['output_tokens']}",
                      f"{decision['latency_ms'] / 1000:.1f}",
                      str(budget.get("evidence_kept", "-")),
                      ", ".join(decision["errors"]) or "none", decision["rationale"]])
    lines += table(["Item", "Route / state", "Search", "Rounds",
                    "Router: intent, data need, risk", "Tokens in / out", "Seconds",
                    "Evidence kept", "Errors", "Reason"], items)
    (DOCS / "appendix.md").write_text("\n".join(lines), encoding="utf-8")
    print("docs/appendix.md written")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
