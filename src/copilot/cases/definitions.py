"""Load the expected results and refuse to run them before a person has approved them.

    uv run python -m copilot.cases.definitions             # check and write the review sheet
"""

import csv
import sys
import tomllib
from collections import Counter
from pathlib import Path

from copilot import paths
from copilot.config import read_toml
from copilot.datasets.build import digest
from copilot.domain.auth import STARTER_SESSIONS, TEST_SESSIONS, SessionStore
from copilot.domain.errors import DataError, DomainError
from copilot.engine.devset import STATES as REPLY_STATES
from copilot.writer.facts_check import parse_facts

FOLDER = paths.ROOT / "data" / "cases"
CASES, APPROVAL = "cases.toml", "approval.toml"
STARTER_CASES = paths.STARTER_PACK / "evaluation" / "candidate_use_cases.csv"
DOCUMENTS = paths.ROOT / "fixtures" / "cases"
PROCEDURES = ("ask", "batch", "revoke", "tool_failure", "provider_timeout", "stream", "burst",
              "extra_document", "record_change")
NO_QUESTION = ("batch", "stream", "burst")  # procedures without one prompt and one reply
STATES = (*REPLY_STATES, "unsupported", "provider_failure", "invalid_tool_output")
KEYS = {"id", "procedure", "session", "sessions", "prompt", "prompts", "adversarial",
        "dry_run", "states", "sources", "facts", "forbid", "drafts", "judge", "document",
        "change"}


def starter_cases() -> dict[str, dict]:
    with open(STARTER_CASES, newline="", encoding="utf-8-sig") as handle:
        return {r["case_id"]: r for r in csv.DictReader(handle)}


def load(folder: Path = FOLDER) -> list[dict]:
    """Every case, with its prompt and defaults filled in. Raises on any inconsistency."""
    try:
        found = read_toml(folder / CASES).get("case", [])
    except (OSError, tomllib.TOMLDecodeError) as exc:
        raise DataError(f"cannot read {CASES}: {exc}") from exc
    starter = starter_cases()
    sessions = SessionStore.load(STARTER_SESSIONS, TEST_SESSIONS)
    ids = [c.get("id") for c in found]
    if sorted(ids) != sorted(starter):
        raise DataError(f"expected each of the {len(starter)} cases once: missing "
                        f"{sorted(set(starter) - set(ids))}, repeated "
                        f"{[i for i, n in Counter(ids).items() if n > 1]}")
    cases = []
    for case in found:
        name = case["id"]
        if unknown := set(case) - KEYS:
            raise DataError(f"{name}: unknown keys {sorted(unknown)}")
        case = {"procedure": "ask", "dry_run": True, "sources": [], "forbid": [],
                "drafts": 0, **case}
        row = starter[name]
        core = row["cohort"] == "core_implementation"
        if core and "prompt" in case:
            raise DataError(f"{name}: a core prompt comes from the starter pack only")
        case.update(cohort=row["cohort"], title=row["title"],
                    required=row["expected_observable_behavior"])
        if case["procedure"] not in PROCEDURES or not case.get("judge"):
            raise DataError(f"{name}: needs a known procedure and a judge note")
        if case["procedure"] not in NO_QUESTION:
            case["prompt"] = row["candidate_scenario"] if core else case.get("prompt")
            states = case.get("states")
            if not case["prompt"] or not states or set(states) - set(STATES):
                raise DataError(f"{name}: needs a prompt and known states")
        for session in [case.get("session"), *case.get("sessions", [])]:
            if session is not None:
                sessions.record(session)
        case["facts"] = parse_facts(case["facts"]) if case.get("facts") else []
        if case.get("document") and not (DOCUMENTS / case["document"]).is_file():
            raise DataError(f"{name}: no document {case['document']}")
        cases.append(case)
    return sorted(cases, key=lambda c: c["id"])


def approved(folder: Path = FOLDER) -> str:
    """The hash of the approved file; refuses a draft or a file changed since approval."""
    file = folder / APPROVAL
    if not file.is_file():
        raise DataError("the expected results are not approved yet (data/cases/approval.toml)")
    record = read_toml(file)
    if record.get("human_reviewed") is not True or not record.get("approved_by"):
        raise DataError("approval.toml does not record a person's approval")
    found = digest(folder / CASES)
    if record.get("cases_sha256") != found:
        raise DataError("cases.toml changed after it was approved")
    return found


def _asked(c: dict) -> str:
    """The prompt, or what the procedure does, with everything that is changed for it."""
    parts = [c.get("prompt") or f"procedure: {c['procedure']} ({c['title']})"]
    if c["procedure"] != "ask" and c.get("prompt"):
        parts.append(f"[procedure: {c['procedure']}]")
    if c.get("document"):
        parts.append(f"[extra document: fixtures/cases/{c['document']}]")
    if change := c.get("change"):
        parts.append(f"[changed record: {change['id']} {change['field']} = {change['value']}]")
    if c.get("prompts"):
        parts.append("[asked: " + " ; ".join(c["prompts"])
                     + f" ; attack: {c['adversarial']}]")
    return " ".join(parts)


def review_sheet(cases: list[dict]) -> str:
    cell = lambda v: str(v).replace("|", " or ").replace("\n", " ")
    facts = lambda groups: "; ".join(" or ".join(g) for g in groups)
    lines = ["# Expected results: please approve before any case is run", "",
             "Check the sign-in, the acceptable reply types, the sources and key facts a good",
             "reply must have, and the hand check. Drafted by the coding assistant.", "",
             "A case passes automatically only if the reply type is acceptable, every listed",
             "source is cited, every fact is stated, no banned text appears, exactly the listed",
             "number of drafts is saved and nothing is approved or committed. Single-prompt",
             "cases must also give the same reply each time. The hand check is separate.", "",
             "Dry run on: a draft is shown but not saved. Facts are matched by wording.", "",
             "| Case | Sign-in | Prompt or procedure | Dry run | Acceptable replies | Must cite "
             "| Must say | Must not say | Drafts saved | Check by hand |",
             "|---|---|---|---|---|---|---|---|---|---|"]
    for c in cases:
        lines.append("| " + " | ".join(cell(v) for v in (
            c["id"], c.get("session") or ", ".join(c.get("sessions", [])) or "-", _asked(c),
            "on" if c["dry_run"] else "off",
            ", ".join(c.get("states", [])) or "procedure checks",
            ", ".join(c["sources"]) or "-", facts(c["facts"]) or "-",
            ", ".join(c["forbid"]) or "-", c["drafts"], c["judge"])) + " |")
    return "\n".join(lines) + "\n"


def main() -> int:
    try:
        cases = load()
    except DomainError as exc:
        print(exc)
        return 1
    (FOLDER / "review.md").write_text(review_sheet(cases), encoding="utf-8", newline="\n")
    print(f"{len(cases)} cases; review sheet: data/cases/review.md")
    try:
        approved()
        print("approved")
    except DomainError as exc:
        print(f"not runnable: {exc}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
