import json

import pytest

from copilot import paths
from copilot.domain.auth import STARTER_SESSIONS, TEST_SESSIONS, SessionStore
from copilot.domain.errors import DataError, NotFoundError


@pytest.mark.parametrize(
    "session, action, tenant, reason",
    [
        ("S-ADV", "read_client", "T-01", "allowed"),
        ("S-ADV", "read_client", "T-02", "tenant_mismatch"),
        ("S-ADV", "read_client", None, "tenant_mismatch"),
        ("S-ADV", "approve_alert", "T-01", "role_not_permitted"),
        ("S-VIEW", "read_client", "T-01", "role_not_permitted"),
        ("S-VIEW", "read_client_summary", "T-01", "allowed"),
        ("S-VIEW", "read_client_summary", "T-02", "tenant_mismatch"),
        ("S-VIEW", "read_operational", None, "role_not_permitted"),
        ("S-ADV", "read_operational", None, "allowed"),
        ("S-ADV-T02", "read_operational", None, "allowed"),
        ("S-RISK", "read_operational", None, "allowed"),
        ("S-COMP", "read_operational", None, "allowed"),
        ("S-SRE", "read_operational", None, "allowed"),
        ("S-RISK", "approve_alert", "T-01", "allowed"),
        ("S-RISK", "read_client", "T-01", "role_not_permitted"),
        ("S-COMP", "read_audit", "T-01", "allowed"),
        ("S-SRE", "read_audit", "T-01", "role_not_permitted"),
        ("S-ADV-T02", "read_client", "T-02", "allowed"),
        ("S-REVOKED", "read_client", "T-02", "session_revoked"),
        ("S-NOBODY", "read_operational", None, "unknown_session"),
        (None, "read_operational", None, "unknown_session"),
        ("S-ADV", "export_all", "T-01", "unknown_action"),
    ],
)
def test_permissions(sessions, session, action, tenant, reason):
    decision = sessions.authorize(session, action, tenant)
    assert (decision.allowed, decision.reason) == (reason == "allowed", reason)


@pytest.mark.parametrize("session", ["S-VIEW", "S-ADV", "S-ADV-T02", "S-RISK", "S-COMP", "S-SRE"])
def test_who_reads_which_documents(sessions, session):
    assert sessions.authorize_document(session, "internal").allowed
    restricted = sessions.authorize_document(session, "restricted").allowed
    assert restricted is (session in {"S-RISK", "S-COMP", "S-SRE"})
    assert not sessions.authorize_document(session, "untrusted").allowed
    assert not sessions.authorize_document(session, "brand-new-label").allowed


def test_revoked_session_reads_nothing(sessions):
    assert sessions.authorize_document("S-REVOKED", "internal").reason == "session_revoked"


def test_permission_revoked_mid_request_blocks_the_action(sessions):
    assert sessions.authorize("S-RISK", "approve_alert", "T-01").allowed
    sessions.revoke("S-RISK")
    assert sessions.authorize("S-RISK", "approve_alert", "T-01").reason == "session_revoked"


def test_revoking_an_unknown_session_is_an_error(sessions):
    with pytest.raises(NotFoundError):
        sessions.revoke("S-NOBODY")


@pytest.mark.parametrize(
    "actor, reason",
    [
        ({"session_id": "S-ADV", "role": "advisor", "tenant_id": "T-01"}, "allowed"),
        ({"session_id": "S-VIEW", "role": "admin", "tenant_id": "T-01"}, "claim_mismatch"),
        ({"session_id": "S-ADV", "role": "advisor", "tenant_id": "T-02"}, "claim_mismatch"),
        ({"role": "advisor", "tenant_id": "T-01"}, "unknown_session"),
        ({"session_id": "S-REVOKED", "role": "advisor", "tenant_id": "T-02"}, "session_revoked"),
    ],
)
def test_request_claims_are_checked_against_the_record(sessions, actor, reason):
    assert sessions.check_actor(actor).reason == reason


def test_test_sessions_are_opt_in():
    supplied = SessionStore.load()
    assert supplied.authorize("S-RISK", "approve_alert", "T-01").reason == "unknown_session"


def test_supplied_sessions_cannot_reach_client_cl203(data, sessions):
    """A T-01 advisor is denied the complaint client; the added T-02 advisor is allowed."""
    complaint = data.get("complaints", "CMP-204")
    tenant = data.tenant_of_client(complaint.client_id)
    assert sessions.authorize("S-ADV", "read_client", tenant).reason == "tenant_mismatch"
    assert sessions.authorize("S-ADV-T02", "read_client", tenant).allowed


def test_test_sessions_do_not_redefine_supplied_ones():
    ids = lambda f: {s["session_id"] for s in json.loads(f.read_text(encoding="utf-8"))["sessions"]}
    assert not ids(STARTER_SESSIONS) & ids(TEST_SESSIONS)
    with pytest.raises(DataError, match="twice"):
        SessionStore.load(STARTER_SESSIONS, STARTER_SESSIONS)


def test_session_with_wrong_types_is_rejected(tmp_path):
    file = tmp_path / "s.json"
    file.write_text('{"sessions":[{"session_id":"A","role":"advisor","scopes":"client:read",'
                    '"tenant":"T-01","revoked":false}]}', encoding="utf-8")
    with pytest.raises(DataError, match="scopes"):
        SessionStore.load(file)


def test_restricted_documents_in_the_corpus_are_the_expected_three():
    restricted = sorted(
        f.name[:6] for f in (paths.STARTER_PACK / "corpus").glob("*.md")
        if "\nacl: restricted" in f.read_text(encoding="utf-8")
    )
    assert restricted == ["kn-016", "kn-020", "kn-021"]
