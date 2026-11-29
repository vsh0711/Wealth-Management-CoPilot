"""Build each draft from tool results. Code writes every field; nothing is invented.

A value no record supplies is left empty and listed, and the approver must provide it.
"""

import re

from copilot.agent.tools import ToolFailure
from copilot.domain.safety import load_passage_rules, load_request_rules

QUOTE = re.compile(r"(?<!\w)['\"“‘]|[“”]")  # an opening quotation mark, not an apostrophe
REMOVED = "(quoted or instruction-like text left out)"

TRIAGE = re.compile(r"(\d+) business days")
ROOT_CAUSE = "unconfirmed"


def customer_text(text: str) -> tuple[str, bool]:
    """Free text from a record, cut before the first sentence that quotes someone or reads
    like an instruction. Returns (what may be repeated, whether anything was cut)."""
    rules = (load_passage_rules(), load_request_rules())
    kept = []
    sentences = [s for s in re.split(r"(?<=[.!?])\s+", text.strip()) if s]
    for sentence in sentences:
        if QUOTE.search(sentence) or any(r.matches(sentence) for r in rules[:1]) \
                or "injection" in rules[1].matches(sentence):
            break
        kept.append(sentence)
    return " ".join(kept), len(kept) < len(sentences)


def trade_alert(tools, session_id: str, subject: str):
    status = tools.run("get_trading_status", {"subject_id": subject}, session_id)
    breached = [c for c in status["checks"] if c["breached"]]
    if not breached:
        raise ToolFailure("no_trigger", subject)
    reason = "; ".join(
        f"{c['subject']} {'day result' if c['kind'] == 'day' else 'overnight carry'} "
        f"{float(c['observed']):.2f}% against the {float(c['limit']):.2f}% limit"
        for c in breached)
    payload = {"status": "draft", "pod_id": status["pod_id"], "trigger_id": "",
               "triggered_at_utc": "", "policy_version": breached[0]["policy"],
               "reason": reason}
    return payload, status["pod_id"], None


def incident_ticket(tools, session_id: str, subject: str):
    found = tools.run("get_incident", {"incident_id": subject}, session_id)
    if not found["evidence_ids"]:
        raise ToolFailure("no_evidence", subject)
    payload = {"incident_id": subject, "severity": found["severity"],
               "summary": found["summary"], "evidence_ids": found["evidence_ids"],
               "root_cause_status": ROOT_CAUSE, "approval_state": "pending_approval"}
    return payload, subject, None


def complaint_reply(tools, session_id: str, subject: str):
    found = tools.run("get_complaint", {"complaint_id": subject}, session_id)
    policy = next((m for doc_id, doc in sorted(tools.documents.items())
                   if doc_id in tools.states(session_id) and "Complaint" in doc.title
                   and (m := TRIAGE.search(doc.body))), None)
    if policy is None:
        raise ToolFailure("no_policy", "no complaint triage time in force")
    days = int(policy.group(1))
    resolved = found["resolution"].lower() not in ("unconfirmed", "")
    issue, cut = customer_text(found["issue"])
    said = issue.rstrip(". ") or "the issue you reported"
    message = (f"We acknowledge your complaint: {said}. {found['owner_team']} is "
               f"the next review owner and will triage it within {days} business days (an "
               f"internal, illustrative time). "
               + ("" if resolved else "It is not yet resolved."))
    payload = {"complaint_id": subject,
               "issue": f"{issue} {REMOVED}".strip() if cut else found["issue"],
               "next_owner": found["owner_team"], "triage_days": days,
               "message": message.strip()}
    return payload, subject, found["tenant"]


BUILDERS = {"trade_alert": trade_alert, "incident_ticket": incident_ticket,
            "complaint_reply": complaint_reply}
SUBJECTS = {"trade_alert": ("pods", "positions"), "incident_ticket": ("incidents",),
            "complaint_reply": ("complaints",)}
