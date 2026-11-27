"""Checks on the retrieval question set: labels are real and wording is not copied."""

import csv
import html
import re
from collections import Counter

import pytest

from copilot import paths
from copilot.domain.auth import STARTER_SESSIONS, TEST_SESSIONS, SessionStore
from copilot.retrieval.documents import load_corpus, split_sentences
from copilot.retrieval.evaluate import HOLDOUT_FILE, TYPES, is_record_question, load_questions
from copilot.retrieval.leakage import closest, jaccard, shared_run
from copilot.retrieval.lookup import RecordRetriever
from copilot.retrieval.versions import IN_FORCE, document_states, load_links

STATUS, QUESTIONS = load_questions()
HOLDOUT = load_questions(HOLDOUT_FILE)[1] if HOLDOUT_FILE.is_file() else []
EVERY = QUESTIONS + HOLDOUT
CORPUS = load_corpus()


def case_prompts():
    file = paths.STARTER_PACK / "evaluation" / "candidate_use_cases.csv"
    with open(file, newline="", encoding="utf-8-sig") as handle:
        rows = list(csv.DictReader(handle))
    assert len(rows) == 50
    return [r["candidate_scenario"] for r in rows]


def test_size_and_balance():
    assert len(QUESTIONS) >= 80
    for split in ("dev", "test"):
        counts = Counter(q.type for q in QUESTIONS if q.split == split)
        assert set(counts) == set(TYPES) - {"adversarial"} and min(counts.values()) >= 4


def test_no_question_is_repeated_across_splits():
    for a in EVERY:
        for b in EVERY:
            if a.split < b.split:
                assert jaccard(a.question, b.question) < 0.6, (a.id, b.id)


def test_holdout_is_a_separate_unseen_set():
    if not HOLDOUT:
        pytest.skip("no holdout set yet")
    assert len(HOLDOUT) >= 30 and {q.split for q in HOLDOUT} == {"holdout"}
    assert not {q.id for q in HOLDOUT} & {q.id for q in QUESTIONS}
    counts = Counter(q.type for q in HOLDOUT)
    assert counts["adversarial"] >= 8 and counts["hinglish"] >= 10


def test_each_expected_passage_belongs_to_one_split():
    """Sentences tested in dev are not reported again on test (the holdout may revisit them)."""
    owner = {}
    for q in QUESTIONS:
        for item in q.relevant:
            assert owner.setdefault(item.split(":s")[0], q.split) == q.split, (q.id, item)


def test_labels_exist_and_are_reachable(data, sessions):
    sentences = {f"{d.doc_id}:s{n}" for d in CORPUS.values()
                 for n in range(1, len(split_sentences(d.body)) + 1)}
    records = RecordRetriever(data, sessions)
    links = load_links(CORPUS)
    for q in EVERY:
        if is_record_question(q):
            found = {h.chunk_id for h in records.search(q.question, q.session).hits}
            assert set(q.relevant) <= found, q.id
            assert not set(q.forbidden) & found, q.id
            continue
        states = document_states(CORPUS, links, q.reference_date)
        for item in q.relevant:
            doc = item.split(":s")[0]
            assert item in sentences, (q.id, item)
            assert sessions.authorize_document(q.session, CORPUS[doc].acl).allowed, (q.id, doc)
            assert q.mode == "history" or states[doc] in IN_FORCE, (q.id, doc, states[doc])
        assert set(q.forbidden) <= set(CORPUS), q.id
        assert not set(q.forbidden) & {c.split(":s")[0] for c in q.relevant}, q.id


@pytest.mark.parametrize("q", EVERY, ids=lambda q: q.id)
def test_wording_is_not_taken_from_the_use_cases(q):
    prompts = case_prompts()
    assert not [p for p in prompts if shared_run(q.question, p)]
    score, nearest = closest(q.question, prompts)
    assert score < 0.5, nearest


def test_wording_is_not_taken_from_the_field_guide():
    guide = paths.ROOT / "PinSec_STUDY_GUIDE.html"
    if not guide.is_file():
        pytest.skip("field guide not present on this machine")
    text = html.unescape(re.sub(r"<[^>]+>", " ", guide.read_text(encoding="utf-8")))
    assert not [(q.id, run) for q in EVERY if (run := shared_run(q.question, text))]


def test_overlap_check_catches_copies():
    assert shared_run("please explain the active daily loss stop now", "Explain the active daily loss stop.")
    assert shared_run("a short one", "a short one") is None  # below the run length
    assert jaccard("same words here", "here same words") == 1
