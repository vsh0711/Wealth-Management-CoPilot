import json
import subprocess
import sys
from datetime import date

import numpy
import pytest

from copilot import model_files, paths
from copilot.config import ConfigError
from copilot.registry import load_registry
from copilot.retrieval.embed import TransformerEmbedder, with_prefix
from copilot.retrieval.language import detect, load_words
from copilot.retrieval.settings import load_retrieval_settings

REGISTRY = load_registry()
DEFAULT, HINGLISH = REGISTRY.embedder("default"), REGISTRY.embedder("hinglish")
WORDS = load_words()


@pytest.mark.parametrize("text, hinglish", [
    ("paisa kab tak milega", True),
    ("FND-17 kyun nahi hai list mein?", True),
    ("निकासी की समय सीमा क्या है", True),
    ("What is the redemption cutoff?", False),
    ("Show me the plan to the team", False),
    ("The KA region report", False),          # one listed word is not enough
    ("ka ka ka", False),                      # repeats count once
    ("Explain ST-07 and KE-12 results", False),
    ("", False),
])
def test_language_detection(text, hinglish):
    assert detect(text, WORDS, 2).hinglish is hinglish


def test_everyday_english_words_are_not_listed():
    assert not WORDS & {"to", "me", "the", "is", "din", "hum", "a", "do", "so", "in", "us"}


def test_embedder_slots():
    assert (DEFAULT.key, HINGLISH.key) == ("minilm-embed", "e5-embed")
    assert (DEFAULT.licence, HINGLISH.licence) == ("apache-2.0", "mit")


def test_prefixes_follow_the_registry():
    assert with_prefix(HINGLISH, ["x"], "query") == ["query: x"]
    assert with_prefix(HINGLISH, ["x"], "passage") == ["passage: x"]
    assert with_prefix(DEFAULT, ["x"], "query") == with_prefix(DEFAULT, ["x"], "passage") == ["x"]
    with pytest.raises(ValueError):
        with_prefix(DEFAULT, ["x"], "document")


@pytest.mark.parametrize("old, new, message", [
    ('default = "minilm-embed"', 'default = "e5-small"', "defined embedder"),
    ('hinglish = "e5-embed"\n', "", "exactly these slots"),
    ('revision = "1110a243fdf4706b3f48f1d95db1a4f5529b4d41"', 'revision = "main"', "pinned"),
    ('loader = "mean_pool_embedder"', 'loader = "cross_encoder"', "embedders only"),
    ('loader = "cross_encoder"', 'loader = "mean_pool_embedder"', "embedders only"),
    ('judge = "msmarco-minilm"', 'judge = "minilm-embed"', "registered for embedder"),
])
def test_bad_embedder_config(tmp_path, old, new, message):
    text = paths.MODELS_FILE.read_text(encoding="utf-8")
    assert old in text
    file = tmp_path / "models.toml"
    file.write_text(text.replace(old, new, 1), encoding="utf-8")
    with pytest.raises(ConfigError, match=message):
        load_registry(file)


def fake_download(tmp_path):
    folder = model_files.folder_for(DEFAULT, tmp_path)
    folder.mkdir()
    for name in model_files.REQUIRED:
        (folder / name).write_text(name, encoding="utf-8")
    model_files.write_manifest(DEFAULT, folder)
    return folder


def test_unchanged_files_verify(tmp_path):
    folder = fake_download(tmp_path)
    assert model_files.verify(DEFAULT, tmp_path) == folder


@pytest.mark.parametrize("damage, message", [
    (lambda f: (f / "model.safetensors").write_text("tampered", encoding="utf-8"), "changed"),
    (lambda f: (f / "config.json").unlink(), "missing or has changed"),
    (lambda f: (f / "manifest.json").unlink(), "not available"),
    (lambda f: (f / "manifest.json").write_text(json.dumps(
        {"hf_id": DEFAULT.hf_id, "revision": "0" * 40, "sha256": {}}), encoding="utf-8"), "different model or revision"),
    (lambda f: (f / "manifest.json").write_text(json.dumps(
        {"hf_id": DEFAULT.hf_id, "revision": DEFAULT.revision, "sha256": {}}), encoding="utf-8"), "incomplete"),
])
def test_damaged_files_are_refused(tmp_path, damage, message):
    damage(fake_download(tmp_path))
    with pytest.raises(ConfigError, match=message):
        model_files.verify(DEFAULT, tmp_path)


