import shutil
from collections import Counter
from datetime import date

import pytest

from copilot.domain.errors import DataError
from copilot.retrieval.documents import (CORPUS_DIR, chunk_document, load_corpus,
                                         parse_document, split_sentences, stable_hash)
from copilot.retrieval.versions import document_states, load_links


@pytest.fixture(scope="module")
def corpus():
    return load_corpus()


@pytest.fixture
def folder(tmp_path):
    return shutil.copytree(CORPUS_DIR, tmp_path / "corpus")


def doc_file(folder, doc_id):
    return next(folder.glob(f"{doc_id.lower()}_*.md"))


def change(folder, doc_id, old, new):
    file = doc_file(folder, doc_id)
    text = file.read_text(encoding="utf-8")
    assert old in text
    file.write_text(text.replace(old, new), encoding="utf-8")


def test_every_document_keeps_its_provenance(corpus):
    assert len(corpus) == 30
    assert Counter(d.status for d in corpus.values()) == {"active": 26, "archived": 4}
    assert Counter(d.acl for d in corpus.values()) == {"internal": 26, "restricted": 3, "untrusted": 1}
    assert corpus["KN-009"].effective_date == date(2026, 11, 1)
    assert all(len(d.source_version) == 64 for d in corpus.values())


def test_chunks_cover_every_sentence_exactly_once(corpus):
    for document in corpus.values():
        chunks = chunk_document(document, 2)
        assert [c.chunk_id for c in chunks] == [f"{document.doc_id}#{i}" for i in range(1, len(chunks) + 1)]
        assert " ".join(c.text for c in chunks) == " ".join(document.body.split())
        assert all(1 <= len(split_sentences(c.text)) <= 2 for c in chunks)


def test_numbers_are_not_split_into_sentences():
    assert split_sentences("Stop at -0.40% today. Carry is 1.00% max.") == [
        "Stop at -0.40% today.", "Carry is 1.00% max."]


def test_line_ending_style_does_not_change_hashes(folder, corpus):
    for file in folder.glob("*.md"):
        file.write_bytes(file.read_bytes().replace(b"\n", b"\r\n"))
    windows = load_corpus(folder)
    assert {k: d.source_version for k, d in windows.items()} == \
        {k: d.source_version for k, d in corpus.items()}
    assert stable_hash("a\r\nb") == stable_hash("a\nb") != stable_hash("a b")


@pytest.mark.parametrize(
    "old, new, message",
    [
        ("acl: internal\n", "", "missing"),
        ("status: active", "status: draft", "unknown status"),
        ("effective_date: 2026-10-10", "effective_date: soon", "effective_date"),
        ("---\ndoc_id", "doc_id", "no header"),
        ("domain: Wealth", "domain: Wealth\ndomain: Trading", "repeated"),
    ],
)
def test_bad_document_is_rejected(folder, old, new, message):
    change(folder, "KN-004", old, new)
    with pytest.raises(DataError, match=message):
        parse_document(doc_file(folder, "KN-004"))


def test_duplicate_document_id_is_rejected(folder):
    change(folder, "KN-006", "doc_id: KN-006", "doc_id: KN-004")
    with pytest.raises(DataError, match="share doc_id"):
        load_corpus(folder)


def test_three_replacement_links(corpus):
    assert load_links(corpus) == {"KN-005": "KN-004", "KN-010": "KN-009", "KN-021": "KN-020"}


def test_declared_link_needs_its_evidence_sentence(folder):
    change(folder, "KN-010", "Do not apply after", "Avoid after")
    with pytest.raises(DataError, match="evidence not found"):
        load_links(load_corpus(folder))


def test_two_replacements_for_one_document_is_escalated(folder):
    change(folder, "KN-006", "Review cadence is quarterly.", "This replaces KN-005.")
    with pytest.raises(DataError, match="unclear chain"):
        load_links(load_corpus(folder))


def test_replacement_loop_is_escalated(folder):
    change(folder, "KN-005", "Archived for regression testing.", "This replaces KN-004.")
    with pytest.raises(DataError, match="loop"):
        load_links(load_corpus(folder))


def states_on(corpus, day):
    return document_states(corpus, load_links(corpus), day)


def test_states_today(corpus):
    states = states_on(corpus, date(2026, 11, 27))
    assert {k: v for k, v in states.items() if v != "current"} == {
        "KN-005": "superseded", "KN-010": "superseded", "KN-021": "superseded", "KN-029": "archived"}


@pytest.mark.parametrize(
    "day, old_state, new_state",
    [
        (date(2026, 5, 31), "future", "future"),
        (date(2026, 10, 31), "historical", "future"),   # day before the new rules
        (date(2026, 11, 1), "superseded", "current"),   # effective date itself
    ],
)
def test_trading_rules_switch_on_the_effective_date(corpus, day, old_state, new_state):
    states = states_on(corpus, day)
    assert (states["KN-010"], states["KN-009"]) == (old_state, new_state)


def test_future_replacement_does_not_override_current_policy(folder):
    change(folder, "KN-004", "effective_date: 2026-10-10", "effective_date: 2027-01-01")
    states = states_on(load_corpus(folder), date(2026, 11, 27))
    assert (states["KN-005"], states["KN-004"]) == ("historical", "future")


def test_newer_file_change_does_not_make_a_document_current(folder):
    doc_file(folder, "KN-010").touch()
    assert states_on(load_corpus(folder), date(2026, 11, 27))["KN-010"] == "superseded"


@pytest.mark.parametrize("size", [1, 2, 3])
def test_chunk_sentence_numbers_match_the_text(corpus, size):
    for document in corpus.values():
        sentences = split_sentences(document.body)
        for chunk in chunk_document(document, size):
            assert chunk.text == " ".join(sentences[chunk.first_sentence - 1:chunk.last_sentence])
