"""Model registry: maps each role to a swappable model definition."""

from dataclasses import dataclass
from pathlib import Path

from copilot import paths
from copilot.config import ConfigError, read_toml

ROLES = ("router", "judge", "writer")
LOADERS = ("encoder_classifier", "cross_encoder", "causal_lm_lora")
# The writer has to generate text. Router and judge may use any loader.
GENERATIVE_LOADERS = ("causal_lm_lora",)

REQUIRED_FIELDS = ("role", "hf_id", "loader", "licence")
OPTIONAL_FIELDS = ("input_prefix",)


@dataclass(frozen=True)
class ModelSpec:
    key: str
    role: str
    hf_id: str
    loader: str
    licence: str
    input_prefix: str = ""


@dataclass(frozen=True)
class Registry:
    models: dict[str, ModelSpec]
    selected: dict[str, str]

    def active(self, role: str) -> ModelSpec:
        if role not in self.selected:
            raise ConfigError(f"unknown role: {role}")
        return self.models[self.selected[role]]

    def candidates(self, role: str) -> list[ModelSpec]:
        if role not in ROLES:
            raise ConfigError(f"unknown role: {role}")
        return [spec for spec in self.models.values() if spec.role == role]


def _parse_model(key: str, raw: object) -> ModelSpec:
    if not isinstance(raw, dict):
        raise ConfigError(f"model {key}: must be a table")
    missing = set(REQUIRED_FIELDS) - raw.keys()
    unknown = raw.keys() - set(REQUIRED_FIELDS) - set(OPTIONAL_FIELDS)
    if missing or unknown:
        raise ConfigError(f"model {key}: missing {sorted(missing)}, unknown {sorted(unknown)}")
    for name, value in raw.items():
        if not isinstance(value, str) or (name in REQUIRED_FIELDS and not value.strip()):
            raise ConfigError(f"model {key}: {name} must be a non-empty string")
    if raw["role"] not in ROLES:
        raise ConfigError(f"model {key}: role must be one of {ROLES}")
    if raw["loader"] not in LOADERS:
        raise ConfigError(f"model {key}: loader must be one of {LOADERS}")
    if raw["role"] == "writer" and raw["loader"] not in GENERATIVE_LOADERS:
        raise ConfigError(f"model {key}: the writer needs a generative loader")
    return ModelSpec(key=key, **raw)


def load_registry(path: Path = paths.MODELS_FILE) -> Registry:
    raw = read_toml(path)
    active, models = raw.get("active"), raw.get("models")
    if not isinstance(active, dict) or not isinstance(models, dict):
        raise ConfigError("registry needs an [active] table and [models.*] tables")

    specs = {key: _parse_model(key, value) for key, value in models.items()}

    if set(active) != set(ROLES):
        raise ConfigError(f"[active] must name exactly these roles: {ROLES}")
    for role, key in active.items():
        if not isinstance(key, str) or key not in specs:
            raise ConfigError(f"active {role} model is not defined: {key}")
        if specs[key].role != role:
            raise ConfigError(f"active {role} model {key} is registered for {specs[key].role}")

    # Three separate artifacts are required, so roles may share a base but not an entry.
    if len(set(active.values())) != len(ROLES):
        raise ConfigError("each role needs its own registry entry")

    return Registry(models=specs, selected=dict(active))
