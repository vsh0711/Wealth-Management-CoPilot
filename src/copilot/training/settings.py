"""Load and validate training settings."""

from dataclasses import dataclass, fields, replace
from pathlib import Path

from copilot import paths
from copilot.config import ConfigError, read_toml
from copilot.registry import ROLES

TRAINING_FILE = paths.CONFIG_DIR / "training.toml"


@dataclass(frozen=True)
class Lora:
    rank: int
    alpha: int
    dropout: float
    target_modules: tuple[str, ...]


@dataclass(frozen=True)
class RoleSettings:
    epochs: int
    save_epochs: tuple[int, ...]
    batch_size: int
    accumulate: int
    learning_rate: float
    head_learning_rate: float
    weight_decay: float
    warmup_share: float
    max_length: int
    patience: int
    lora: Lora | None = None


@dataclass(frozen=True)
class Smoke:
    train_rows: int
    validation_rows: int
    epochs: int


def _whole(table: dict, key: str, minimum: int) -> int:
    value = table.get(key)
    if not isinstance(value, int) or isinstance(value, bool) or value < minimum:
        raise ConfigError(f"{key} must be a whole number of at least {minimum}")
    return value


def _number(table: dict, key: str, low: float, high: float, above: bool = False) -> float:
    value = table.get(key)
    ok = isinstance(value, (int, float)) and not isinstance(value, bool)
    if not ok or not (low < value <= high if above else low <= value <= high):
        raise ConfigError(f"{key} must be between {low} and {high}")
    return float(value)


def load_role(role: str, path: Path = TRAINING_FILE) -> RoleSettings:
    if role not in ROLES:
        raise ConfigError(f"unknown role: {role}")
    table = read_toml(path).get(role)
    if not isinstance(table, dict):
        raise ConfigError(f"no [{role}] training settings")
    expected = {f.name for f in fields(RoleSettings)} - {"lora"}
    given = set(table) - {"lora"}
    if given != expected:
        raise ConfigError(f"[{role}] missing {sorted(expected - given)}, "
                          f"unknown {sorted(given - expected)}")
    epochs = _whole(table, "epochs", 1)
    saves = table["save_epochs"]
    if (not isinstance(saves, list) or not saves or saves != sorted(set(saves))
            or not all(isinstance(s, int) and 1 <= s <= epochs for s in saves)):
        raise ConfigError(f"save_epochs must be increasing epochs between 1 and {epochs}")
    lora = None
    if "lora" in table:
        raw = table["lora"]
        targets = raw.get("target_modules")
        if set(raw) != {"rank", "alpha", "dropout", "target_modules"} or not targets \
                or not all(isinstance(t, str) for t in targets):
            raise ConfigError("[lora] needs rank, alpha, dropout and target_modules")
        lora = Lora(_whole(raw, "rank", 1), _whole(raw, "alpha", 1),
                    _number(raw, "dropout", 0, 0.9), tuple(targets))
    return RoleSettings(
        epochs, tuple(saves), _whole(table, "batch_size", 1), _whole(table, "accumulate", 1),
        _number(table, "learning_rate", 0, 1, above=True),
        _number(table, "head_learning_rate", 0, 1, above=True),
        _number(table, "weight_decay", 0, 1), _number(table, "warmup_share", 0, 0.9),
        _whole(table, "max_length", 8), _whole(table, "patience", 0), lora)


def for_comparison(role: str, settings: RoleSettings, path: Path = TRAINING_FILE) -> RoleSettings:
    """The same settings with the comparison epoch budget, saved once at its end."""
    table = read_toml(path).get("compare")
    if not isinstance(table, dict) or f"{role}_epochs" not in table:
        raise ConfigError(f"no comparison budget for {role}")
    epochs = _whole(table, f"{role}_epochs", 1)
    return replace(settings, epochs=epochs, save_epochs=(epochs,))


def load_smoke(role: str, path: Path = TRAINING_FILE) -> Smoke:
    table = read_toml(path).get("smoke")
    if not isinstance(table, dict) or role not in table:
        raise ConfigError(f"no smoke settings for {role}")
    return Smoke(_whole(table, role, 1), _whole(table, "validation_rows", 1),
                 _whole(table, "epochs", 1))
