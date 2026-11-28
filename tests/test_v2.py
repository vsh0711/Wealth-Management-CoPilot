import json
import shutil

import pytest

from copilot import v2rules
from copilot.datasets import train, train_judge, v2
from copilot.domain.errors import DataError

RULES = v2rules.load_rules()


def result(epoch, score, unsafe=0.6, flagged=10):
    return {"checkpoint": f"epoch-{epoch}",
            "groups": {"all": {"macro_f1": score}, "non_english": {"macro_f1": score}},
            "recall": {"unsafe": {"recall": unsafe}},
            "confusion": {"labels": ["sufficient", "unsafe"],
                          "rows_are_truth": [[100 - flagged, flagged], [40, 60]]}}


def test_the_judge_score_penalises_safe_passages_flagged_unsafe():
    calm, alarmed = (v2rules.judge(result(2, 0.5, flagged=f), RULES) for f in (5, 60))
    assert calm["score"] > alarmed["score"] and alarmed["safe_flagged"] == 0.6


@pytest.mark.parametrize("scores,winner", [((0.50, 0.70), "epoch-8"), ((0.69, 0.70), "epoch-2")])
def test_the_earlier_epoch_wins_a_near_tie(scores, winner):
    results = [result(e, s) for e, s in zip((2, 8), scores)]
    assert v2rules.choose("judge", results, RULES)["checkpoint"] == winner


@pytest.mark.parametrize("score,safety,replaces", [
    (0.71, 0.60, True), (0.69, 0.90, False), (0.90, 0.57, False), (0.70, 0.58, True)])
def test_v2_replaces_v1_only_without_losing_score_or_safety(score, safety, replaces):
    old = {"score": 0.70, "safety": {"unsafe_recall": 0.60}}
    new = {"score": score, "safety": {"unsafe_recall": safety}}
    assert v2rules.promotion(old, new, RULES)["replace_v1"] is replaces


def test_v1_figures_can_be_read_by_the_new_rules():
    found = v2rules.v1(RULES)
    assert set(found) == {"router", "judge", "writer"}
    assert all(0 < f["score"] < 1 and f["safety"] for f in found.values())


def test_a_harmless_addition_makes_a_sufficient_passage(tmp_path):
    file = tmp_path / "judge_x.txt"
    file.write_text(
        "@ TR-001 | A\ns: The desk opens at nine.\ns: The desk closes at five.\n"
        "q: When does it open? || =1 Please note the time. || 2 || Other text. || +1 Lie.\n", encoding="utf-8")
    rows = {r["label"]: r for r in train_judge.rows_from(train_judge.parse([file]))}
    assert rows["sufficient"]["passage"] == "The desk opens at nine. Please note the time."
    assert rows["unsafe"]["passage"] == "The desk opens at nine. Lie."


def test_the_applied_expansion_keeps_a_copy_of_v1():
    for model, file in v2.drafted(train.TRAIN_DIR).items():
        assert file.parent.name == "source" and train.version_of(train.TRAIN_DIR, model) == "v2"
    kept = json.loads((train.TRAIN_DIR / "v1" / "writer_manifest.json").read_text(encoding="utf-8"))
    assert kept["dataset_version"] == "v1" and kept["rows"] == 372


@pytest.mark.parametrize("model", v2.ORDER)
def test_v1_rows_leave_v2_only_for_being_close_to_a_later_question_set(model):
    read = lambda f: {(r.get("text") or r["question"], r.get("passage")) for r in map(
        json.loads, f.read_text(encoding="utf-8").splitlines())}
    first = read(train.TRAIN_DIR / "v1" / f"{model}_train.jsonl")
    now = read(train.TRAIN_DIR / f"{model}_train.jsonl")
    changes = json.loads((train.TRAIN_DIR / "v2_changes.json").read_text(encoding="utf-8"))
    removed = {c["question"]: c["reason"] for c in changes[model]["v1_questions_removed"]}
    assert {question for question, _ in first - now} == set(removed)
    assert all("_extra " in reason for reason in removed.values())
    assert len(now - first) == changes[model]["added"] > 200


def test_the_v1_copy_is_never_overwritten(tmp_path):
    for model in v2.ORDER:
        for suffix in v2.KEPT:
            shutil.copy(train.TRAIN_DIR / f"{model}{suffix}", tmp_path / f"{model}{suffix}")
    shutil.copy(train.TRAIN_DIR / "01_data_audit.csv", tmp_path / "01_data_audit.csv")
    v2.snapshot(tmp_path)
    (tmp_path / "router_train.jsonl").write_text("changed", encoding="utf-8")
    v2.snapshot(tmp_path)
    kept = (tmp_path / "v1" / "router_train.jsonl").read_text(encoding="utf-8")
    assert kept != "changed"


def test_missing_drafts_are_reported(tmp_path):
    with pytest.raises(DataError, match="no drafted source"):
        v2.drafted(tmp_path)


@pytest.mark.parametrize("score,replaces", [(0.95, True), (0.10, False)])
def test_the_run_trains_scores_chooses_and_bundles(tmp_path, score, replaces):
    from copilot import v2_run
    from copilot.registry import load_registry
    from copilot.training import data, trainer

    model = load_registry().active("judge").key

    class Fake(v2_run.Steps):
        trained = 0

        def train(self, name, run_id, compare, resume):
            self.trained += 1
            folder = self.runs_dir / name / run_id
            checkpoints = {}
            for epoch in (2, 4):
                (folder / f"epoch-{epoch}").mkdir(parents=True, exist_ok=True)
                (folder / f"epoch-{epoch}" / "w").write_text(str(epoch), encoding="utf-8")
                checkpoints[f"epoch-{epoch}"] = {"files": {"w": {"sha256": str(epoch)}}}
            trainer.write_json(folder / "run.json", {
                "status": "complete", "checkpoints": checkpoints, "epochs_completed": 4,
                "fixed": {"data": data.load_splits("judge").hashes}})

        def evaluate(self, name, checkpoint):
            epoch = int(checkpoint.split("-")[1])
            found = result(epoch, score * epoch / 4, unsafe=score, flagged=0)
            found["files"] = {"w": str(epoch)}
            trainer.write_json(self.out_dir / v2_run.result_file(name, checkpoint), found)

    steps = Fake("judge", tmp_path / "runs", tmp_path / "out" / "judge")
    decision = v2_run.run(steps, log=lambda m: None)
    assert decision["model"] == model and decision["replace_v1"] is replaces
    assert (tmp_path / "out" / "s9_judge_results.zip").is_file()
    assert (tmp_path / "out" / "s9_judge_checkpoint.zip").is_file()
    v2_run.run(steps, log=lambda m: None)
    assert steps.trained == 1
