"""The training harness, exercised with tiny random models on the approved data."""

import csv
import json
import shutil
from dataclasses import replace

import pytest
import torch
from safetensors.torch import load_file
from transformers import AutoTokenizer

import tiny_models
from copilot import model_files
from copilot.config import ConfigError, load_settings
from copilot.datasets import heldout, train
from copilot.domain.errors import DataError
from copilot.registry import ROLES, load_registry
from copilot.training import data, run, tasks, trainer
from copilot.training.monitor import GIB, MemoryLimitError, MemoryMonitor
from copilot.training.settings import TRAINING_FILE, Smoke, load_role, load_smoke

REGISTRY = load_registry()
PROJECT = load_settings()
SMALL = Smoke(train_rows=8, validation_rows=4, epochs=1)
SHIPPED = TRAINING_FILE.read_text(encoding="utf-8")


@pytest.fixture(scope="module")
def splits():
    loaded = {role: data.load_splits(role) for role in ROLES}
    return {role: data.Splits(data.spread(s.train, 12), data.spread(s.validation, 4), s.hashes)
            for role, s in loaded.items()}


@pytest.fixture(scope="module")
def folders(tmp_path_factory, splits):
    made = {}
    for role in ROLES:
        rows = splits[role].train + splits[role].validation
        texts = tiny_models.all_texts(rows)
        if role == "writer":
            texts += [data.writer_prompt(r) + " " + data.writer_reply(r) for r in rows]
        build = tiny_models.decoder if role == "writer" else tiny_models.encoder
        made[role] = build(tmp_path_factory.mktemp(role), texts)
    return made


def small(role, **changes):
    defaults = dict(epochs=2, save_epochs=(1, 2), batch_size=4, accumulate=1, max_length=640)
    if role == "writer":
        defaults.update(batch_size=1, accumulate=3)
    return replace(load_role(role), **{**defaults, **changes})


def plan(role, folders, splits, run_dir, smoke=None, project=PROJECT, **changes):
    return trainer.Plan(REGISTRY.active(role), folders[role], small(role, **changes), project,
                        splits[role], run_dir, smoke)


def quiet(*_):
    pass


# --- settings ---

@pytest.mark.parametrize("role", ROLES)
def test_shipped_settings_load(role):
    settings = load_role(role)
    assert settings.save_epochs[-1] == settings.epochs
    assert (settings.lora is not None) == (role == "writer")
    assert load_smoke(role).epochs == 1


def test_shipped_settings_match_the_approved_choices():
    assert load_role("router").save_epochs == (3, 5, 10)
    assert load_role("judge").save_epochs == (2, 4, 8)
    writer = load_role("writer")
    assert (writer.save_epochs, writer.lora.rank, writer.max_length) == ((2, 4, 6, 8), 16, 768)


@pytest.mark.parametrize("old, new, message", [
    ("epochs = 10", "epochs = 0", "epochs"),
    ("save_epochs = [3, 5, 10]", "save_epochs = [3, 11]", "save_epochs"),
    ("save_epochs = [3, 5, 10]", "save_epochs = [5, 3]", "save_epochs"),
    ("batch_size = 16", "batch_size = 1.5", "batch_size"),
    ("learning_rate = 3e-5", "learning_rate = 0", "learning_rate"),
    ("patience = 0", "patience = 0\ndropout = 1", "unknown"),
    ("patience = 0\n", "", "missing"),
])
def test_bad_settings_are_rejected(tmp_path, old, new, message):
    assert old in SHIPPED
    file = tmp_path / "training.toml"
    file.write_text(SHIPPED.replace(old, new, 1), encoding="utf-8")
    with pytest.raises(ConfigError, match=message):
        load_role("router", file)


# --- data ---

def copied_data(tmp_path):
    train_dir, held_dir = tmp_path / "train", tmp_path / "heldout"
    shutil.copytree(train.TRAIN_DIR, train_dir, ignore=shutil.ignore_patterns("source"))
    shutil.copytree(heldout.HELDOUT_DIR, held_dir)
    return train_dir, held_dir


@pytest.mark.parametrize("name, key, message", [
    ("train/router_manifest.json", "status", "not approved"),
    ("heldout/manifest.json", "status", "not frozen"),
])
def test_unapproved_data_is_refused(tmp_path, name, key, message):
    train_dir, held_dir = copied_data(tmp_path)
    manifest = json.loads((tmp_path / name).read_text(encoding="utf-8"))
    manifest[key] = "draft"
    (tmp_path / name).write_text(json.dumps(manifest), encoding="utf-8")
    with pytest.raises(DataError, match=message):
        data.load_splits("router", train_dir, held_dir)


