"""Figures worked out by code, written as sentences the writer model can copy.

The writer never calculates. The same functions build its training evidence and, at run
time, the evidence for a real request.
"""

from collections.abc import Iterable
from datetime import date
from decimal import Decimal

from copilot.domain.goals import GoalResult, round_rupees
from copilot.domain.ledger import LedgerSummary
from copilot.domain.orders import OrderSummary
from copilot.domain.records import OrderEvent, Plan
from copilot.domain.risk import CollateralResult, ThresholdResult
from copilot.domain.timeline import Timeline

PREFIX = "Computed by code"
CENT = Decimal("0.01")


def _money(amount: Decimal) -> str:
    return f"{round_rupees(amount):,}"


def _percent(value: Decimal) -> str:
    return f"{value.quantize(CENT)}%"


def _years(months: int) -> str:
    return str(months // 12) if months % 12 == 0 else str(Decimal(months) / 12)


def goal_target(plan: Plan, result: GoalResult) -> str:
    return (f"{PREFIX} for {plan.plan_id}: inflated target Rs {_money(result.target_inr)} "
            f"(working: {_money(plan.base_goal_cost_inr)} x {1 + result.inflation}^"
            f"{_years(result.horizon_months)} = {_money(result.target_inr)}; "
            f"{_percent(result.inflation * 100)} yearly inflation over "
            f"{result.horizon_months} months).")


def goal_projected(plan: Plan, result: GoalResult) -> str:
    return (f"{PREFIX} for {plan.plan_id}: current savings Rs "
            f"{_money(result.current_corpus_inr)} are projected to reach Rs "
            f"{_money(result.projected_corpus_inr)} (working: "
            f"{_money(result.current_corpus_inr)} x (1 + {result.expected_return}/12)^"
            f"{result.horizon_months} = {_money(result.projected_corpus_inr)}; "
            f"{_percent(result.expected_return * 100)} nominal annual return compounded "
            f"monthly).")


def goal_monthly(plan: Plan, result: GoalResult) -> str:
    factor = result.annuity_factor.quantize(Decimal("0.001"))
    return (f"{PREFIX} for {plan.plan_id}: inflated target Rs {_money(result.target_inr)}; "
            f"projected value of current savings Rs {_money(result.projected_corpus_inr)}; "
            f"funding gap Rs {_money(result.gap_inr)}; {result.horizon_months}-month annuity "
            f"factor {factor}; monthly contribution Rs "
            f"{_money(result.monthly_contribution_inr)} (working: {_money(result.gap_inr)} "
            f"divided by {factor} = {_money(result.monthly_contribution_inr)}). Assumes "
            f"{_percent(result.inflation * 100)} yearly inflation, "
            f"{_percent(result.expected_return * 100)} nominal annual return applied monthly, "
            f"end-of-month payments.")


def ledger(summary: LedgerSummary) -> str:
    amounts = {e.event_id: e.amount_inr for e in summary.events}
    working = " + ".join(_money(amounts[i]) for i in summary.posted_ids)
    return (f"{PREFIX} for {summary.plan_id}: posted deposits {working} = Rs "
            f"{_money(summary.posted_total_inr)}; counted {', '.join(summary.posted_ids)}; "
            f"excluded {', '.join(summary.excluded_ids) or 'none'}.")


def carry(subject: str, notional: Decimal, capital: Decimal, used: Decimal,
          check: ThresholdResult) -> str:
    verdict = "above" if check.breached else "not above"
    return (f"{PREFIX} for {subject}: overnight notional {_money(abs(notional))} / capital "
            f"{_money(capital)} = {_percent(used)} of capital, which is {verdict} the "
            f"{_percent(check.limit.value)} ceiling in {check.limit.source_doc_id}.")


def day_result(subject: str, check: ThresholdResult) -> str:
    verdict = "reached" if check.breached else "not reached"
    return (f"{PREFIX} for {subject}: day result {_percent(check.observed)} of start-of-day "
            f"capital (as a fraction {(check.observed / 100).normalize():f}); the "
            f"{_percent(check.limit.value)} loss stop in {check.limit.source_doc_id} is "
            f"{verdict}.")


def quarter_result(subject: str, check: ThresholdResult) -> str:
    verdict = "reached" if check.breached else "not reached"
    return (f"{PREFIX} for {subject}: quarterly return {_percent(check.observed)}; the "
            f"{_percent(check.limit.value)} review level in {check.limit.source_doc_id} is "
            f"{verdict}.")


def order(summary: OrderSummary, events: Iterable[OrderEvent]) -> str:
    fills: dict[str, int] = {}
    for event in events:
        if event.order_id == summary.order_id and event.type == "FILL":
            fills.setdefault(event.fill_id, event.quantity)
    parts = " + ".join(f"{quantity}" for quantity in fills.values()) or "0"
    named = ", ".join(f"{name} ({quantity})" for name, quantity in fills.items()) or "none"
    ordered = "unknown" if summary.ordered is None else summary.ordered
    left = "unknown" if summary.open is None else summary.open
    repeated = " Repeated fill messages are counted once." if any(
        "repeated" in issue for issue in summary.issues) else ""
    return (f"{PREFIX} for {summary.order_id}: ordered {ordered}; fills {named}; filled "
            f"{parts} = {summary.filled}; cancelled {summary.cancelled}; open {left} "
            f"(working: {ordered} - {summary.filled} - {summary.cancelled} = {left})."
            f"{repeated}")


def timing(timeline: Timeline) -> str:
    working = " + ".join(f"{part.duration_ms:,}" for part in timeline.contributors)
    top = timeline.contributors[0]
    return (f"{PREFIX} for {timeline.incident_id}: logged work {working} = "
            f"{timeline.logged_ms:,} ms; clock window {timeline.wall_clock_ms:,} ms; "
            f"unexplained {timeline.unexplained_ms:,} ms. Largest step {top.event}: "
            f"{top.duration_ms:,} ms, {round(top.share_percent)}% of logged work.")


def cover(stress: Decimal, margin: Decimal, pledged: Decimal, haircut: Decimal,
          result: CollateralResult) -> str:
    eligible = f"{result.eligible_collateral_inr.normalize():f}"
    raw = f"{(stress + margin - result.eligible_collateral_inr).normalize():f}"
    floor = " The result was negative, so it is reported as nil." if result.floored_at_zero \
        else ""
    return (f"{PREFIX}: eligible collateral {pledged} x {1 - haircut} = {eligible}; "
            f"{stress} + {margin} - {eligible} = {raw}; cover estimate Rs "
            f"{_money(result.exposure_at_default_inr)}.{floor}")


def effective_from(doc_id: str, day: date) -> str:
    return f"{PREFIX}: {doc_id} applies from {day.isoformat()}."
