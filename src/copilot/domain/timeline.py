"""Incident timeline and latency breakdown from service logs."""

from collections.abc import Iterable
from dataclasses import dataclass
from decimal import Decimal

from copilot.domain.errors import NotFoundError
from copilot.domain.records import LogEntry


@dataclass(frozen=True)
class LatencyPart:
    event: str
    duration_ms: int
    share_percent: Decimal  # share of the logged work, unrounded


@dataclass(frozen=True)
class Timeline:
    incident_id: str
    entries: tuple[LogEntry, ...]  # oldest first
    logged_ms: int
    wall_clock_ms: int  # first to last timestamp
    unexplained_ms: int  # negative means logged durations overlap
    contributors: tuple[LatencyPart, ...]  # largest first


def build_timeline(incident_id: str, logs: Iterable[LogEntry]) -> Timeline:
    """Expects logs already de-duplicated by log ID (the loader does this)."""
    entries = tuple(sorted(
        (x for x in logs if x.incident_id == incident_id),
        key=lambda x: (x.time_utc, x.log_id),
    ))
    if not entries:
        raise NotFoundError(f"no logs for incident {incident_id!r}")

    totals: dict[str, int] = {}
    for x in entries:
        if x.duration_ms:
            totals[x.event] = totals.get(x.event, 0) + x.duration_ms
    logged = sum(totals.values())
    span = entries[-1].time_utc - entries[0].time_utc
    wall = span.days * 86_400_000 + span.seconds * 1000 + span.microseconds // 1000
    parts = tuple(
        LatencyPart(event, ms, Decimal(ms) * 100 / logged)
        for event, ms in sorted(totals.items(), key=lambda item: (-item[1], item[0]))
    )
    return Timeline(incident_id, entries, logged, wall, wall - logged, parts)
