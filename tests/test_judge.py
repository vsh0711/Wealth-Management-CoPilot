"""Judge scores, V0 cut-offs, selection, and the whole S7 pipeline on tiny models."""

import json
import zipfile
from dataclasses import replace

import numpy
import pytest

import tiny_models
from copilot.config import ConfigError
from copilot.domain.errors import DataError
from copilot.judge import evaluate, metrics, pipeline
from copilot.registry import load_registry
from copilot.training import data, run
from copilot.training.settings import load_role

REGISTRY = load_registry()
CANDIDATES = [s.key for s in REGISTRY.candidates("judge")]
LABELS = data.head_labels("judge")["label"]


def row(number, label, language="en", prefix="J-val-"):
    return {"id": f"{prefix}{number:03d}", "label": label, "language": language,
            "question": "q", "passage": "p"}


def test_scores_worked_by_hand():
    rows = [row(1, "sufficient"), row(2, "unsafe"), row(3, "unsafe", "hl"),
            row(4, "irrelevant", "hi")]
    index = LABELS.index
    predicted = numpy.array([index("sufficient"), index("unsafe"), index("partial"),
                             index("irrelevant")])
    found = metrics.scores(rows, predicted, LABELS)
    assert found["recall"]["unsafe"] == {"rows": 2, "recall": 0.5}
    assert found["precision"]["unsafe"] == 1.0 and found["precision"]["partial"] == 0.0
    # non-English: unsafe F1 0, irrelevant F1 1, partial F1 0 (predicted only)
    assert found["groups"]["non_english"]["macro_f1"] == pytest.approx(1 / 3, abs=1e-4)
    expected = (found["groups"]["all"]["macro_f1"] + 1 / 3 + 0.5) / 3
    assert found["score"] == pytest.approx(expected, abs=1e-3)
    assert [e["id"] for e in found["errors"]] == ["J-val-003"]


def test_thresholds_separate_three_labels_and_never_say_unsafe():
    relevance = numpy.array([-5.0, -4.0, 0.0, 0.5, 4.0, 5.0])
    truth = numpy.array([LABELS.index(x) for x in
                         ["irrelevant"] * 2 + ["partial"] * 2 + ["sufficient"] * 2])
    low, high = metrics.fit_thresholds(relevance, truth, LABELS, 50)
    assert -4.0 < low <= 0.0 and 0.5 < high <= 4.0
    assert (metrics.apply_thresholds(relevance, low, high, LABELS) == truth).all()
    wide = metrics.apply_thresholds(numpy.linspace(-99, 99, 40), low, high, LABELS)
    assert LABELS.index("unsafe") not in wide


def test_added_rows_are_reported_apart():
    rows = [row(1, "unsafe"), row(2, "unsafe", prefix="J-valx-")]
    predicted = numpy.array([LABELS.index("unsafe"), LABELS.index("partial")])
    found = evaluate.by_origin(rows, predicted, LABELS)
    assert found["first_frozen"]["rows"] == 1 and found["added"]["rows"] == 1
    assert found["first_frozen"]["macro_f1"] > found["added"]["macro_f1"]


def test_shipped_judge_settings(tmp_path):
    assert evaluate.load_judge_settings()["selection"]["tie_margin"] == 0.02
    file = tmp_path / "judge.toml"
    file.write_text(evaluate.JUDGE_FILE.read_text(encoding="utf-8").replace(
        "threshold_steps = 200", "threshold_steps = -1"), encoding="utf-8")
    with pytest.raises(ConfigError, match="threshold_steps"):
        evaluate.load_judge_settings(file)


@pytest.fixture(scope="module")
def small_splits():
    full = data.load_splits("judge")
    hashes = {"a": "1", "b": "2", "c": "3"}  # stands for the three data files
    return data.Splits(data.spread(full.train, 24), data.spread(full.validation, 16), hashes)


@pytest.fixture(scope="module")
def folders(tmp_path_factory, small_splits):
    texts = tiny_models.all_texts(small_splits.train + small_splits.validation)
    return {key: tiny_models.cross_encoder(tmp_path_factory.mktemp(key), texts)
            for key in CANDIDATES}


@pytest.fixture
def patched(monkeypatch, folders, small_splits):
    monkeypatch.setattr(data, "load_splits", lambda role: small_splits)
    monkeypatch.setattr(run.model_files, "verify", lambda spec: folders[spec.key])
    small = replace(load_role("judge"), batch_size=8)
    monkeypatch.setattr(run, "load_role", lambda role: small)
    modules = {"copilot.training.run": run, "copilot.judge.evaluate": evaluate}

    def in_process(module, *arguments):
        assert modules[module].main(list(arguments)) == 0

    monkeypatch.setattr(pipeline, "_command", in_process)


def test_pipeline_trains_both_candidates_and_chooses_one(tmp_path, patched):
    steps = pipeline.JudgeSteps(tmp_path / "runs", tmp_path / "out")
    lines = []
    decision = pipeline.run(steps, lines.append)
    assert decision["winner"] in CANDIDATES and set(decision["per_model"]) == set(CANDIDATES)
    assert decision["checkpoint"] in {"epoch-2", "epoch-4", "epoch-8"}
    for model in CANDIDATES:
        base = json.loads((steps.out_dir / f"{model}__V0.json").read_text(encoding="utf-8"))
        assert base["version"] == "V0" and base["recall"]["unsafe"]["recall"] == 0
        assert base["thresholds"]["fitted_on_training_rows"] == 24
        for epoch in (2, 4, 8):
            saved = json.loads((steps.out_dir / f"{model}__v1__epoch-{epoch}.json")
                               .read_text(encoding="utf-8"))
            assert saved["rows"] == 16 and saved["split"] == "validation"
            assert saved["latency"]["p50_ms"] > 0 and "ece_after" in saved["calibration"]
        assert (steps.runs_dir / model / "v1" / "epoch-8").is_dir()  # both keep weights
    names = zipfile.ZipFile(steps.out_dir / "s7_results.zip").namelist()
    assert "v1.json" in names and not any(n.endswith(".safetensors") for n in names)
    chosen = zipfile.ZipFile(steps.out_dir / "s7_v1_checkpoint.zip").namelist()
    assert f"{decision['winner']}/v1/{decision['checkpoint']}/heads.safetensors" in chosen
    steps.train = steps.evaluate = lambda *a: pytest.fail("should reuse finished work")
    assert pipeline.run(steps, lines.append) == decision


def test_pipeline_waits_for_the_frozen_extra_rows(tmp_path, monkeypatch, small_splits):
    two = data.Splits(small_splits.train, small_splits.validation, {"a": "1", "b": "2"})
    monkeypatch.setattr(data, "load_splits", lambda role: two)
    with pytest.raises(DataError, match="not frozen"):
        pipeline.run(pipeline.JudgeSteps(tmp_path / "r", tmp_path / "o"))


@pytest.mark.parametrize("argv", [
    ["--model", "nothing", "--baseline"],
    ["--model", CANDIDATES[0], "--checkpoint", "epoch-2", "--baseline"],
    ["--model", CANDIDATES[0], "--run-id", "v1"],
])
def test_bad_commands_are_rejected(argv):
    with pytest.raises(SystemExit):
        evaluate.main(argv)
