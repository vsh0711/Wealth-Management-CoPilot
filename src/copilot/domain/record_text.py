"""How a record is written as evidence. Training evidence and runtime evidence share it."""

from dataclasses import fields


def describe_record(record) -> str:
    parts = []
    for field in fields(record):
        value = getattr(record, field.name)
        if hasattr(value, "isoformat"):
            value = value.isoformat()
        elif isinstance(value, tuple):
            value = ", ".join(value)
        parts.append(f"{field.name}={'missing' if value is None else value}")
    return "; ".join(parts)
