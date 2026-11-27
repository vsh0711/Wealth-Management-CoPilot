from datetime import date

import pytest

from copilot.retrieval.evaluate import Outcome, Question
from copilot.retrieval.failures import failure_report, failures
from copilot.retrieval.index import Index, build_index


@pytest.fixture(scope="module")
def index(tmp_path_factory):
    folder = tmp_path_factory.mktemp("index")
    build_index([], 1, folder)
    built = Index(folder)
    yield built
    built.close()


def outcome(text, relevant, returned=(), covers=(), forbidden=(), qid="q1"):
    q = Question(qid, "dev", "paraphrase", text, "S-ADV", date(2026, 11, 27), "in_force",
                 tuple(relevant), tuple(forbidden))
    return Outcome(q, tuple(returned), ("current",) * len(returned), 1.0, tuple(covers))


def test_success_produces_no_failure(index):
    o = outcome("cutoff", ["KN-004:s1"], ["KN-004#1"], [("KN-004:s1",)])
    assert failures(index, o) == []


def test_low_rank_is_explained(index):
    returned = [f"KN-001#{i}" for i in range(1, 6)] + ["KN-004#1"]
    covers = [(f"KN-001:s{i}",) for i in range(1, 6)] + [("KN-004:s1",)]
    problem = failures(index, outcome("cutoff", ["KN-004:s1"], returned, covers))[0]
    assert "position 6" in problem["why"] and "15:00" in problem["expected"]


@pytest.mark.parametrize("text, cause", [
    ("zzzz qqqq", "No words in common"), ("गलत फ़ाइल", "Hindi script"),
    ("the redemption thing", "shared words: redemption")])
def test_miss_causes(index, text, cause):
    assert cause in failures(index, outcome(text, ["KN-004:s1"]))[0]["why"]


def test_hidden_result_is_reported_by_title(index):
    o = outcome("old cutoff", [], ["KN-005#1"], [("KN-005:s1",)], ["KN-005"])
    problem = failures(index, o)[0]
    assert problem["kind"] == "shown" and "KN-005 Redemption policy v1 archived" in problem["why"]


def test_report_summarises_and_details_the_main_setup(index):
    miss = outcome("zzzz", ["KN-004:s1"])
    leak = outcome("old", [], ["KN-005#1"], [("KN-005:s1",)], ["KN-005"], qid="q2")
    report = failure_report("dev", {"R1": [miss, leak], "R2-routed": [miss]}, index)
    assert "| R1 | 2 of 2 | 1 |" in report and "| R2-routed | 1 of 1 | 0 |" in report
    assert "## Our setup (R2-routed): 1 failed" in report and "15:00" in report
    assert "| q2: old | x |  |" in report


def test_report_without_failures(index):
    good = outcome("cutoff", ["KN-004:s1"], ["KN-004#1"], [("KN-004:s1",)])
    report = failure_report("test", {"R2-routed": [good]}, index)
    assert "Nothing failed." in report and "Every failed question" not in report
