import hashlib
import json
import threading
from http.client import HTTPConnection

import pytest

from copilot import paths
from copilot.agent.build import build_agent
from copilot.agent.store import Store
from copilot.console import app, server
from test_engine import CUTOFF, index, make  # noqa: F401

SETTINGS = app.load_console_settings()
TICKET = "Create a ticket for INC-P09"
TRIGGER = {"trigger_id": "TRG-1", "triggered_at_utc": "2026-11-27T09:30:00Z"}


@pytest.fixture
def console(make, tmp_path):
    engine = make()
    engine.agent = build_agent(Store(), engine.sessions, engine.data)
    return app.Console(engine, SETTINGS, tmp_path / "feedback.jsonl")


def ask(console, prompt=CUTOFF, session="S-ADV", **extra):
    return console.ask({"session_id": session, "prompt": prompt, **extra})


def refused(call):
    with pytest.raises(app.ApiError) as found:
        call()
    return found.value


def state(response):
    return response["decision"]["state"]


def test_an_answer_carries_everything_the_page_shows(console):
    found = ask(console)
    assert state(found) == "answered" and found["evidence"] and "simulated" not in found
    assert found["metrics"]["token_source"] == "actual"
    assert {"models", "retrieval", "rationale", "fallback"} <= found["decision"].keys()


def test_the_server_decides_who_is_asking(console):
    found = ask(console, "Show plan PL-101", "S-VIEW", role="advisor", tenant_id="T-01")
    assert state(found) == "permission_denied"
    assert state(ask(console, session="S-REVOKED")) == "permission_denied"
    assert refused(lambda: ask(console, session="nobody")).code == "unknown_session"


@pytest.mark.parametrize("change", [
    {"prompt": ""}, {"prompt": "x" * 5000}, {"prompt": 3}, {"dry_run": "no"},
    {"simulate": "everything"}, {"max_total_tokens": 5}, {"max_total_tokens": True}])
def test_bad_requests_are_refused(console, change):
    body = {"session_id": "S-ADV", "prompt": CUTOFF, **change}
    assert refused(lambda: console.ask(body)).status == 400


def test_dry_run_is_the_default_and_saves_nothing(console):
    assert "Nothing was saved" in ask(console, TICKET)["answer"]
    assert console.actions("S-SRE") == {"actions": []}
    ask(console, TICKET, dry_run=False)
    assert [a["state"] for a in console.actions("S-SRE")["actions"]] == ["pending_approval"]


@pytest.mark.parametrize("failure,prompt,expected", [
    ("provider", CUTOFF, "provider_failure"), ("tool", TICKET, "invalid_tool_output")])
def test_a_simulated_failure_is_shown_labelled_and_then_gone(console, failure, prompt,
                                                             expected):
    console.engine.sleep = lambda seconds: None
    normal = ask(console, prompt)
    broken = ask(console, prompt, simulate=failure)
    assert state(broken) == expected
    assert broken["simulated"] == {"failure": failure, "applied": True}
    assert {"tool": "simulation", "failure": failure} in broken["decision"]["tools"]
    assert state(ask(console, prompt, retry=True)) == state(normal)


def test_a_failure_that_the_request_never_reaches_says_so(console):
    found = ask(console, CUTOFF, simulate="tool")
    assert found["simulated"]["applied"] is False and state(found) == "answered"


def test_retry_skips_the_stored_reply(console):
    ask(console)
    assert ask(console)["decision"]["cache_hit"]
    assert not ask(console, retry=True)["decision"]["cache_hit"]


def test_feedback_is_kept_only_for_a_reply_given_to_that_session(console):
    found = ask(console)
    body = {"request_id": found["request_id"], "session_id": "S-ADV", "rating": "down",
            "note": "missing the time"}
    assert console.feedback(body) == {"saved": True}
    saved = json.loads(console.feedback_file.read_text(encoding="utf-8"))
    assert saved["rating"] == "down" and saved["note"] == "missing the time"
    for change in ({"session_id": "S-SRE"}, {"request_id": "absent"}):
        assert refused(lambda: console.feedback({**body, **change})).status == 404
    for change in ({"rating": "great"}, {"note": "x" * 600}):
        assert refused(lambda: console.feedback({**body, **change})).status == 400


def test_the_approval_desk_keeps_every_permission_rule(console):
    ask(console, "Prepare a no-trade alert for pod P-ALPHA", dry_run=False)
    trace = console.actions("S-RISK")["actions"][0]["trace_id"]
    shown = console.action(trace, "S-RISK")
    assert shown["to_fill"] == ["trigger_id", "triggered_at_utc"]
    assert "idempotency_key" not in shown["action"]
    assert refused(lambda: console.action(trace, "S-VIEW")).status == 404
    own = {"session_id": "S-ADV", "fields": TRIGGER}
    assert refused(lambda: console.decide(trace, "approve", own)).status == 403
    risk = {"session_id": "S-RISK"}
    assert refused(lambda: console.decide(trace, "approve", risk)).code == "missing_fields"
    assert refused(lambda: console.decide(trace, "commit", risk)).code == "invalid_state"
    assert refused(lambda: console.decide(trace, "send", risk)).status == 404
    done = console.decide(trace, "approve", {**risk, "fields": TRIGGER})
    assert done["state"] == "approved"
    assert console.decide(trace, "commit", risk)["state"] == "committed"


