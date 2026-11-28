"""Figures the question needs, worked out by code from the records and current policy."""

import re

from copilot.domain import facts
from copilot.domain.errors import DataError, DomainError, MissingInputError
from copilot.domain.goals import project_goal
from copilot.domain.ledger import reconcile_ledger
from copilot.domain.orders import reconcile_order
from copilot.domain.risk import Limit, check_limit, utilisation_percent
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
LEDGER_WORDS = r"deposit|posted|ledger|contributions?|total|count|jama|जमा"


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


def compute(question: str, hits: list, data, rules: dict):
    """Return (evidence items, missing input field or None, problems)."""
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
            wants = [make for make, pattern in GOAL_WORDS if re.search(pattern, text)]
            ledger = re.search(LEDGER_WORDS, text) and not wants
            if ledger:
                add(record.plan_id, lambda r=record: facts.ledger(
                    reconcile_ledger(r, data.all("contributions"))))
            elif wants or re.search(r"gap|shortfall|calculat|हिसाब", text):
                make = wants[0] if wants else facts.goal_monthly
                add(record.plan_id, lambda r=record, m=make: m(r, project_goal(r)))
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
            add(record.order_id, lambda r=record: facts.order(
                reconcile_order(r.order_id, events), events))
        elif hit.collection in ("logs", "incidents") and re.search(
                r"time|slow|latency|ms\b|load|import|log|der|समय|देरी", text):
            incident = record.incident_id
            if any(x.incident_id == incident for x in data.all("logs")):
                add(incident, lambda i=incident: facts.timing(
                    build_timeline(i, data.all("logs"))))
    return items, missing, problems