@pytest.mark.parametrize("name", ["train/router_train.jsonl", "heldout/router_val.jsonl"])
def test_altered_data_is_refused(tmp_path, name):
    train_dir, held_dir = copied_data(tmp_path)
    with open(tmp_path / name, "a", encoding="utf-8") as handle:
        handle.write('{"id": "added"}\n')
    with pytest.raises(DataError, match="differs"):
        data.load_splits("router", train_dir, held_dir)


def test_the_test_split_is_not_needed(tmp_path):
    train_dir, held_dir = copied_data(tmp_path)
    for file in held_dir.glob("*_test.jsonl"):
        file.unlink()
    assert data.load_splits("router", train_dir, held_dir).validation


def test_spread_is_stable_and_covers_lengths():
    rows = [{"id": str(i), "text": "x" * i} for i in range(100)]
    chosen = data.spread(rows, 10)
    assert chosen == data.spread(list(reversed(rows)), 10)
    lengths = [len(r["text"]) for r in chosen]
    assert lengths == sorted(set(lengths)) and lengths[0] < 10 and lengths[-1] >= 90
    assert data.spread(rows, 500) == rows


def test_writer_text_never_shows_source_ids(splits):
    for row in splits["writer"].train:
        shown = data.writer_prompt(row)
        for item in row["evidence"]:
            assert item["text"] in shown
            for key, value in item.items():
                if key != "text" and isinstance(value, str):
                    assert value not in shown or value in item["text"] + row["question"]
        assert data.writer_reply(row).startswith(f"status: {row['status']}\nanswer: ")


# --- pieces ---

def test_macro_f1_by_hand():
    # class 0: F1 2/3, class 1: F1 4/5, class 2 absent from both and so ignored
    assert tasks.macro_f1([0, 0, 1, 1], [0, 1, 1, 1], 3) == pytest.approx((2 / 3 + 4 / 5) / 2)


def test_learning_rate_rises_then_falls():
    factors = [trainer.learning_rate_factor(s, 10, 2) for s in range(11)]
    assert factors[:3] == pytest.approx([1 / 3, 2 / 3, 1.0])
    assert factors[2:] == sorted(factors[2:], reverse=True) and factors[-1] == 0


def test_memory_limit_stops_the_run():
    with MemoryMonitor(1.0, read=lambda: 2 * GIB) as memory:
        with pytest.raises(MemoryLimitError, match="2.00 GiB"):
            memory.check()
    assert memory.peak_gib == 2


@pytest.mark.parametrize("role, loader, message", [
    ("writer", "cross_encoder", "generative"),
    ("router", "causal_lm_lora", "no classification trainer"),
    ("embedder", "mean_pool_embedder", "no training task"),
])
def test_unsupported_loader_is_explained(tmp_path, role, loader, message):
    spec = replace(REGISTRY.active("router"), role=role, loader=loader)
    with pytest.raises(ConfigError, match=message):
        tasks.build_task(spec, tmp_path, small("router"))


def test_writer_trains_on_the_reply_only(folders, splits):
    task = tasks.build_task(REGISTRY.active("writer"), folders["writer"], small("writer"))
    row = max(splits["writer"].train, key=lambda r: len(r["evidence"]))
    example = task.encode([row])[0]
    reply = [t for t in example["labels"] if t != tasks.IGNORE]
    assert reply[-1] == task.end and example["input_ids"][-len(reply):] == reply
    prompt = len(example["input_ids"]) - len(reply)
    assert example["labels"][:prompt] == [tasks.IGNORE] * prompt


def test_long_evidence_is_dropped_but_the_reply_is_kept(folders, splits):
    roomy = tasks.build_task(REGISTRY.active("writer"), folders["writer"], small("writer"))
    row = max(splits["writer"].train, key=lambda r: len(r["evidence"]))
    full = roomy.encode([row])[0]
    tight = tasks.build_task(REGISTRY.active("writer"), folders["writer"],
                             small("writer", max_length=len(full["input_ids"]) - 1))
    cut = tight.encode([row])[0]
    assert tight.truncated == 1 and len(cut["input_ids"]) < len(full["input_ids"])
    assert [t for t in cut["labels"] if t >= 0] == [t for t in full["labels"] if t >= 0]
    with pytest.raises(DataError, match="does not fit"):
        tasks.build_task(REGISTRY.active("writer"), folders["writer"],
                         small("writer", max_length=8)).encode([row])


@pytest.mark.parametrize("key", sorted(k for k, s in REGISTRY.models.items() if s.role in ROLES))
def test_no_approved_row_is_cut_by_the_real_tokenizer(key):
    spec = REGISTRY.models[key]
    folder = model_files.folder_for(spec)
    if not (folder / "manifest.json").is_file():
        pytest.skip(f"{key} is not downloaded")
    full = data.load_splits(spec.role)
    settings = load_role(spec.role)
    tokenizer = AutoTokenizer.from_pretrained(folder, local_files_only=True)
    # Only the tokenizer is needed, so the model weights are not loaded.
    cls = tasks.WriterTask if spec.role == "writer" else tasks.ClassifierTask
    task = cls.__new__(cls)
    task.spec, task.settings, task.tokenizer, task.truncated = spec, settings, tokenizer, 0
    if spec.role == "writer":
        task.end = tokenizer.eos_token_id
    else:
        task.labels = data.head_labels(spec.role)
    task.encode(full.train + full.validation)
    assert task.truncated == 0


