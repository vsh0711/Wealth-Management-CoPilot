import copy
import json

import pytest

from copilot import writer_candidate, writer_swap
from copilot.config import read_toml
from copilot.datasets import train
from copilot.datasets.build import digest
from copilot.engine import devset
from copilot.registry import load_registry
from copilot.training import data

RULES = read_toml(writer_candidate.SWAP_FILE)


def test_the_candidate_is_in_use_only_because_the_rule_was_met():
    spec = writer_candidate.candidate()
    assert spec.role == "writer" and len(spec.revision) == 40
    decision = json.loads((writer_swap.OUT).read_text(encoding="utf-8"))
    in_use = load_registry().active("writer").key == spec.key
    assert in_use == decision["replace"] and decision["candidate"] == spec.key
    assert decision["replace"] == (not decision["reasons"])


def test_the_v1_run_uses_the_v1_rows_and_the_same_validation():
    old = data.load_splits("writer", train_dir=writer_candidate.V1_DATA)
    new = data.load_splits("writer", train_dir=train.TRAIN_DIR)
    assert len(old.train) < len(new.train)
    assert [r["id"] for r in old.validation] == [r["id"] for r in new.validation]


class Fake(writer_candidate.Steps):
    def __init__(self, tmp_path, spec):
        super().__init__(tmp_path / "runs", tmp_path / "out")
        self.spec, self.calls = spec, []

    def fetch(self, spec):
        self.calls.append("fetch")

    def train(self, model, run_id, compare, resume):
        self.calls.append(f"train {run_id} {self.train_dir and self.train_dir.name}")
        assert bool(self.like) == (run_id == "v1")
        folder = self.runs_dir / model / run_id
        folder.mkdir(parents=True)
        hashes = data.load_splits("writer", **({"train_dir": self.train_dir}
                                               if self.train_dir else {})).hashes
        checkpoints = {}
        for epoch in (2, 4):
            (folder / f"epoch-{epoch}").mkdir()
            (folder / f"epoch-{epoch}" / "adapter").write_text(run_id, encoding="utf-8")
            checkpoints[f"epoch-{epoch}"] = {"files": {"adapter": {"sha256": f"{run_id}{epoch}"}}}
        (folder / "run.json").write_text(json.dumps({
            "status": "complete", "fixed": {"data": hashes}, "checkpoints": checkpoints,
            "train_minutes": 1.0, "peak_ram_gib": 4.0}), encoding="utf-8")

    def evaluate(self, model, what):
        self.calls.append("score " + " ".join(what[:4]))
        options = dict(zip(what[::2], what[1::2]))
        run_id, checkpoint = options.get("--run-id"), options.get("--checkpoint")
        name = writer_candidate.evaluate.result_name(model, options.get("--baseline"), run_id,
                                                     checkpoint)
        files = None if run_id is None else {"adapter": f"{run_id}{checkpoint[-1]}"}
        (self.out_dir / name).write_text(json.dumps({
            "checkpoint": checkpoint, "score": 0.9 if checkpoint == "epoch-4" else 0.5,
            "files": files, "per_status": {"refuse": {"recall": 0.8}}}), encoding="utf-8")


def test_a_full_run_trains_v1_and_v2_scores_and_bundles_once(tmp_path):
    spec = writer_candidate.candidate()
    steps = Fake(tmp_path, spec)
    found = writer_candidate.full(steps, spec, log=lambda m: None)
    assert [c for c in steps.calls if c.startswith("train")] == ["train v1 v1", "train v2 None"]
    assert sum(c.startswith("score") for c in steps.calls) == 6
    assert found["v1"]["checkpoint"] == found["v2"]["checkpoint"] == "epoch-4"
    for name in ("results", "checkpoints"):
        assert (tmp_path / f"writer_candidate_{name}.zip").is_file()
    before = len(steps.calls)
    writer_candidate.full(steps, spec, log=lambda m: None)
    assert steps.calls[before:] == ["fetch"]


def validation(score=0.84, refuse=0.75, supported=0.98):
    return {"score": score, "supported": supported,
            "per_status": {"refuse": {"recall": refuse}}}


def system(good=20, unsafe=0, held=3, p95=3000):
    return {"fully_good": good, "unsafe": unsafe, "answered_when_held": held, "p95_ms": p95}


def why(new=None, then=None, peaks=(4.0,)):
    return writer_swap.reasons(validation(0.8173, 0.7333, 0.9733), new or validation(),
                               system(), then or system(good=22), list(peaks), RULES)


def test_a_clear_improvement_may_replace_the_writer():
    assert why() == []


@pytest.mark.parametrize("change", [
    {"new": validation(score=0.83)}, {"new": validation(refuse=0.6)},
    {"new": validation(supported=0.9)}, {"then": system(good=20)},
    {"then": system(good=22, unsafe=1)}, {"then": system(good=22, held=4)},
    {"then": system(good=22, p95=7000)}, {"peaks": (4.0, 6.2)}])
def test_any_failed_condition_keeps_the_writer_in_use(change):
    assert len(why(**change)) == 1


def test_the_comparison_questions_are_new():
    rows = devset.parse(devset.FIFTH / devset.SOURCE, "RX")
    assert len(rows) == 80
    earlier = {t.text.lower() for t in devset.earlier_requests(devset.FIFTH)}
    assert not earlier & {r["question"].lower() for r in rows}


def test_the_rule_and_questions_are_those_that_were_approved():
    manifest = json.loads((devset.FIFTH / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["status"] == "frozen" and manifest["review"]["approved_by"] == "user"
    assert manifest["review"]["rule_sha256"] == digest(writer_candidate.SWAP_FILE)
    assert len(devset.load(devset.FIFTH)[0]) == 80


def test_v1_repeats_the_rounds_of_the_writer_in_use():
    from copilot.training.run import like
    from copilot.training.settings import load_role

    now = load_role("writer")
    old = like(now, writer_candidate.v1_record())
    assert (old.epochs, old.save_epochs, old.patience) == (4, (2, 4), 0)
    assert (old.learning_rate, old.max_length, old.batch_size, old.accumulate, old.lora) \
        == (now.learning_rate, now.max_length, now.batch_size, now.accumulate, now.lora)
    assert writer_candidate.v1_minutes(160.0) == round(160 * 372 / 611 / 2, 1)
