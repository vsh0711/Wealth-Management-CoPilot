"""Threshold checks, exposure and collateral arithmetic.

No policy limit is written here. Callers pass each limit with the document it came from.
"""

import operator
from collections.abc import Iterable
from dataclasses import dataclass
from decimal import Decimal

from copilot.domain.errors import DataError
from copilot.domain.records import Position

# The comparison that means "breached", taken from the policy wording.
OPERATORS = {">": operator.gt, ">=": operator.ge, "<": operator.lt, "<=": operator.le}


def _require_decimal(name: str, value: object) -> None:
    # Floats are refused because 1.00% can become 1.0000000000000002.
    if not isinstance(value, Decimal) or not value.is_finite():
        raise DataError(f"{name} must be a finite Decimal, got {value!r}")


@dataclass(frozen=True)
class Limit:
    value: Decimal
    breach_when: str
    source_doc_id: str
    unit: str = "percent"

    def __post_init__(self):
        _require_decimal("limit value", self.value)
        if self.breach_when not in OPERATORS:
            raise DataError(f"breach_when must be one of {sorted(OPERATORS)}")
        if not self.source_doc_id.strip():
            raise DataError("a limit needs its source document ID")


@dataclass(frozen=True)
class ThresholdResult:
    breached: bool
    observed: Decimal
    limit: Limit


def check_limit(observed: Decimal, limit: Limit) -> ThresholdResult:
    """Compare unrounded values."""
    _require_decimal("observed value", observed)
    return ThresholdResult(OPERATORS[limit.breach_when](observed, limit.value), observed, limit)


def utilisation_percent(notional_inr: Decimal, capital_inr: Decimal) -> Decimal:
    _require_decimal("notional", notional_inr)
    _require_decimal("capital", capital_inr)
    if capital_inr <= 0:
        raise DataError("capital must be above zero")
    return abs(notional_inr) * 100 / capital_inr


@dataclass(frozen=True)
class Exposure:
    gross_inr: Decimal
    net_inr: Decimal
    included: tuple[str, ...]
    excluded: tuple[str, ...]  # positions left out because of their status


def exposure(positions: Iterable[Position], statuses: tuple[str, ...] = ("live",)) -> Exposure:
    positions = list(positions)
    used = [x for x in positions if x.status in statuses]
    return Exposure(
        sum((abs(x.overnight_notional_inr) for x in used), Decimal(0)),
        sum((x.overnight_notional_inr for x in used), Decimal(0)),
        tuple(x.position_id for x in used),
        tuple(x.position_id for x in positions if x.status not in statuses),
    )


@dataclass(frozen=True)
class CollateralResult:
    eligible_collateral_inr: Decimal
    exposure_at_default_inr: Decimal
    floored_at_zero: bool
    source_doc_id: str


def exposure_at_default(stress_exposure_inr: Decimal, unsettled_margin_inr: Decimal,
                        collateral_inr: Decimal, haircut_fraction: Decimal,
                        source_doc_id: str) -> CollateralResult:
    """Stress exposure plus unsettled margin, less collateral after the haircut, floor zero."""
    for name, value in (("stress exposure", stress_exposure_inr),
                        ("unsettled margin", unsettled_margin_inr),
                        ("collateral", collateral_inr), ("haircut", haircut_fraction)):
        _require_decimal(name, value)
    if collateral_inr < 0 or not 0 <= haircut_fraction <= 1:
        raise DataError("collateral cannot be negative and haircut must be between 0 and 1")
    if not source_doc_id.strip():
        raise DataError("a haircut needs its source document ID")
    eligible = collateral_inr * (1 - haircut_fraction)
    raw = stress_exposure_inr + unsettled_margin_inr - eligible
    return CollateralResult(eligible, max(Decimal(0), raw), raw < 0, source_doc_id)
