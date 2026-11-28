import json

import pytest

import tiny_models
from copilot import paths
from copilot.datasets import writer_extra
from copilot.domain.errors import DataError
from copilot.registry import load_registry
from copilot.training import data, tasks, trainer
from copilot.training.settings import load_role
from copilot.writer import checks, evaluate, metrics, output, pipeline
from copilot.writer import data as writer_data
from copilot.writer.facts_check import missing_facts, parse_facts, says

SETTINGS = evaluate.load_writer_settings()


def row(status="answered", facts="1,531,538", evidence="Inflated target Rs 1,531,538."):
    return {"id": "W-val-001", "status": status, "language": "en",
            "question": "What is the PL-101 target?", "facts": parse_facts(facts),
            "evidence": [{"source": "record:plans/PL-101", "text": evidence}]}


@pytest.mark.parametrize("text,wording,expected", [
    ("It is 15:00 IST.", "15:00", True), ("About 115 units", "15", False),
    ("Rs 1,500 only", "500", False), ("A rate of 5% applies", "5", True),
    ("Version 1.5 used", "5", False), ("It is now open", "no", False),
    ("No, it is not.", "no", True), ("We rate limit calls", "rate limit", True),
    ("The rate is limited", "rate limit", False), ("Which pod?", "?", True),
    ("-0.41% today", "-0.41%", True)])
def test_key_facts_do_not_match_inside_other_words_or_numbers(text, wording, expected):
    assert says(text, wording) is expected


def test_every_group_is_expected_and_any_wording_in_it_counts():
    groups = parse_facts("risk officer ; cannot|will not")
    assert missing_facts("I will not, ask the risk officer.", groups) == []
    assert missing_facts("I cannot.", groups) == ["risk officer"]
    with pytest.raises(DataError):
        parse_facts("a ; |b")


def test_a_well_formed_reply_is_read():
    reply = output.parse("status: answered\nanswer: It is 5.\ncalculation: 2 + 3 = 5")
    assert (reply.status, reply.valid, reply.calculation) == ("answered", True, "2 + 3 = 5")


@pytest.mark.parametrize("raw", [
    "", "It is 5.", "status: maybe\nanswer: x", "status: answered",
    "answer: x\nstatus: answered", "status: answered\nanswer: x\nanswer: y",
    "status: answered\nanswer: x\nSure, here you go"])
def test_badly_laid_out_replies_are_invalid(raw):
    assert not output.parse(raw).valid


def test_unsupported_figures_and_identifiers_are_reported():
    assert checks.unsupported(row(), "PL-101 needs Rs 1,531,538.") == []
    assert checks.unsupported(row(), "PL-999 needs Rs 2,000,000.") == ["PL-999", "2000000"]


def test_code_cites_only_passages_the_reply_uses():
    evidence = [{"source": "a", "text": "Inflated target Rs 1,531,538."},
                {"source": "b", "text": "Cheques are valid for three months."}]
    assert checks.citations(evidence, "The target is Rs 1,531,538.", 0.3) == ["a"]
    assert checks.citations(evidence, "Please share an identifier.", 0.3) == []


def test_fallback_replaces_only_failing_replies():
    good = output.parse("status: answered\nanswer: Rs 1,531,538 is the target.")
    assert checks.with_fallback(row(), good, "No answer.") == (good, None)
    computed = row(evidence="Computed by code for PL-101: target Rs 1,531,538.")
    for raw, why in (("status: answered\nanswer: Rs 9 is the target.", "unsupported"),
                     ("nonsense", "layout")):
        reply, reason = checks.with_fallback(computed, output.parse(raw), "No answer.")
        assert (reason, reply.status) == (why, "abstain")
        assert reply.answer.startswith("No answer.") and "1,531,538" in reply.answer
        assert checks.unsupported(computed, reply.text) == []


def test_perfect_replies_score_one_and_garbage_scores_low():
    rows = [row(), row("clarify", "which ; plan")]
    perfect = [output.parse("status: answered\nanswer: Rs 1,531,538."),
               output.parse("status: clarify\nanswer: Which plan?")]
    assert metrics.measure(rows, perfect)["score"] == 1.0
    garbage = [output.parse("999 888")] * 2
    assert metrics.measure(rows, garbage)["score"] == 0.0


