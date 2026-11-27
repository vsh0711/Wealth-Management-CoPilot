"""Load and validate runtime settings."""

import tomllib
from dataclasses import dataclass, fields
from datetime import date, datetime
from pathlib import Path

from copilot import paths

# Ceilings taken from the assignment's reference laptop.
MAX_THREADS = 4
MAX_RAM_CAP_GB = 6.0
MAX_DISK_BUDGET_GB = 10.0


class ConfigError(ValueError):
    """A configuration file is missing, malformed or breaks a limit."""


@dataclass(frozen=True)
class Settings:
    reference_date: date
    threads: int
    ram_cap_gb: float
    disk_budget_gb: float
    seed: int
    hosted_provider: str


def read_toml(path: Path) -> dict:
    try:
        with open(path, "rb") as handle:
            return tomllib.load(handle)
    except FileNotFoundError as exc:
        raise ConfigError(f"config file not found: {path}") from exc
    except (tomllib.TOMLDecodeError, UnicodeDecodeError) as exc:
        raise ConfigError(f"invalid TOML in {path}: {exc}") from exc


def _is_int(value: object) -> bool:
    # bool is a subclass of int, so reject it explicitly.
    return isinstance(value, int) and not isinstance(value, bool)


def _is_number(value: object) -> bool:
    return _is_int(value) or isinstance(value, float)


def load_settings(path: Path = paths.SETTINGS_FILE, reference_date: date | None = None) -> Settings:
    """Read settings; `reference_date` overrides the file for historical questions."""
    raw = read_toml(path)

    expected = {f.name for f in fields(Settings)}
    missing, unknown = expected - raw.keys(), raw.keys() - expected
    if missing or unknown:
        raise ConfigError(f"missing keys {sorted(missing)}, unknown keys {sorted(unknown)}")

    if reference_date is not None:
        raw["reference_date"] = reference_date
    when = raw["reference_date"]
    if not isinstance(when, date) or isinstance(when, datetime):
        raise ConfigError("reference_date must be a plain date such as 2026-11-27")

    threads = raw["threads"]
    if not _is_int(threads) or not 1 <= threads <= MAX_THREADS:
        raise ConfigError(f"threads must be an integer from 1 to {MAX_THREADS}")

    for key, ceiling in (("ram_cap_gb", MAX_RAM_CAP_GB), ("disk_budget_gb", MAX_DISK_BUDGET_GB)):
        # The comparison also rejects nan and inf.
        if not _is_number(raw[key]) or not 0 < raw[key] <= ceiling:
            raise ConfigError(f"{key} must be above 0 and at most {ceiling}")
        raw[key] = float(raw[key])

    if not _is_int(raw["seed"]) or not 0 <= raw["seed"] < 2**32:
        raise ConfigError("seed must be an integer from 0 to 2^32 - 1")

    if raw["hosted_provider"] != "none":
        raise ConfigError('hosted_provider must be "none": this build is local-only')

    return Settings(**raw)
