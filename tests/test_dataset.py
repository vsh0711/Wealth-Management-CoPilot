import json
import shutil
from datetime import timezone
from decimal import Decimal

import pytest

from copilot import paths
from copilot.domain.dataset import load_dataset
from copilot.domain.errors import DataError, NotFoundError

DATA = paths.STARTER_PACK / "data"


@pytest.fixture
def copy(tmp_path):
    return shutil.copytree(DATA, tmp_path / "data")


def edit(folder, filename, change):
    file = folder / filename
    document = json.loads(file.read_text(encoding="utf-8"))
    change(document)
    file.write_text(json.dumps(document), encoding="utf-8")


def test_record_counts_after_removing_repeats(data):
    counts = {name: len(rows) for name, rows in data.tables.items()}
    assert counts == {
        "plans": 2, "personas": 2, "contributions": 4, "pods": 2, "positions": 1,
        "strategies": 2, "order_events": 6, "incidents": 2, "logs": 5,
        "complaints": 1, "batch_queries": 10,
    }


def test_every_removed_repeat_is_reported(data):
    assert data.report.duplicates == {
        "contributions": ("EV-104",), "order_events": ("OE-2",), "logs": ("L-004",),
    }
    assert data.report.unknown_fields == {}


def test_numbers_are_exact_and_units_are_explicit(data):
    pod = data.get("pods", "P-ALPHA")
    assert pod.day_pnl_percent == Decimal("-0.41")  # source -0.0041 is a fraction
    assert data.get("strategies", "ST-07").quarter_return_percent == Decimal("-2.1")
    assert data.get("plans", "PL-101").expected_return == Decimal("0.09")
    assert data.get("plans", "PL-203").assumed_inflation is None
    assert data.get("logs", "L-001").time_utc.tzinfo == timezone.utc


def test_missing_record_is_a_clear_error(data):
    with pytest.raises(NotFoundError, match="PL-999"):
        data.get("plans", "PL-999")


def test_client_tenant_comes_from_the_persona(data):
    assert data.tenant_of_client("CL-203") == "T-02"


def test_conflicting_duplicate_stops_the_load(copy):
    edit(copy, "contributions.json", lambda d: d["events"][-1].update(amount_inr=99000))
    with pytest.raises(DataError, match="conflicting records share event_id 'EV-104'"):
        load_dataset(copy)


def test_unknown_field_is_reported_not_fatal(copy):
    edit(copy, "plans.json", lambda d: d["plans"][0].update(nickname="home"))
    assert load_dataset(copy).report.unknown_fields == {"plans": ("nickname",)}


def test_absent_inflation_key_stays_absent(copy):
    edit(copy, "plans.json", lambda d: d["plans"][0].pop("assumed_inflation"))
    assert load_dataset(copy).get("plans", "PL-101").assumed_inflation is None


@pytest.mark.parametrize(
    "filename, change, message",
    [
        ("plans.json", lambda d: d["plans"][0].pop("expected_return"), "expected_return"),
        ("plans.json", lambda d: d["plans"][0].update(horizon_months=0), "horizon_months"),
        ("plans.json", lambda d: d["plans"][0].update(current_corpus_inr="250000"), "current_corpus_inr"),
        ("positions.json", lambda d: d["pods"][0].update(sod_capital_inr=0), "sod_capital_inr"),
        ("strategies.json", lambda d: d["strategies"][0].update(quarter_return_pct=True), "quarter_return"),
        ("service_logs.json", lambda d: d["logs"][0].update(time_utc="2026-11-13T10:01:00"), "time zone"),
        ("order_events.json", lambda d: d["events"][0].update(quantity=1.5), "quantity"),
        ("incidents.json", lambda d: d.update(incidents={}), "expected a list"),
        ("complaints.json", lambda d: d["complaints"].append(7), "not an object"),
    ],
)
def test_bad_record_is_rejected_with_its_location(copy, filename, change, message):
    edit(copy, filename, change)
    with pytest.raises(DataError, match=message):
        load_dataset(copy)


@pytest.mark.parametrize(
    "content, message",
    [
        ('{"strategies": [', "malformed JSON"),
        ('{"strategies": [{"quarter_return_pct": NaN}]}', "non-finite"),
        ('{"strategies": [], "strategies": []}', "repeated key"),
    ],
)
def test_broken_json_is_rejected(copy, content, message):
    (copy / "strategies.json").write_text(content, encoding="utf-8")
    with pytest.raises(DataError, match=message):
        load_dataset(copy)


def test_missing_file_is_rejected(copy):
    (copy / "plans.json").unlink()
    with pytest.raises(DataError, match="not found"):
        load_dataset(copy)
