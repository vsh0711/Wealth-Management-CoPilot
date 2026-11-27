import pytest

from copilot import paths
from copilot.config import ConfigError
from copilot.registry import ROLES, load_registry

SHIPPED = paths.MODELS_FILE.read_text(encoding="utf-8")


def load_edited(tmp_path, old, new):
    assert old in SHIPPED, f"test is out of date: {old!r} not in models.toml"
    file = tmp_path / "models.toml"
    file.write_text(SHIPPED.replace(old, new, 1), encoding="utf-8")
    return load_registry(file)


def test_shipped_registry_matches_option_a():
    registry = load_registry()
    assert registry.active("router").hf_id == "intfloat/multilingual-e5-small"
    assert registry.active("router").input_prefix == "query: "
    assert registry.active("judge").loader == "cross_encoder"
    assert registry.active("writer").loader == "causal_lm_lora"


def test_router_has_the_three_s6_candidates():
    keys = {spec.key for spec in load_registry().candidates("router")}
    assert keys == {"e5-small", "hing-bert", "bge-small"}


def test_three_distinct_active_models():
    registry = load_registry()
    assert len({registry.active(role).hf_id for role in ROLES}) == 3


def test_swapping_a_model_needs_only_a_config_change(tmp_path):
    registry = load_edited(tmp_path, 'router = "e5-small"', 'router = "hing-bert"')
    assert registry.active("router").hf_id == "l3cube-pune/hing-bert"
    assert registry.active("router").input_prefix == ""


def test_router_may_become_a_decoder(tmp_path):
    registry = load_edited(
        tmp_path,
        'loader = "encoder_classifier"\nlicence = "mit"\ninput_prefix',
        'loader = "causal_lm_lora"\nlicence = "mit"\ninput_prefix',
    )
    assert registry.active("router").loader == "causal_lm_lora"


@pytest.mark.parametrize(
    "old, new, message",
    [
        ('router = "e5-small"', 'router = "nothing"', "not defined"),
        ('router = "e5-small"', 'router = "smollm2-360m"', "registered for writer"),
        ('router = "e5-small"\n', "", "exactly these roles"),
        ('loader = "causal_lm_lora"', 'loader = "cross_encoder"', "generative"),
        ('loader = "cross_encoder"', 'loader = "magic"', "loader must be"),
        ('role = "judge"', 'role = "ranker"', "role must be"),
        ('licence = "mit"\n', "", "licence"),
        ('licence = "mit"', 'licence = ""', "non-empty"),
        ('licence = "mit"', 'licence = "mit"\nepochs = "3"', "epochs"),
        ("\n[active]\n", "\n[inactive]\n", r"\[active\]"),  # not the mention in the comment
    ],
)
def test_broken_registry_is_rejected(tmp_path, old, new, message):
    with pytest.raises(ConfigError, match=message):
        load_edited(tmp_path, old, new)


@pytest.mark.parametrize("method", ["active", "candidates"])
def test_unknown_role_is_rejected(method):
    with pytest.raises(ConfigError, match="unknown role"):
        getattr(load_registry(), method)("planner")


def test_source_code_never_names_a_model():
    registry = load_registry()
    names = [n for spec in registry.models.values() for n in (spec.key, spec.hf_id)]
    sources = list((paths.ROOT / "src").rglob("*.py"))
    assert sources
    for file in sources:
        text = file.read_text(encoding="utf-8").lower()
        assert not [n for n in names if n.lower() in text], file
