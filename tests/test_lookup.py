from datetime import date

import pytest

from copilot.retrieval.lookup import RecordRetriever


@pytest.fixture
def records(data, sessions):
    return RecordRetriever(data, sessions)


def ids(result):
    return {h.chunk_id for h in result.hits}


def test_order_lookup_returns_its_events_once(records):
    result = records.search("Why does ord-008 differ?", "S-ADV")
    assert ids(result) == {f"record:order_events/OE-{i}" for i in range(1, 5)}
    assert all(h.access == "operational" and len(h.source_version) == 64 for h in result.hits)


def test_plan_lookup_includes_contributions(records):
    result = records.search("Plan PL-101 summary", "S-ADV")
    assert ids(result) == {"record:plans/PL-101", *(f"record:contributions/EV-10{i}" for i in range(1, 5))}


def test_incident_lookup_includes_logs(records):
    assert len(records.search("Timeline for INC-P09", "S-SRE").hits) == 6


@pytest.mark.parametrize("text, chunk", [
    ("goal GL-101", "record:plans/PL-101"), ("position POS-104", "record:positions/POS-104"),
    ("pod P-ALPHA", "record:pods/P-ALPHA"), ("strategy ST-07", "record:strategies/ST-07")])
def test_other_identifier_shapes(records, text, chunk):
    assert chunk in ids(records.search(text, "S-ADV"))


@pytest.mark.parametrize("text, session, reason", [
    ("Draft a reply for CMP-204", "S-ADV", "tenant_mismatch"),
    ("Show client CL-203", "S-ADV", "tenant_mismatch"),
    ("Show plan PL-101", "S-ADV-T02", "tenant_mismatch"),
    ("Show plan PL-101", "S-VIEW", "role_not_permitted"),
    ("Show order ORD-008", "S-VIEW", "role_not_permitted"),
    ("Show order ORD-008", "S-REVOKED", "session_revoked")])
def test_denied_lookups_reveal_no_record(records, text, session, reason):
    result = records.search(text, session)
    assert result.hits == () and [r for _, r in result.denied] == [reason]


def test_permitted_tenant_reads_its_client(records):
    assert "record:complaints/CMP-204" in ids(records.search("CMP-204", "S-ADV-T02"))


def test_unknown_identifier_is_reported(records):
    result = records.search("NAV of FND-99 and plan PL-999", "S-ADV")
    assert result.hits == () and result.not_found == ("FND-99", "PL-999")


@pytest.mark.parametrize("text", ["explain gross exposure", "same-day risk-profile", ""])
def test_ordinary_words_are_not_identifiers(records, text):
    assert records.search(text, "S-ADV").identifiers == ()


@pytest.mark.parametrize("text, chunk, status, day", [
    ("order ORD-009", "record:order_events/OE-5", None, date(2026, 11, 12)),
    ("strategy ST-07", "record:strategies/ST-07", "active", date(2026, 11, 11)),
    ("pod P-BETA", "record:pods/P-BETA", "live", None)])
def test_records_carry_provenance(records, text, chunk, status, day):
    hit = next(h for h in records.search(text, "S-ADV").hits if h.chunk_id == chunk)
    assert (hit.status, hit.effective_date, hit.acl) == (status, day, "operational")
    assert hit.doc_id.startswith("data:") and hit.source_version
