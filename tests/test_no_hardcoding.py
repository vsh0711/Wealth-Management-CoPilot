"""The runtime must work from data, never from case or record IDs (a hard fail otherwise)."""

import re

from copilot import paths

CASE_ID = re.compile(r"\b(C(0[1-9]|[12]\d|3[0-5])|H(3[6-9]|4\d|50))\b")
RECORD_ID = re.compile(r"\b(PL|GL|CL|EV|ORD|OE|CR|ST|POS|INC|CMP|FND|MP|S)-[A-Z]?\d+\b|\bP-(ALPHA|BETA)\b")


def sources():
    files = sorted((paths.ROOT / "src").rglob("*.py"))
    assert files
    return [(f, f.read_text(encoding="utf-8")) for f in files]


def test_no_case_ids_in_source():
    assert not [(f.name, m.group()) for f, t in sources() for m in CASE_ID.finditer(t)]


def test_no_fixture_record_ids_in_source():
    assert not [(f.name, m.group()) for f, t in sources() for m in RECORD_ID.finditer(t)]
