"""Model registry: maps each role to a swappable model definition."""

import re
from dataclasses import dataclass
from pathlib import Path

from copilot import paths
from copilot.config import ConfigError, read_toml

ROLES = ("router", "judge", "writer")  # the three trained models
EMBEDDER_ROLE = "embedder"  # frozen models used by retrieval only
EMBEDDER_SLOTS = ("default", "hinglish")
EMBEDDER_LOADER = "mean_pool_embedder"
LOADERS = ("encoder_classifier", "cross_encoder", "causal_lm_lora", EMBEDDER_LOADER)
# The writer has to generate text. Router and judge may use any loader.
GENERATIVE_LOADERS = ("causal_lm_lora",)

REQUIRED_FIELDS = ("role", "hf_id", "loader", "licence")
OPTIONAL_FIELDS = ("input_prefix", "passage_prefix", "revision")


@dataclass(frozen=True)
class ModelSpec:
    key: str
    role: str
    hf_id: str
    loader: str
    licence: str
    input_prefix: str = ""  # for embedders, the query prefix
    passage_prefix: str = ""
    revision: str = ""


@dataclass(frozen=True)
class Registry:
    models: dict[str, ModelSpec]
    selected: dict[str, str]
    embedders: dict[str, str]

    def active(self, role: str) -> ModelSpec:
        if role not in self.selected:
            raise ConfigError(f"unknown role: {role}")
        return self.models[self.selected[role]]

    def embedder(self, slot: str) -> ModelSpec:
        if slot not in self.embedders:
            raise ConfigError(f"unknown embedder slot: {slot}")
        return self.models[self.embedders[slot]]

    def candidates(self, role: str) -> list[ModelSpec]:
        if role not in (*ROLES, EMBEDDER_ROLE):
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
    if raw["role"] not in (*ROLES, EMBEDDER_ROLE):
        raise ConfigError(f"model {key}: role must be one of {(*ROLES, EMBEDDER_ROLE)}")
    if raw["loader"] not in LOADERS:
        raise ConfigError(f"model {key}: loader must be one of {LOADERS}")
    if raw["role"] == "writer" and raw["loader"] not in GENERATIVE_LOADERS:
        raise ConfigError(f"model {key}: the writer needs a generative loader")
    if (raw["role"] == EMBEDDER_ROLE) != (raw["loader"] == EMBEDDER_LOADER):
        raise ConfigError(f"model {key}: {EMBEDDER_LOADER} is for embedders only, and required for them")
    revision = raw.get("revision", "")
    if raw["role"] == EMBEDDER_ROLE and not re.fullmatch(r"[0-9a-f]{40}", revision):
        raise ConfigError(f"model {key}: an embedder needs a pinned 40-character revision")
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

    embedders = raw.get("embedders")
    if not isinstance(embedders, dict) or set(embedders) != set(EMBEDDER_SLOTS):
        raise ConfigError(f"[embedders] must name exactly these slots: {EMBEDDER_SLOTS}")
    for slot, key in embedders.items():
        if not isinstance(key, str) or key not in specs or specs[key].role != EMBEDDER_ROLE:
            raise ConfigError(f"embedder slot {slot} must name a defined embedder: {key}")

    return Registry(models=specs, selected=dict(active), embedders=dict(embedders))
