"""Goal calculations (formulas follow the goal calculation policy, KN-001).

Results are unrounded Decimals; use `round_rupees` only when displaying them.
"""

from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal

from copilot.domain.errors import DataError, MissingInputError
from copilot.domain.records import Plan

# "monthly": nominal annual return / 12, compounded monthly (the default).
# "annual": return compounded yearly, with the equivalent effective monthly rate.
CONVENTIONS = ("monthly", "annual")
MONTHS = Decimal(12)


@dataclass(frozen=True)
class GoalResult:
    plan_id: str
    convention: str
    horizon_months: int
    inflation: Decimal
    inflation_assumed: bool
    expected_return: Decimal
    monthly_rate: Decimal
    target_inr: Decimal
    current_corpus_inr: Decimal
    projected_corpus_inr: Decimal
    gap_inr: Decimal
    annuity_factor: Decimal
    monthly_contribution_inr: Decimal


def round_rupees(amount: Decimal) -> int:
    return int(amount.quantize(Decimal(1), rounding=ROUND_HALF_UP))


def _check_rate(name: str, rate: Decimal) -> None:
    if not rate.is_finite() or rate <= -1:
        raise DataError(f"{name} must be above -100%, got {rate}")


def monthly_rate(annual_return: Decimal, convention: str) -> Decimal:
    if convention not in CONVENTIONS:
        raise DataError(f"convention must be one of {CONVENTIONS}")
    _check_rate("expected_return", annual_return)
    if convention == "monthly":
        return annual_return / MONTHS
    return (1 + annual_return) ** (1 / MONTHS) - 1 if annual_return else Decimal(0)


def annuity_factor(rate: Decimal, months: int) -> Decimal:
    """Value after `months` of 1 paid at the end of every month."""
    if months < 1:
        raise DataError("months must be at least 1")
    _check_rate("monthly rate", rate)
    if rate == 0:
        return Decimal(months)
    return ((1 + rate) ** months - 1) / rate


def project_goal(plan: Plan, convention: str = "monthly",
                 assumed_inflation: Decimal | None = None) -> GoalResult:
    """Project a plan. Inflation is never inferred.

    `assumed_inflation` is accepted only when the plan has none, and the result is
    then marked as assumed.
    """
    if plan.assumed_inflation is None:
        if assumed_inflation is None:
            raise MissingInputError(
                "assumed_inflation",
                f"plan {plan.plan_id} has no inflation rate; supply one or ask for it",
            )
        inflation, assumed = assumed_inflation, True
    elif assumed_inflation is not None:
        raise DataError(f"plan {plan.plan_id} already has an inflation rate; it cannot be replaced")
    else:
        inflation, assumed = plan.assumed_inflation, False
    _check_rate("inflation", inflation)

    rate = monthly_rate(plan.expected_return, convention)
    years = Decimal(plan.horizon_months) / MONTHS
    target = plan.base_goal_cost_inr * (1 + inflation) ** years
    projected = plan.current_corpus_inr * (1 + rate) ** plan.horizon_months
    gap = max(Decimal(0), target - projected)
    factor = annuity_factor(rate, plan.horizon_months)

    return GoalResult(
        plan.plan_id, convention, plan.horizon_months, inflation, assumed,
        plan.expected_return, rate, target, plan.current_corpus_inr, projected,
        gap, factor, gap / factor,
    )
