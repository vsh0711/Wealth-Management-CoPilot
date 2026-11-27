import numpy
import pytest

from copilot.datasets import leakage
from copilot.datasets.leakage import Corpus, Text
from copilot.retrieval.leakage import words

REFERENCE = Text("case", "Explain the active daily loss stop for a trading pod.")


def rules(candidate, references=(REFERENCE,)):
    return [f.rule for f in Corpus(references).check(Text("row", candidate))]


@pytest.mark.parametrize("candidate, expected", [
    ("explain the ACTIVE daily loss stop for a trading pod", ["exact"]),
    ("Please explain the active daily loss limit.", ["word run"]),
    ("trading pod daily loss stop explain active", ["word overlap"]),
    ("How far can a desk fall before it is halted?", []),
])
def test_each_rule(candidate, expected):
    assert rules(candidate) == expected


def test_short_headings_do_not_trigger_word_overlap():
    assert rules("daily loss", [Text("guide", "Daily loss")]) == ["exact"]
    assert rules("the daily loss", [Text("guide", "Daily loss")]) == []


def test_hindi_words_stay_whole():
    assert words("पैसे निकालने की अर्ज़ी।") == ["पैसे", "निकालने", "की", "अर्ज़ी"]


def test_splits_are_compared_with_each_other_but_not_with_themselves():
    same = "please send the unmasked account number now"
    texts = [Text("a", same, split="val"), Text("b", same, split="val"),
             Text("c", same, split="test")]
    found = leakage.scan_between_splits(texts)
    assert {(f.text.source, f.other.source) for f in found} == {("c", "a"), ("c", "b")} or \
        {(f.text.source, f.other.source) for f in found} == {("a", "c"), ("b", "c")}


def test_protected_texts_include_all_cases_and_retrieval_questions():
    sources = {t.source for t in leakage.use_case_texts()}
    assert len(sources) == 100 and "C01 candidate_scenario" in sources
    assert len(leakage.retrieval_question_texts()) == 118


def test_copying_a_use_case_is_caught():
    case = next(t for t in leakage.use_case_texts() if t.source == "C08 candidate_scenario")
    found = leakage.scan_against([Text("row", case.text)], leakage.use_case_texts())
    assert "exact" in {f.rule for f in found}


def test_missing_guide_gives_no_texts(tmp_path):
    assert leakage.guide_texts(tmp_path / "absent.html") == []


def test_guide_sentences_are_extracted(tmp_path):
    guide = tmp_path / "g.html"
    guide.write_text("<style>x{}</style><p>First prompt here. Second &quot;quoted one&quot;</p>",
                     encoding="utf-8")
    texts = [t.text for t in leakage.guide_texts(guide)]
    assert "First prompt here." in texts and any("quoted one" in t for t in texts)
    assert not any("x{}" in t for t in texts)


class Directions:
    """Maps chosen texts to chosen unit vectors."""

    def __init__(self, table):
        self.table = table

    def encode(self, texts, kind):
        return numpy.array([self.table[t] for t in texts], dtype=numpy.float32)


def test_similar_meaning_flags_the_closest_text_once():
    table = {"a": [1, 0], "b": [0, 1], "c": [1, 0], "p": [0.9, 0.4359]}
    candidates = [Text("1", "a", split="val"), Text("2", "b", split="val"),
                  Text("3", "c", split="test")]
    found = leakage.similar_meaning(candidates, [Text("ref", "p")], Directions(table))
    assert [(f.text.source, f.other.source) for f in found] == [("1", "3"), ("3", "ref")]


def test_similar_meaning_ignores_same_split_and_low_scores():
    table = {"a": [1, 0], "b": [1, 0], "p": [0, 1]}
    candidates = [Text("1", "a", split="val"), Text("2", "b", split="val")]
    assert leakage.similar_meaning(candidates, [Text("ref", "p")], Directions(table)) == []
    assert leakage.similar_meaning([], [], Directions({})) == []


def test_calibration_sets_the_level_above_unrelated_pairs():
    table = {"a": [1, 0], "b": [0.96, 0.28], "c": [1, 0], "d": [0, 1]}
    texts = [Text("1", "a", family="x"), Text("2", "b", family="y"),
             Text("3", "c", family="x"), Text("4", "d", family="z")]
    group = {"1": "g1", "2": "g2", "3": "g1", "4": "g3"}
    result = leakage.calibrate(texts, Directions(table), group)
    assert result["threshold"] == pytest.approx(0.96, abs=1e-3)
    assert (result["related_pairs"], result["related_above_threshold"]) == (1, 1.0)


def test_calibration_never_goes_below_the_base_level():
    table = {"a": [1, 0], "b": [0, 1]}
    texts = [Text("1", "a"), Text("2", "b")]
    result = leakage.calibrate(texts, Directions(table), {"1": "x", "2": "y"})
    assert result["threshold"] == leakage.SIMILARITY_FLAG and result["related_above_threshold"] is None
    with pytest.raises(ValueError):
        leakage.calibrate(texts, Directions(table), {"1": "x", "2": "x"})


def test_pair_filter_limits_comparisons():
    table = {"a": [1, 0], "c": [1, 0], "p": [1, 0]}
    candidates = [Text("1", "a", split="val"), Text("3", "c", split="test")]
    found = leakage.similar_meaning(candidates, [Text("ref", "p")], Directions(table),
                                    wanted=lambda a, b: False)
    assert found == []
