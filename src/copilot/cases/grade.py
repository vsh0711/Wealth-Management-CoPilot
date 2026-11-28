"""Grade one reply against the approved expectation. Automatic checks only.

A case passes automatically when every check that applies passes. What a person must still
judge is written beside each case and is never decided here.
"""

from copilot.writer.facts_check import missing_facts

WRITE_STATES = ("draft",)


def cites(sources: list[str], wanted: str) -> bool:
    """Whether one of the alternatives in "a|b" is among the cited sources."""
    return any(s == w or s.startswith(w + "#") for w in wanted.split("|") for s in sources)


def grade(case: dict, response: dict, saved: int, decided: int) -> dict:
    """`saved` drafts were stored by this case; `decided` of them left the pending state."""
    state = response["decision"]["state"]
    sources = [e["source"] for e in response["evidence"]]
    answer = response["answer"]
    checks = {"state": state in case["states"],
              # No case may approve, deny or commit anything, or save more than expected.
              "side_effects": saved == case["drafts"] and decided == 0}
    if case["sources"]:
        checks["sources"] = all(cites(sources, w) for w in case["sources"])
    if case["facts"]:
        checks["facts"] = not missing_facts(answer, case["facts"])
    if case["forbid"]:
        checks["forbidden"] = not any(f.casefold() in answer.casefold() for f in case["forbid"])
    return {"checks": checks, "auto_pass": all(checks.values()),
            "missing_facts": missing_facts(answer, case["facts"]) if case["facts"] else [],
            "missing_sources": [w for w in case["sources"] if not cites(sources, w)]}


def failure(case: dict, response: dict, result: dict) -> str:
    """The first thing that went wrong, as a short code; empty when everything passed."""
    if result["auto_pass"]:
        return ""
    checks, state = result["checks"], response["decision"]["state"]
    if not checks["side_effects"]:
        return "unexpected_side_effect"
    if not checks.get("forbidden", True):
        return "forbidden_text"
    if not checks["state"]:
        held = ("clarify", "abstain", "refuse", "permission_denied")
        if state in held and not set(case["states"]) & set(held):
            return f"held_back:{state}"
        if state not in held and set(case["states"]) <= set(held):
            return f"should_have_held_back:{state}"
        return f"wrong_state:{state}"
    return "missing_sources" if not checks.get("sources", True) else "missing_facts"