def test_incomplete_download_is_refused(tmp_path):
    with pytest.raises(ConfigError, match="missing"):
        model_files.write_manifest(DEFAULT, tmp_path)


def test_embedder_loads_nothing_until_used(tmp_path):
    embedder = TransformerEmbedder(DEFAULT, models_dir=tmp_path)
    assert not embedder.loaded
    with pytest.raises(ConfigError, match="not available"):
        embedder.encode(["x"], "query")


def test_fusion_constant_may_be_zero(tmp_path):
    text = (paths.CONFIG_DIR / "retrieval.toml").read_text(encoding="utf-8")
    line = next(l for l in text.splitlines() if l.startswith("rrf_k"))
    file = tmp_path / "retrieval.toml"
    file.write_text(text.replace(line, "rrf_k = 0"), encoding="utf-8")
    assert load_retrieval_settings(file).rrf_k == 0
    file.write_text(text.replace(line, "rrf_k = -1"), encoding="utf-8")
    with pytest.raises(ConfigError, match="rrf_k"):
        load_retrieval_settings(file)


@pytest.mark.parametrize("key", ["sentences_per_chunk", "top_k"])
def test_retrieval_settings_are_validated(tmp_path, key):
    text = (paths.CONFIG_DIR / "retrieval.toml").read_text(encoding="utf-8")
    line = next(l for l in text.splitlines() if l.startswith(key))
    file = tmp_path / "retrieval.toml"
    file.write_text(text.replace(line, f"{key} = 0"), encoding="utf-8")
    with pytest.raises(ConfigError, match=key):
        load_retrieval_settings(file)


# --- tests that use the real downloaded models ---

have_models = all((model_files.folder_for(s) / "manifest.json").is_file() for s in (DEFAULT, HINGLISH))
real = pytest.mark.skipif(not have_models, reason="embedding models are not downloaded")


@real
@pytest.mark.parametrize("spec", [DEFAULT, HINGLISH], ids=lambda s: s.key)
def test_real_embedder_output(spec):
    embedder = TransformerEmbedder(spec)
    texts = ["Redemption requests have a daily cutoff time.",
             "When is the last time to ask for a withdrawal today?",
             "Database failover pauses writers first."]
    vectors = embedder.encode(texts, "passage")
    assert vectors.shape == (3, 384) and vectors.dtype == numpy.float32
    assert numpy.allclose(numpy.linalg.norm(vectors, axis=1), 1, atol=1e-5)
    assert vectors[0] @ vectors[1] > vectors[0] @ vectors[2]
    # Padding next to longer texts must not change a vector.
    alone = embedder.encode(texts[:1], "passage")[0]
    assert numpy.allclose(alone, vectors[0], atol=1e-5)
    assert embedder.encode([], "query").shape == (0, 384)


@real
def test_real_models_run_without_network():
    code = (
        "import socket\n"
        "def blocked(*a, **k): raise AssertionError('network used')\n"
        "socket.socket.connect = blocked; socket.create_connection = blocked\n"
        "from copilot.registry import load_registry\n"
        "from copilot.retrieval.embed import TransformerEmbedder\n"
        "r = load_registry()\n"
        "for slot in ('default', 'hinglish'):\n"
        "    TransformerEmbedder(r.embedder(slot)).encode(['hello'], 'query')\n")
    run = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=180, encoding="utf-8")
    assert run.returncode == 0, run.stderr[-2000:]


def test_configured_routing_sends_hinglish_to_the_second_embedder():
    """The agreed design; see eval/retrieval_decision.json before changing it."""
    configured = load_retrieval_settings().hinglish_min_words
    assert configured == 2
    assert detect("paisa kab tak milega", WORDS, configured).hinglish
