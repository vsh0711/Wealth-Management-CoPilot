"""Router metrics, the selection rule, V0, checkpoint scoring and the whole S6 pipeline."""

import json
import shutil
import zipfile
from dataclasses import replace

import numpy
import pytest

import tiny_models
from copilot.config import ConfigError
from copilot.domain.errors import DataError
from copilot.registry import load_registry
from copilot.router import evaluate, metrics, pipeline, select
from copilot.training import data, run, trainer
from copilot.training.settings import for_comparison, load_role

REGISTRY = load_registry()
CANDIDATES = [s.key for s in REGISTRY.candidates("router")]
SETTINGS = evaluate.load_router_settings()


# --- metrics, worked by hand ---

def test_softmax_and_log_loss():
    logits = numpy.array([[0.0, 0.0], [numpy.log(3.0), 0.0]])
    assert metrics.softmax(logits)[1] == pytest.approx([0.75, 0.25])
    expected = -(numpy.log(0.5) + numpy.log(0.75)) / 2
    assert metrics.log_loss(logits, numpy.array([0, 0])) == pytest.approx(expected)


def test_calibration_error_is_the_weighted_confidence_gap():
    probabilities = numpy.array([[0.9, 0.1], [0.9, 0.1], [0.6, 0.4], [0.6, 0.4]])
    truth = numpy.array([0, 1, 0, 0])
    # bin 0.9: accuracy 0.5, gap 0.4; bin 0.6: accuracy 1.0, gap 0.4
    assert metrics.expected_calibration_error(probabilities, truth, 10) == pytest.approx(0.4)


def test_temperature_softens_an_overconfident_model():
    logits = numpy.array([[8.0, 0.0]] * 10)
    truth = numpy.array([0] * 7 + [1] * 3)
    temperature = metrics.fit_temperature(logits, truth)
    assert temperature > 1
    assert metrics.softmax(logits, temperature)[0][0] == pytest.approx(0.7, abs=0.02)


def test_scores_by_language_risk_recall_and_errors():
    labels = {"intent": ["a", "b"], "risk": ["none", "bad"], "language": ["en", "hl", "hi"],
              "data_need": ["x", "y"]}
    rows = [{"id": str(i), "text": "t", "language": lang, "intent": intent, "risk": risk,
             "data_need": "x"}
            for i, (lang, intent, risk) in enumerate(
                [("en", "a", "none"), ("en", "b", "bad"), ("hl", "a", "bad"),
                 ("hi", "b", "none")])]
    one_hot = lambda head, picks: numpy.eye(len(labels[head]))[picks] * 5
    logits = {"intent": one_hot("intent", [0, 1, 1, 1]), "risk": one_hot("risk", [0, 1, 0, 0]),
              "language": one_hot("language", [0, 0, 1, 2]),
              "data_need": one_hot("data_need", [0, 0, 0, 0])}
    found = metrics.evaluate(rows, logits, labels, 10)
    assert found["groups"]["non_english"]["rows"] == 2
    assert found["groups"]["non_english"]["heads"]["intent"]["accuracy"] == 0.5
    assert found["groups"]["en"]["heads"]["intent"]["accuracy"] == 1.0
    assert found["risk_recall"]["bad"] == {"rows": 2, "recall": 0.5}
    assert {(e["id"], e["label"]) for e in found["errors"]} == {("2", "intent"), ("2", "risk")}
    assert found["intent_confusion"]["rows_are_truth"] == [[1, 1], [0, 2]]
    everyone = found["groups"]["all"]["mean_macro_f1"]
    other = found["groups"]["non_english"]["heads"]["intent"]["macro_f1"]
    assert found["score"] == pytest.approx((everyone + other) / 2, abs=1e-4)


# --- the selection rule ---

def result(model, score, p50, checkpoint="epoch-3"):
    return {"model": model, "checkpoint": checkpoint, "score": score, "model_bytes": 1,
            "latency": {"p50_ms": p50, "p95_ms": p50 * 2}}


@pytest.mark.parametrize("results, winner", [
    ([result("a", 0.80, 30), result("b", 0.70, 5)], "a"),     # clearly ahead
    ([result("a", 0.80, 30), result("b", 0.79, 5)], "b"),     # within the margin, faster
    ([result("a", 0.80, 30), result("b", 0.78, 5)], "b"),     # exactly at the margin
    ([result("a", 0.80, 30), result("b", 0.779, 5)], "a"),    # just outside
    ([result("a", 0.80, 5), result("b", 0.80, 5.1)], "a"),
])
def test_selection_rule(results, winner):
    decision = select.rank(results, 0.02)
    assert decision["winner"] == winner and decision["reason"]
    assert [r["score"] for r in decision["ranking"]] == sorted(
        (r["score"] for r in results), reverse=True)