# --- whole runs ---

@pytest.mark.parametrize("role", ROLES)
def test_a_run_saves_checkpoints_and_a_full_log(role, folders, splits, tmp_path):
    out = tmp_path / "run"
    record = trainer.train(plan(role, folders, splits, out), log=quiet)
    assert record == json.loads((out / "run.json").read_text(encoding="utf-8"))
    assert record["status"] == "complete" and record["epochs_completed"] == 2
    assert not (out / trainer.STATE).exists()
    assert (out / "loss.png").read_bytes().startswith(b"\x89PNG")
    with open(out / "history.csv", encoding="utf-8") as handle:
        assert [r["epoch"] for r in csv.DictReader(handle)] == ["1", "2"]
    params = record["parameters"]
    assert 0 < params["changed"] <= params["trainable"] <= params["total"]
    assert params["frozen_unchanged"]
    assert 0 < record["peak_ram_gib"] <= PROJECT.ram_cap_gb
    assert record["fixed"]["data"] == splits[role].hashes
    assert record["environment"]["threads"] <= PROJECT.threads
    assert {"epoch-1", "epoch-2"} <= record["checkpoints"].keys()
    for name, saved in record["checkpoints"].items():
        for file, facts in saved["files"].items():
            assert trainer.model_files.sha256(out / name / file) == facts["sha256"]


def test_classifier_checkpoint_can_be_reloaded(folders, splits, tmp_path):
    trainer.train(plan("router", folders, splits, tmp_path / "run"), log=quiet)
    saved = tmp_path / "run" / "epoch-2"
    facts = json.loads((saved / "labels.json").read_text(encoding="utf-8"))
    assert set(facts["heads"]) == {"intent", "data_need", "risk", "language"}
    heads = load_file(saved / "heads.safetensors")
    assert heads["intent.weight"].shape[0] == len(facts["heads"]["intent"])
    assert (saved / "model.safetensors").is_file() and (saved / "tokenizer.json").is_file()


def test_writer_saves_adapters_only(folders, splits, tmp_path):
    record = trainer.train(plan("writer", folders, splits, tmp_path / "run"), log=quiet)
    saved = tmp_path / "run" / "epoch-2"
    weights = load_file(saved / "adapter_model.safetensors")
    assert weights and all("lora_" in name for name in weights)
    assert not (saved / "model.safetensors").exists()
    assert record["parameters"]["trainable"] < record["parameters"]["total"]


def losses(record):
    return [h[k] for h in record["history"] for k in ("train_loss", "val_loss")]


@pytest.mark.parametrize("role", ["router", "writer"])
def test_resume_matches_an_uninterrupted_run(role, folders, splits, tmp_path):
    changes = dict(epochs=3, save_epochs=(3,))
    whole = trainer.train(plan(role, folders, splits, tmp_path / "a", **changes), log=quiet)
    second = plan(role, folders, splits, tmp_path / "b", **changes)
    paused = trainer.train(second, stop_after=1, log=quiet)
    assert paused["status"] == "paused" and (tmp_path / "b" / trainer.STATE).is_file()
    resumed = trainer.train(second, resume=True, log=quiet)
    assert resumed["sessions"] == 2
    assert losses(resumed) == pytest.approx(losses(whole), abs=1e-5)
    name = "adapter_model.safetensors" if role == "writer" else "heads.safetensors"
    one = load_file(tmp_path / "a" / "epoch-3" / name)
    two = load_file(tmp_path / "b" / "epoch-3" / name)
    for key in one:
        assert torch.allclose(one[key], two[key], atol=1e-5), key


def test_the_code_fingerprint_ignores_line_endings_and_unrelated_files(tmp_path):
    def project(name, newline, extra=""):
        root = tmp_path / name
        (root / "src/copilot/training").mkdir(parents=True)
        (root / "src/copilot/training/a.py").write_bytes(b"x = 1" + newline + extra.encode())
        (root / "uv.lock").write_bytes(b"lock" + newline)
        return root

    unix, windows = project("unix", b"\n"), project("windows", b"\r\n")
    first = trainer.code_fingerprint(unix)
    assert first == trainer.code_fingerprint(windows)
    assert list(first["files"]) == ["src/copilot/training/a.py", "uv.lock"]
    (unix / "src/copilot/other.py").write_text("y = 2\n", encoding="utf-8")
    with_other = trainer.code_fingerprint(unix)
    assert with_other["sha256"] == first["sha256"]
    assert "src/copilot/other.py" in with_other["files"]
    changed = project("changed", b"\n", extra="y = 2\n")
    assert trainer.code_fingerprint(changed)["sha256"] != first["sha256"]


