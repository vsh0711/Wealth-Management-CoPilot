"""Expected values were worked outside this code (field guide and a separate script)."""

from dataclasses import replace
from decimal import Decimal as D

import pytest

from copilot.domain.errors import DataError, MissingInputError
from copilot.domain.goals import annuity_factor, project_goal, round_rupees


@pytest.mark.parametrize(
    "convention, projected, gap, contribution",
    [("monthly", 391420, 1140118, 15116), ("annual", 384656, 1146882, 15346)],
)
def test_worked_goal_numbers(data, convention, projected, gap, contribution):
    result = project_goal(data.get("plans", "PL-101"), convention)
    assert round_rupees(result.target_inr) == 1531538
    assert round_rupees(result.projected_corpus_inr) == projected
    assert round_rupees(result.gap_inr) == gap
    assert round_rupees(result.monthly_contribution_inr) == contribution
    assert not result.inflation_assumed


def test_default_convention_is_monthly(data):
    result = project_goal(data.get("plans", "PL-101"))
    assert result.convention == "monthly"
    assert result.monthly_rate == D("0.0075")
    assert result.annuity_factor.quantize(D("0.001")) == D("75.424")


def test_missing_inflation_is_never_inferred(data):
    with pytest.raises(MissingInputError) as error:
        project_goal(data.get("plans", "PL-203"))
    assert error.value.field == "assumed_inflation"


def test_stated_assumption_is_marked(data):
    result = project_goal(data.get("plans", "PL-203"), assumed_inflation=D("0.05"))
    assert result.inflation_assumed and result.inflation == D("0.05")
    # 450000 x exp(10/12 x ln 1.05) = 468673.35, computed separately with math.exp
    assert round_rupees(result.target_inr) == 468673


def test_recorded_inflation_cannot_be_replaced(data):
    with pytest.raises(DataError, match="cannot be replaced"):
        project_goal(data.get("plans", "PL-101"), assumed_inflation=D("0.01"))


def test_gap_is_never_negative(data):
    rich = replace(data.get("plans", "PL-101"), current_corpus_inr=D(10_000_000))
    result = project_goal(rich)
    assert result.gap_inr == 0 and result.monthly_contribution_inr == 0


@pytest.mark.parametrize("convention", ["monthly", "annual"])
def test_zero_return_divides_the_gap_by_months(data, convention):
    flat = replace(data.get("plans", "PL-101"), expected_return=D(0), assumed_inflation=D(0))
    result = project_goal(flat, convention)
    assert result.annuity_factor == 60
    assert result.monthly_contribution_inr == D(950_000) / 60


def test_contributions_actually_close_the_gap(data):
    """Independent check: pay the SIP month by month and reach the target."""
    result = project_goal(data.get("plans", "PL-101"))
    balance = result.current_corpus_inr
    for _ in range(result.horizon_months):
        balance = balance * (1 + result.monthly_rate) + result.monthly_contribution_inr
    assert abs(balance - result.target_inr) < D("0.000001")


@pytest.mark.parametrize("call", [
    lambda: annuity_factor(D("0.01"), 0),
    lambda: annuity_factor(D("-1"), 5),
])
def test_impossible_inputs_are_rejected(call):
    with pytest.raises(DataError):
        call()


def test_unknown_convention_is_rejected(data):
    with pytest.raises(DataError, match="convention"):
        project_goal(data.get("plans", "PL-101"), "weekly")


def test_rounding_is_half_up():
    assert (round_rupees(D("2.5")), round_rupees(D("2.4999"))) == (3, 2)
