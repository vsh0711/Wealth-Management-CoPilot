"""Strict JSON reading and field validation. Numbers are always Decimal or int."""

import json
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path

from copilot.domain.errors import DataError


def _reject_constant(name: str):
    raise DataError(f"non-finite number in JSON: {name}")


def _reject_repeated_keys(pairs: list[tuple[str, object]]) -> dict:
    result = dict(pairs)
    if len(result) != len(pairs):
        raise DataError(f"repeated key in JSON object: {[k for k, _ in pairs]}")
    return result


def read_json(path: Path) -> object:
    try:
        text = path.read_text(encoding="utf-8")
        return json.loads(
            text,
            parse_float=Decimal,
            parse_constant=_reject_constant,
            object_pairs_hook=_reject_repeated_keys,
        )
    except FileNotFoundError as exc:
        raise DataError(f"data file not found: {path}") from exc
    except (json.JSONDecodeError, UnicodeDecodeError) as exc:
        raise DataError(f"malformed JSON in {path.name}: {exc}") from exc


def text(row: dict, name: str) -> str:
    value = row.get(name)
    if not isinstance(value, str) or not value.strip():
        raise DataError(f"{name} must be a non-empty string, got {value!r}")
    return value


def optional_text(row: dict, name: str) -> str | None:
    return None if row.get(name) is None else text(row, name)


def number(row: dict, name: str, minimum: Decimal | int | None = None) -> Decimal:
    value = row.get(name)
    # bool is a subclass of int, so reject it explicitly.
    if isinstance(value, bool) or not isinstance(value, (int, Decimal)):
        raise DataError(f"{name} must be a number, got {value!r}")
    value = Decimal(value)
    if not value.is_finite() or (minimum is not None and value < minimum):
        raise DataError(f"{name} out of range: {value}")
    return value


def optional_number(row: dict, name: str) -> Decimal | None:
    return None if row.get(name) is None else number(row, name)


def positive(row: dict, name: str) -> Decimal:
    value = number(row, name)
    if value <= 0:
        raise DataError(f"{name} must be above zero, got {value}")
    return value


def whole(row: dict, name: str, minimum: int) -> int:
    value = row.get(name)
    if isinstance(value, bool) or not isinstance(value, int) or value < minimum:
        raise DataError(f"{name} must be a whole number of at least {minimum}, got {value!r}")
    return value


def boolean(row: dict, name: str) -> bool:
    value = row.get(name)
    if not isinstance(value, bool):
        raise DataError(f"{name} must be true or false, got {value!r}")
    return value


def text_list(row: dict, name: str) -> tuple[str, ...]:
    value = row.get(name)
    if not isinstance(value, list) or not all(isinstance(v, str) and v for v in value):
        raise DataError(f"{name} must be a list of non-empty strings, got {value!r}")
    return tuple(value)


def utc_time(row: dict, name: str) -> datetime:
    raw = text(row, name)
    try:
        when = datetime.fromisoformat(raw)
    except ValueError as exc:
        raise DataError(f"{name} is not an ISO timestamp: {raw!r}") from exc
    if when.tzinfo is None:
        raise DataError(f"{name} has no time zone: {raw!r}")
    return when.astimezone(timezone.utc)