def test_a_run_records_the_code_and_notes_a_change_on_resume(
        folders, splits, tmp_path, monkeypatch):
    chosen = plan("router", folders, splits, tmp_path / "run")
    paused = trainer.train(chosen, stop_after=1, log=quiet)
    original = paused["code"]
    assert original == trainer.code_fingerprint()
    assert "src/copilot/training/trainer.py" in original["files"]
    monkeypatch.setattr(trainer, "code_fingerprint", lambda: {"sha256": "other", "files": {}})
    resumed = trainer.train(chosen, resume=True, log=quiet)
    assert resumed["code"] == original
    assert resumed["resumed_with_other_code"] == [{"session": 2, "sha256": "other"}]


def test_resume_refuses_changed_settings(folders, splits, tmp_path):
    trainer.train(plan("router", folders, splits, tmp_path / "run"), stop_after=1, log=quiet)
    with pytest.raises(ConfigError, match="changed"):
        trainer.train(plan("router", folders, splits, tmp_path / "run", batch_size=2),
                      resume=True, log=quiet)


def test_an_existing_run_is_never_overwritten(folders, splits, tmp_path):
    chosen = plan("router", folders, splits, tmp_path / "run")
    trainer.train(chosen, log=quiet)
    with pytest.raises(ConfigError, match="already exists"):
        trainer.train(chosen, log=quiet)
    with pytest.raises(DataError, match="nothing to resume"):
        trainer.train(chosen, resume=True, log=quiet)


def test_a_failed_run_is_logged_and_resumable(folders, splits, tmp_path):
    tight = replace(PROJECT, ram_cap_gb=0.001)
    with pytest.raises(MemoryLimitError):
        trainer.train(plan("router", folders, splits, tmp_path / "run", project=tight),
                      log=quiet)
    record = json.loads((tmp_path / "run" / "run.json").read_text(encoding="utf-8"))
    assert record["status"] == "failed" and "MemoryLimitError" in record["error"]


def test_smoke_run_projects_time_and_keeps_no_weights(folders, splits, tmp_path):
    out = tmp_path / "run"
    record = trainer.train(plan("judge", folders, splits, out, smoke=SMALL), log=quiet)
    assert record["smoke"] and record["epochs_completed"] == 1
    assert record["rows"]["train"] == 8
    assert record["projection"]["train_rows"] == len(splits["judge"].train)
    assert record["projection"]["estimated_minutes"] >= 0
    assert record["checkpoint_files_removed"] and not list(out.glob("*/"))


def test_early_stop_is_recorded(folders, splits, tmp_path, monkeypatch):
    values = iter([1.0, 2.0, 3.0, 4.0])
    monkeypatch.setattr(tasks.ClassifierTask, "evaluate",
                        lambda self, rows: {"val_loss": next(values), "macro_f1": 0.0})
    record = trainer.train(plan("router", folders, splits, tmp_path / "run", epochs=4,
                                save_epochs=(4,), patience=2), log=quiet)
    assert record["epochs_completed"] == 3 and record["best_epoch"] == 1
    assert "no improvement" in record["stopped_early"]
    assert set(record["checkpoints"]) == {"best"}


# --- command line ---

@pytest.mark.parametrize("argv", [
    ["--role", "router", "--model", "nothing"],
    ["--role", "router", "--model", REGISTRY.active("judge").key],
    ["--role", "router", "--resume"],
    ["--role", "router", "--run-id", "../outside"],
])
def test_bad_command_lines_are_rejected(argv):
    with pytest.raises(SystemExit):
        run.main(argv)


def test_command_line_runs_a_smoke(folders, tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(run.model_files, "verify", lambda spec: folders["router"])
    monkeypatch.setattr(run, "load_smoke", lambda role: SMALL)
    monkeypatch.setattr(run, "load_role", lambda role: small(role))
    assert run.main(["--role", "router", "--smoke", "--out", str(tmp_path),
                     "--run-id", "check"]) == 0
    assert "full run estimate" in capsys.readouterr().out
    assert (tmp_path / REGISTRY.active("router").key / "check" / "run.json").is_file()


def test_command_line_reports_a_missing_model(monkeypatch, tmp_path, capsys):
    def missing(spec):
        raise ConfigError("model is not available")

    monkeypatch.setattr(run.model_files, "verify", missing)
    assert run.main(["--role", "router", "--out", str(tmp_path)]) == 1
    assert "not available" in capsys.readouterr().out