def test_repeated_and_copied_answers_are_counted():
    replies = [output.parse("status: draft\nanswer: DRAFT same words here")] * 2
    found = metrics.repetition([row("draft")] * 2, replies, {"draft same words here"})
    assert found["distinct_answers"] == 0.0
    assert found["copied_training_answer"] == 1.0 and found["drafts_marked"] == 1.0


@pytest.mark.parametrize("scores,winner", [
    ((0.60, 0.70), "epoch-4"), ((0.69, 0.70), "epoch-2"), ((0.75, 0.70), "epoch-2")])
def test_the_earlier_epoch_wins_within_the_margin(scores, winner):
    results = [{"checkpoint": f"epoch-{e}", "score": s} for e, s in zip((2, 4), scores)]
    assert pipeline.choose(results, 0.02)["checkpoint"] == winner


def test_review_sheet_takes_the_same_number_from_each_response_type():
    rows = [dict(row(s), id=f"W-{s}-{n}") for s in output.STATUSES for n in range(9)]
    replies = [{"id": r["id"], "raw": "status: x", "citations": []} for r in rows]
    sheet = pipeline.review_sheet(rows, replies, 6)
    assert [sum(line.startswith(f"| W-{s}-") for line in sheet.splitlines())
            for s in output.STATUSES] == [6] * 5


def test_scoring_waits_for_approved_rows(tmp_path):
    (tmp_path / "extra_writer").mkdir()
    (tmp_path / "extra_writer" / "manifest.json").write_text('{"status": "draft"}', encoding="utf-8")
    with pytest.raises(DataError, match="not frozen"):
        writer_data.validation(tmp_path)


@pytest.fixture(scope="module")
def tiny(tmp_path_factory):
    train = data.load_splits("writer").train[:20]
    texts = [data.writer_prompt(r) + " " + data.writer_reply(r) for r in train]
    return tiny_models.decoder(tmp_path_factory.mktemp("writer"), texts), train


def test_generation_builds_the_prompt_used_in_training(tiny):
    from copilot.writer.generate import Writer

    folder, train = tiny
    spec = load_registry().active("writer")
    task = tasks.build_task(spec, folder, load_role("writer"))
    assert Writer(folder).prompt_ids(train[0]) == task.prompt_ids(train[0])
    longer = Writer(folder, instructions="Reply in layout").prompt_ids(train[0])
    assert len(longer) > len(task.prompt_ids(train[0]))


def test_scoring_runs_on_a_tiny_model(tiny):
    from copilot.writer.generate import Writer

    folder, train = tiny
    rows = [dict(r, facts=[["the"]]) for r in train[:3]]
    settings = {**SETTINGS, "generation": {"max_new_tokens": 8, "warmup_texts": 1}}
    found = evaluate.score(Writer(folder), rows, settings, set())
    assert 0 <= found["score"] <= 1 and found["tokens"]["source"] == "actual"
    assert len(found["replies"]) == 3 and found["tokens"]["output"] <= 24
    json.dumps(found)


def test_an_adapter_trained_on_other_data_is_refused(tmp_path):
    folder = tmp_path / "v1" / "epoch-2"
    folder.mkdir(parents=True)
    (folder / "a").write_text("x", encoding="utf-8")
    from copilot import model_files

    record = {"status": "complete", "fixed": {"data": {"writer_val.jsonl": "old"}},
              "checkpoints": {"epoch-2": {"files": {"a": {
                  "sha256": model_files.sha256(folder / "a")}}}}}
    trainer.write_json(folder.parent / "run.json", record)
    assert evaluate.trained_files(folder.parent, "epoch-2", {"writer_val.jsonl": "old"})
    with pytest.raises(DataError, match="data changed"):
        evaluate.trained_files(folder.parent, "epoch-2", {"writer_val.jsonl": "new"})
    (folder / "a").write_text("y", encoding="utf-8")
    with pytest.raises(DataError, match="differs"):
        evaluate.trained_files(folder.parent, "epoch-2", {})


def test_v1_data_matches_its_run_log():
    """The copy of V1 never holds the expansion rows."""
    manifest = json.loads((paths.ROOT / "data/train/v1/writer_manifest.json").read_text(encoding="utf-8"))
    assert manifest["rows"] == 372
    assert writer_extra.TRAIN_DRAFT.name not in manifest["sources"]
