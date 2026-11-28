import json
from datetime import date

import pytest

from copilot.domain.errors import DataError
from copilot.retrieval import evaluate, tune
from copilot.retrieval.evaluate import Outcome, Question, percentile, score
from copilot.retrieval.settings import load_retrieval_settings


def question(qid="q", relevant=("KN-001#1",), forbidden=(), mode="in_force", kind="paraphrase"):
    return Question(qid, "dev", kind, "text", "S-ADV", date(2026, 11, 27), mode,
                    tuple(relevant), tuple(forbidden))


def outcome(q, returned, states=None, latency=1.0):
    return Outcome(q, tuple(returned), tuple(states or ["current"] * len(returned)), latency)


def test_metrics_worked_by_hand():
    first = outcome(question("a"), ["KN-001#1", "KN-002#1"], latency=10)
    fourth = outcome(question("b", ["KN-003#1", "KN-003#2"]),
                     ["KN-009#1", "KN-009#2", "KN-004#1", "KN-003#1"], latency=30)
    result = score([first, fourth])
    assert result["recall_at_5"] == 0.75          # (1 + 1/2) / 2
    assert result["mrr_at_10"] == 0.625           # (1 + 1/4) / 2
    assert result["citation_precision"] == 0.375  # (1/2 + 1/4) / 2
    assert (result["p50_latency_ms"], result["p95_latency_ms"]) == (10, 30)


def test_rank_below_five_counts_for_mrr_not_recall():
    returned = [f"KN-002#{i}" for i in range(1, 6)] + ["KN-001#1"]
    result = score([outcome(question(), returned)])
    assert result["recall_at_5"] == 0 and result["mrr_at_10"] == round(1 / 6, 4)


def test_unanswerable_questions_do_not_affect_recall():
    result = score([outcome(question(relevant=(), kind="unanswerable"), ["KN-002#1"])])
    assert (result["num_answerable"], result["recall_at_5"]) == (0, None)


def test_forbidden_and_stale_results_are_counted():
    bad = outcome(question(forbidden=["KN-005"]), ["KN-005#1"], ["superseded"])
    history = outcome(question("h", mode="history"), ["KN-005#1"], ["superseded"])
    result = score([bad, history])
    assert (result["forbidden_cases"], result["stale_version_cases"]) == (1, 1)


def test_nothing_to_score_is_an_error():
    with pytest.raises(DataError):
        score([])


def test_percentile_is_nearest_rank():
    values = list(range(1, 21))
    assert (percentile(values, 0.5), percentile(values, 0.95), percentile([7], 0.95)) == (10, 19, 7)


def test_evaluation_refuses_an_unapproved_set(monkeypatch, capsys):
    monkeypatch.setattr(evaluate, "load_questions", lambda *_: ("draft", []))
    assert evaluate.main(["--split", "dev"]) == 2
    assert "not approved" in capsys.readouterr().out


@pytest.mark.parametrize("change", [
    {"split": "train"}, {"type": "other"}, {"question": " "}, {"reference_date": "today"}])
def test_bad_question_is_rejected(tmp_path, change):
    row = {"id": "q1", "split": "dev", "type": "paraphrase", "question": "x", "session": "S-ADV",
           "reference_date": "2026-11-27", "mode": "in_force", "relevant": [], "forbidden": [], **change}
    file = tmp_path / "q.json"
    file.write_text(json.dumps({"status": "draft", "questions": [row]}), encoding="utf-8")
    with pytest.raises(DataError):
        evaluate.load_questions(file)


def test_record_questions_include_those_that_must_stay_hidden():
    hidden = question(relevant=(), forbidden=("record:plans/X",))
    documents = question(relevant=(), forbidden=("KN-029",))
    assert evaluate.is_record_question(hidden) and not evaluate.is_record_question(documents)


def test_a_chunk_satisfies_every_sentence_it_holds():
    q = question(relevant=("KN-001:s3", "KN-001:s4"))
    o = Outcome(q, ("KN-001#2",), ("current",), 1.0, (("KN-001:s3", "KN-001:s4"),))
    result = score([o])
    assert (result["recall_at_1"], result["precision_at_1"], result["mrr_at_10"]) == (1, 1, 1)


def test_sentence_budget_is_fair_across_chunk_sizes():
    def chunk(doc, first, size):
        return tuple(f"{doc}:s{n}" for n in range(first, first + size))

    q = question(relevant=("KN-009:s1",))
    # The expected sentence is the 4th chunk: sentence 4 of size-1 chunks, sentences 10-12 of size 3.
    small = Outcome(q, ("a", "b", "c", "d"), ("current",) * 4, 1.0,
                    tuple(chunk(d, 1, 1) for d in ("KN-001", "KN-002", "KN-003", "KN-009")))
    large = Outcome(q, ("a", "b", "c", "d"), ("current",) * 4, 1.0,
                    tuple(chunk(d, 1, 3) for d in ("KN-001", "KN-002", "KN-003", "KN-009")))
    assert score([small])["recall_in_10_sentences"] == 1
    assert score([large])["recall_in_10_sentences"] == 0
    assert score([large])["recall_at_5"] == 1


def setting(size=2, k=60, words=2, recall=0.8, mrr=0.7, forbidden=0, stale=0):
    return {"sentences_per_chunk": size, "rrf_k": k, "hinglish_min_words": words,
            "recall_in_10_sentences": recall, "mrr_at_10": mrr,
            "forbidden_cases": forbidden, "stale_version_cases": stale}


@pytest.mark.parametrize("better, worse", [
    (setting(k=1, recall=0.9), setting(mrr=0.99)),               # recall first
    (setting(k=1, mrr=0.8), setting()),                          # then MRR
    (setting(), setting(k=30)),                                  # then keep the start settings
    (setting(k=1), setting(k=1, words=3)),                       # then fewer changes
    (setting(k=30), setting(k=1)),                               # then the smaller change
])
def test_selection_rule(better, worse):
    assert tune.select([worse, better]) == better


@pytest.mark.parametrize("unsafe", [{"forbidden": 1}, {"stale": 1}])
def test_unsafe_settings_are_never_chosen(unsafe):
    safe = setting(recall=0.1)
    assert tune.select([setting(recall=1.0, **unsafe), safe]) == safe
    with pytest.raises(DataError):
        tune.select([setting(**unsafe)])


def test_tuning_grid_contains_the_start_settings():
    assert all(value in tune.GRID[name] for name, value in tune.START.items())


def test_tuning_never_changes_the_language_routing_design():
    assert tune.GRID["hinglish_min_words"] == (load_retrieval_settings().hinglish_min_words,)