def test_nothing_to_select_is_an_error():
    with pytest.raises(ValueError):
        select.rank([], 0.02)


def test_shipped_router_settings():
    assert SETTINGS["selection"]["tie_margin"] == 0.02
    assert for_comparison("router", load_role("router")).save_epochs == (3,)
    with pytest.raises(ConfigError, match="comparison budget"):
        for_comparison("writer", load_role("writer"))


def test_negative_router_setting_is_rejected(tmp_path):
    text = evaluate.ROUTER_FILE.read_text(encoding="utf-8")
    file = tmp_path / "router.toml"
    file.write_text(text.replace("tie_margin = 0.02", "tie_margin = -1"), encoding="utf-8")
    with pytest.raises(ConfigError, match="tie_margin"):
        evaluate.load_router_settings(file)


def test_label_descriptions_cover_every_label():
    found = evaluate.descriptions()
    assert {h: list(v) for h, v in found.items()} == data.head_labels("router")


# --- real code paths with tiny random models ---

@pytest.fixture(scope="module")
def small_splits():
    full = data.load_splits("router")
    return data.Splits(data.spread(full.train, 16), data.spread(full.validation, 24), full.hashes)


@pytest.fixture(scope="module")
def folders(tmp_path_factory, small_splits):
    rows = small_splits.train + small_splits.validation
    texts = tiny_models.all_texts(rows + [evaluate.descriptions()])
    return {key: tiny_models.encoder(tmp_path_factory.mktemp(key), texts) for key in CANDIDATES}


class TinySteps(pipeline.Steps):
    """The real steps and their real arguments, run in this process instead of a new one."""

    def __init__(self, runs_dir, out_dir):
        super().__init__(runs_dir, out_dir)
        self.done = []

    def train(self, model, run_id, compare, resume):
        self.done.append(("train", model, run_id, compare, resume))
        super().train(model, run_id, compare, resume)

    def evaluate(self, model, run_id, checkpoint):
        self.done.append(("evaluate", model, run_id, checkpoint))
        super().evaluate(model, run_id, checkpoint)


@pytest.fixture
def patched(monkeypatch, folders, small_splits):
    monkeypatch.setattr(data, "load_splits", lambda role: small_splits)
    monkeypatch.setattr(run.model_files, "verify", lambda spec: folders[spec.key])
    small = replace(load_role("router"), batch_size=8, max_length=64)
    monkeypatch.setattr(run, "load_role", lambda role: small)
    monkeypatch.setattr(pipeline, "load_role", lambda role: small)
    modules = {"copilot.training.run": run, "copilot.router.evaluate": evaluate}

    def in_process(module, *arguments):
        assert modules[module].main(list(arguments)) == 0

    monkeypatch.setattr(pipeline, "_command", in_process)


def test_pipeline_compares_trains_the_winner_and_bundles(tmp_path, patched):
    steps = TinySteps(tmp_path / "runs", tmp_path / "out")
    lines = []
    version = pipeline.run(steps, lines.append)
    decision = json.loads((steps.out_dir / "comparison.json").read_text(encoding="utf-8"))
    winner = decision["winner"]
    assert winner in CANDIDATES and decision["budget_epochs"] == 3
    assert {r["model"] for r in decision["ranking"]} == set(CANDIDATES)
    assert version["checkpoint"] in {"epoch-3", "epoch-5", "epoch-10"}
    assert version["epochs_completed"] == 10 and len(version["ranking"]) == 3
    for model in CANDIDATES:
        kept = (steps.runs_dir / model / pipeline.COMPARE_RUN / "epoch-3").exists()
        assert kept == (model == winner)
        record = json.loads((steps.runs_dir / model / pipeline.COMPARE_RUN / "run.json")
                            .read_text(encoding="utf-8"))
        assert record["checkpoints"]["epoch-3"]["files"]  # hashes survive deletion
        assert (steps.out_dir / f"{model}__V0.json").is_file()
    trained = [s for s in steps.done if s[0] == "train"]
    assert [s[1:] for s in trained] == (
        [(m, "s6-compare", True, False) for m in CANDIDATES] + [(winner, "v1", False, False)])

    scored = json.loads((steps.out_dir / f"{winner}__v1__{version['checkpoint']}.json")
                        .read_text(encoding="utf-8"))
    assert scored["split"] == "validation" and scored["rows"] == 24
    assert set(scored["groups"]["all"]["heads"]) == {"intent", "data_need", "risk", "language"}
    assert scored["latency"]["p50_ms"] > 0 and scored["model_bytes"] > 0
    assert set(scored["language_routing"]) == {"model_language_label", "word_list", "either"}
    names = zipfile.ZipFile(steps.out_dir / "s6_results.zip").namelist()
    assert {"comparison.json", "v1.json", f"runs/{winner}/v1/run.json"} <= set(names)
    assert not any(n.endswith(".safetensors") for n in names)
    chosen = zipfile.ZipFile(steps.out_dir / "s6_v1_checkpoint.zip").namelist()
    assert f"{winner}/v1/{version['checkpoint']}/heads.safetensors" in chosen

    again = TinySteps(steps.runs_dir, steps.out_dir)
    assert pipeline.run(again, lines.append) == version
    assert again.done == []  # nothing is retrained or rescored


