"""Figures the question needs, worked out by code from the records and current policy."""

import re

from copilot.domain import facts
from copilot.domain.errors import DataError, DomainError, MissingInputError
from copilot.domain.goals import project_goal, round_rupees
from copilot.domain.ledger import reconcile_ledger
from copilot.domain.orders import reconcile_order
from copilot.domain.risk import (Limit, check_limit, exposure, exposure_at_default,
                                 utilisation_percent)
from copilot.domain.timeline import build_timeline

# Policy limits are read from the document in force, never written here.
LIMITS = {
    "day": (re.compile(r"day_pnl_pct\s*<=\s*(-\d+(?:\.\d+)?)%"), "<="),
    "carry": (re.compile(r"carry must not exceed\s*(\d+(?:\.\d+)?)%"), ">"),
    "quarter": (re.compile(r"quarterly return\s*<=\s*(-\d+(?:\.\d+)?)%"), "<="),
}
GOAL_WORDS = (
    (facts.goal_monthly, r"month|sip|mahin|महीन|contribution needed"),
    (facts.goal_projected, r"project|grow|corpus|savings|bachat|बचत"),
    (facts.goal_target, r"target|cost|inflat|लक्ष्य|महँगाई"),
)
GAP_WORDS = r"\bgap\b|shortfall"
LEDGER_WORDS = r"deposit|posted|ledger|contributions?|total|count|jama|जमा"
EXPOSURE_WORDS = r"\bexposure|एक्सपोज़र"
# The haircut is read from the policy in force, never written here.
HAIRCUT = re.compile(r"(\d+(?:\.\d+)?)%\s*(?:illustrative\s+)?haircut")
# Amounts a question may state for a collateral cover estimate.
AMOUNT = (r"(?:(?!stress|margin|collateral|haircut)[^\d.;?]){0,30}?"  # no other input between
          r"(?<![\w.-])(\d[\d,]*(?:\.\d+)?)(?![\d%])")
COVER_INPUTS = {"stress_exposure": r"\bstress(?:ed)?\b", "unsettled_margin": r"\bmargin\b",
                "collateral": r"\bcollateral\b"}


def limits(documents: dict, states: dict) -> dict:
    from decimal import Decimal

    found = {}
    for doc_id, doc in documents.items():
        if states.get(doc_id) != "current":
            continue
        for name, (pattern, op) in LIMITS.items():
            if match := pattern.search(doc.body):
                found.setdefault(name, Limit(Decimal(match.group(1)), op, doc_id))
    return found


def goal_figures(text: str) -> list:
    """The goal sentences a question asks for, in the order they build on each other."""
    wanted = {make for make, pattern in GOAL_WORDS if re.search(pattern, text)}
    if re.search(GAP_WORDS, text) or (not wanted and re.search(r"calculat|हिसाब", text)):
        wanted.add(facts.goal_monthly)  # the sentence that states the gap
    if facts.goal_monthly in wanted:
        wanted.discard(facts.goal_target)  # it already states the target
    order = (facts.goal_target, facts.goal_projected, facts.goal_monthly)
    return [make for make in order if make in wanted]


def code_meanings(documents: dict, visible, codes) -> dict:
    """{code: (sentence, document ID)} for codes a visible document in force mentions."""
    found = {}
    for code in codes:
        for doc_id in sorted(visible):
            for sentence in re.split(r"(?<=[.!?])\s+", " ".join(documents[doc_id].body.split())):
                if re.search(rf"(?<![\w-]){re.escape(code)}(?![\w-])", sentence):
                    found.setdefault(code, (sentence, doc_id))
    return found


def stated_amounts(question: str) -> dict:
    """The collateral inputs a question states, as {name: text of the number}."""
    text = question.lower()
    found = {}
    for name, word in COVER_INPUTS.items():
        if match := re.search(word + AMOUNT, text):
            found[name] = match.group(1).replace(",", "")
    return found


def states_inputs(question: str) -> bool:
    """Whether the question itself gives the inputs of a calculation (no record needed)."""
    found = stated_amounts(question)
    return "stress_exposure" in found and len(found) > 1


def _cover(question: str, documents: dict, states: dict):
    """(evidence item or None, missing input or None) for a collateral cover estimate."""
    from decimal import Decimal

    if not states_inputs(question):
        return None, None
    policy = next(((d, m) for d, doc in sorted(documents.items())
                   if states.get(d) == "current" and (m := HAIRCUT.search(doc.body))), None)
    if policy is None:
        return None, None
    given = stated_amounts(question)
    if absent := [name for name in COVER_INPUTS if name not in given]:
        return None, absent[0]
    doc_id, match = policy
    values = [Decimal(given[name]) for name in COVER_INPUTS]
    haircut = Decimal(match.group(1)) / 100
    result = exposure_at_default(*values, haircut, doc_id)
    return {"source": f"computed:{doc_id}",
            "text": facts.cover(*values, haircut, result)}, None