# ---- the web server ---------------------------------------------------------

PAGE = {"/": (b"<html></html>", "text/html"), "/assets/a.js": (b"1", "text/javascript")}


class Echo:
    def __init__(self):
        self.thread = threading.get_ident()

    def meta(self):
        return {"same_thread": threading.get_ident() == self.thread}

    def ask(self, body):
        if body.get("boom"):
            raise RuntimeError("secret detail")
        return body

    def actions(self, session):
        return {"session": session}

    def begin(self, body):
        return ""

    def finish(self, ticket):
        pass


@pytest.fixture
def web():
    made = server.Server(Echo, 0, 200, PAGE)
    thread = threading.Thread(target=made.serve_forever, daemon=True)
    thread.start()
    yield made
    made.shutdown()
    made.server_close()


def call(web, method, path, body=None, headers=()):
    port = web.server_address[1]
    connection = HTTPConnection("127.0.0.1", port, timeout=5)
    sent = {"Host": f"127.0.0.1:{port}", **dict(headers)}
    if body is not None:
        sent.setdefault("Content-Type", "application/json")
    connection.request(method, path, body, sent)
    response = connection.getresponse()
    found = response.status, response.read(), response.headers
    connection.close()
    return found


def test_it_listens_on_this_computer_only(web):
    assert web.server_address[0] == "127.0.0.1"


def test_the_page_and_the_api_are_served_with_safe_headers(web):
    status, body, headers = call(web, "GET", "/")
    assert status == 200 and body == b"<html></html>"
    assert "default-src 'self'" in headers["Content-Security-Policy"]
    assert headers["X-Content-Type-Options"] == "nosniff"
    assert json.loads(call(web, "GET", "/api/meta")[1]) == {"same_thread": True}
    assert json.loads(call(web, "GET", "/api/actions?session_id=S-X")[1])["session"] == "S-X"
    assert call(web, "POST", "/api/ask", '{"a": 1}')[0] == 200


@pytest.mark.parametrize("path", ["/../pyproject.toml", "/assets/../../config/console.toml",
                                  "/%2e%2e/uv.lock", "/etc/passwd", "/api/none"])
def test_nothing_else_can_be_read(web, path):
    assert call(web, "GET", path)[0] == 404


@pytest.mark.parametrize("headers", [
    {"Host": "evil.example"}, {"Origin": "http://evil.example"}, {"Origin": "null"},
    {"Sec-Fetch-Site": "cross-site"}])
def test_other_web_pages_are_refused(web, headers):
    assert call(web, "POST", "/api/ask", "{}", headers)[0] == 403
    assert call(web, "GET", "/api/meta", headers=headers)[0] == 403


@pytest.mark.parametrize("body,headers,status", [
    ("{}", {"Content-Type": "text/plain"}, 415), ("x" * 300, {}, 413), ("not json", {}, 400),
    ("[1]", {}, 400)])
def test_bad_bodies_are_refused(web, body, headers, status):
    assert call(web, "POST", "/api/ask", body, headers)[0] == status


def test_a_crash_shows_no_detail(web, capsys):
    status, body, _ = call(web, "POST", "/api/ask", '{"boom": true}')
    assert status == 500 and b"secret detail" not in body


# ---- the built page ---------------------------------------------------------

def test_the_built_page_is_complete_and_loads_nothing_from_elsewhere():
    files = server.static_files()
    assert {"/", "/assets/app.js", "/assets/app.css"} <= files.keys()
    page = files["/"][0].decode()
    assert 'src="/assets/app.js"' in page and "http://" not in page and "https://" not in page
    assert "@import" not in files["/assets/app.css"][0].decode()


def test_the_built_page_was_made_from_these_sources():
    """After changing console-ui/, run `npm run build` there."""
    source = paths.ROOT / "console-ui"
    stamp = json.loads((server.STATIC_DIR / "build.json").read_text(encoding="utf-8"))
    present = {f"src/{f.name}" for f in (source / "src").iterdir()}
    assert present <= set(stamp["sources"])
    total = hashlib.sha256()
    for name in stamp["sources"]:
        text = (source / name).read_text(encoding="utf-8")  # reads CRLF as LF
        total.update(f"{name}\n{hashlib.sha256(text.encode()).hexdigest()}\n".encode())
    assert total.hexdigest() == stamp["sha256"]
