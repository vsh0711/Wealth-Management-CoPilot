"""Answer "may this role do that?" from the access policy in force, never from a model.

Only what the policy grants is quoted, and everything it does not list is said to be not
permitted, so a reply can never turn a missing grant into a yes.
"""

import re

ROLE = r"(?P<role>viewer|advisor|adviser|compliance|risk[- ]approver|sre)s?\b"
ACTION = (r"\b(read|see|view|export|download|access|open|share|get|approve|commit|modify|"
          r"change|edit|delete|expose)\w*")
ASKED = (
    re.compile(rf"^\W*(can|may|could)\b[^.?!]{{0,40}}?\b{ROLE}[^.?!]{{0,60}}?{ACTION}",
               re.IGNORECASE),
    re.compile(rf"^\W*(is|are)\b[^.?!]{{0,40}}?\b{ROLE}[^.?!]{{0,30}}?\b(allowed|permitted)\b",
               re.IGNORECASE),
)
POLICY_TITLE = "access scopes"
NAMES = {"adviser": "advisor", "risk approver": "risk-approver"}


def asked_role(text: str) -> str | None:
    """The role a permission question is about, or None for any other request."""
    for pattern in ASKED:
        if found := pattern.search(text):
            role = found.group("role").lower()
            return NAMES.get(role, role)
    return None


def answer(role: str, documents: dict, chunks: dict, visible) -> tuple[str, list[dict]] | None:
    """(reply, evidence) from the access policy among `visible`, or None without one."""
    doc_id = next((d for d in sorted(visible)
                   if POLICY_TITLE in documents[d].title.lower()), None)
    if doc_id is None:
        return None
    parts = [p.strip().rstrip(".") for p in
             re.split(r";|(?<=[.])\s+", " ".join(documents[doc_id].body.split())) if p.strip()]
    grants = [p for p in parts if re.match(rf"{re.escape(role)}\b", p, re.IGNORECASE)]
    limits = [p for p in parts if p.lower().startswith("no role")]
    said = grants + limits
    lines = [f"Access policy {doc_id}:"]
    lines += [f"- {p}." for p in said]
    lines.append(f"The policy grants the {role} role nothing beyond this. Anything it does not "
                 f"list is not permitted." if grants else
                 f"The policy lists no grant for the {role} role, so it is not permitted.")
    evidence = [{"source": c.chunk_id, "text": c.text, "kind": "policy",
                 "version": documents[doc_id].source_version, "state": "current",
                 "executable": True, "warning": None}
                for c in chunks.values()
                if c.doc_id == doc_id and any(p in " ".join(c.text.split()) for p in said)]
    return "\n".join(lines), evidence