def _exposure(pod_id: str, data) -> str:
    own = [p for p in data.all("positions") if p.pod_id == pod_id]
    found = exposure(own)
    return (f"{facts.PREFIX} for {pod_id}: gross exposure Rs {round_rupees(found.gross_inr):,} "
            f"(sum of absolute position notionals); net exposure Rs "
            f"{round_rupees(found.net_inr):,} (sum of signed notionals); live positions "
            f"{', '.join(found.included) or 'none'}; left out for status "
            f"{', '.join(found.excluded) or 'none'}. No end-of-day exposure snapshot is "
            f"supplied.")


def _rejection(summary, meanings: dict) -> str:
    parts = []
    for event in summary.events:
        if event.type != "REJECT":
            continue
        code = event.error_code or "(no code)"
        known = meanings.get(code)
        meaning = f"{known[1]} says: {known[0]}" if known else \
            "no approved document defines this code"
        parts.append(f"rejected quantity {event.quantity} with error code {code} in event "
                     f"{event.exchange_event_id}; {meaning}")
    filled = f" Filled quantity {summary.filled}." if summary.ordered is None else ""
    return f"{facts.PREFIX} for {summary.order_id}: {'; '.join(parts)}.{filled}"


def compute(question: str, hits: list, data, rules: dict, documents: dict | None = None,
            states: dict | None = None):
    """Return (evidence items, missing input field or None, problems).

    `states` are the documents the session may read that are in force."""
    from decimal import Decimal

    items, problems, missing = [], [], None
    text = question.lower()
    asked = {h.matched for h in hits}

    def add(subject: str, make):
        nonlocal missing
        try:
            sentence = make()
        except MissingInputError as exc:
            missing = exc.field
            return
        except (DataError, DomainError, KeyError, ArithmeticError) as exc:
            problems.append(f"{subject}: {exc}")
            return
        item = {"source": f"computed:{subject}", "text": sentence}
        if item not in items:
            items.append(item)

    for hit in hits:
        record = hit.record
        if hit.collection == "plans":
            wants = goal_figures(text)
            ledger = re.search(LEDGER_WORDS, text) and not wants
            if ledger:
                add(record.plan_id, lambda r=record: facts.ledger(
                    reconcile_ledger(r, data.all("contributions"))))
            elif wants:
                add(record.plan_id, lambda r=record, w=wants: " ".join(
                    make(r, project_goal(r)) for make in w))
        elif hit.collection == "pods" and re.search(EXPOSURE_WORDS, text):
            if record.pod_id in asked:
                add(record.pod_id, lambda r=record: _exposure(r.pod_id, data))
        elif hit.collection == "pods" and "day" in rules:
            if record.pod_id in asked:
                add(record.pod_id, lambda r=record: facts.day_result(
                    r.pod_id, check_limit(r.day_pnl_percent, rules["day"])))
        elif hit.collection == "positions" and "carry" in rules:
            if record.position_id in asked:
                def carry(r=record):
                    capital = data.get("pods", r.pod_id).sod_capital_inr
                    used = utilisation_percent(r.overnight_notional_inr, capital)
                    return facts.carry(r.position_id, r.overnight_notional_inr, capital, used,
                                       check_limit(used, rules["carry"]))
                add(record.position_id, carry)
        elif hit.collection == "strategies" and "quarter" in rules:
            add(record.strategy_id, lambda r=record: facts.quarter_result(
                r.strategy_id, check_limit(r.quarter_return_percent, rules["quarter"])))
        elif hit.collection == "order_events":
            events = data.all("order_events")

            def order_text(r=record):
                summary = reconcile_order(r.order_id, events)
                meanings = code_meanings(documents or {}, states or {},
                                         summary.rejection_codes)
                if not summary.rejection_codes:
                    return facts.order(summary, events)
                rejected = _rejection(summary, meanings)
                if summary.ordered is None and not summary.filled:
                    return rejected
                return f"{facts.order(summary, events)} {rejected}"

            add(record.order_id, order_text)
        elif hit.collection in ("logs", "incidents") and re.search(
                r"time|slow|latency|ms\b|load|import|log|der|समय|देरी", text):
            incident = record.incident_id
            if any(x.incident_id == incident for x in data.all("logs")):
                add(incident, lambda i=incident: facts.timing(
                    build_timeline(i, data.all("logs"))))
    try:
        item, absent = _cover(question, documents or {}, states or {})
    except (DataError, DomainError, ArithmeticError) as exc:
        problems.append(f"cover estimate: {exc}")
    else:
        items += [item] if item else []
        missing = missing or absent
    return items, missing, problems