def test_pipeline_resumes_a_stopped_run_and_sets_aside_a_dead_one(tmp_path, patched):
    steps = TinySteps(tmp_path / "runs", tmp_path / "out")
    first, second = CANDIDATES[:2]
    dead = steps.runs_dir / first / pipeline.COMPARE_RUN
    dead.mkdir(parents=True)
    (dead / "run.json").write_text('{"status": "failed"}', encoding="utf-8")
    pipeline.ensure_trained(steps, first, pipeline.COMPARE_RUN, True, lambda *_: None)
    assert (steps.runs_dir / first / f"{pipeline.COMPARE_RUN}.failed-1" / "run.json").is_file()

    stopped = steps.runs_dir / second / pipeline.COMPARE_RUN
    stopped.mkdir(parents=True)
    (stopped / "run.json").write_text('{"status": "failed"}', encoding="utf-8")
    (stopped / trainer.STATE).write_bytes(b"state")
    asked = []
    steps.train = lambda *a: asked.append(a)
    pipeline.ensure_trained(steps, second, pipeline.COMPARE_RUN, True, lambda *_: None)
    assert asked == [(second, pipeline.COMPARE_RUN, True, True)]


def test_a_changed_checkpoint_is_refused_and_a_stale_score_redone(tmp_path, patched,
                                                                   small_splits):
    steps = TinySteps(tmp_path / "runs", tmp_path / "out")
    model = CANDIDATES[0]
    quiet = lambda *_: None
    pipeline.ensure_trained(steps, model, pipeline.COMPARE_RUN, True, quiet)
    arguments = (model, pipeline.COMPARE_RUN, "epoch-3", small_splits.hashes, quiet)
    pipeline.ensure_scored(steps, *arguments)
    target = steps.out_dir / evaluate.result_name(model, pipeline.COMPARE_RUN, "epoch-3")
    stale = json.loads(target.read_text(encoding="utf-8"))
    stale["data"] = {}
    target.write_text(json.dumps(stale), encoding="utf-8")
    steps.done.clear()
    assert pipeline.ensure_scored(steps, *arguments)["data"] == small_splits.hashes
    assert steps.done
    folder = steps.runs_dir / model / pipeline.COMPARE_RUN / "epoch-3"
    with open(folder / "heads.safetensors", "ab") as handle:
        handle.write(b"x")
    with pytest.raises(DataError, match="differs from the run log"):
        evaluate.evaluate(REGISTRY.models[model], pipeline.COMPARE_RUN, "epoch-3",
                          steps.runs_dir, steps.out_dir)
    shutil.rmtree(folder)
    with pytest.raises(DataError):
        evaluate.evaluate(REGISTRY.models[model], pipeline.COMPARE_RUN, "epoch-3",
                          steps.runs_dir, steps.out_dir)


def test_baseline_leaves_the_base_model_untouched(tmp_path, patched, folders):
    before = (folders[CANDIDATES[0]] / "model.safetensors").read_bytes()
    found = evaluate.evaluate(REGISTRY.models[CANDIDATES[0]], out_dir=tmp_path,
                              model_folder=folders[CANDIDATES[0]])
    assert found["version"] == "V0" and 0 <= found["score"] <= 1
    assert (folders[CANDIDATES[0]] / "model.safetensors").read_bytes() == before


@pytest.mark.parametrize("argv", [
    ["--model", "nothing", "--baseline"],
    ["--model", CANDIDATES[0], "--run-id", "v1"],
])
def test_bad_evaluate_commands_are_rejected(argv):
    with pytest.raises(SystemExit):
        evaluate.main(argv)


def test_a_failed_step_stops_the_pipeline(capfd):
    with pytest.raises(DataError, match="failed"):
        pipeline._command("copilot.router.evaluate", "--model", "nothing", "--baseline")
