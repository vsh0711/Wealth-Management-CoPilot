"""Load the JSON fixtures, removing exact repeats and stopping on conflicts.

The newline-delimited event stream is not read here; streaming ingestion handles it.
"""

from dataclasses import dataclass
from pathlib import Path

from copilot import paths
from copilot.domain import records as r
from copilot.domain.errors import DataError, NotFoundError
from copilot.domain.parsing import read_json

# collection name: (file, JSON list key or None for a top-level list, record type, ID field)
SOURCES = {
    "plans": ("plans.json", "plans", r.Plan, "plan_id"),
    "personas": ("plans.json", "personas", r.Persona, "client_id"),
    "contributions": ("contributions.json", "events", r.Contribution, "event_id"),
    "pods": ("positions.json", "pods", r.Pod, "pod_id"),
    "positions": ("positions.json", "positions", r.Position, "position_id"),
    "strategies": ("strategies.json", "strategies", r.Strategy, "strategy_id"),
    "order_events": ("order_events.json", "events", r.OrderEvent, "exchange_event_id"),
    "incidents": ("incidents.json", "incidents", r.Incident, "incident_id"),
    "logs": ("service_logs.json", "logs", r.LogEntry, "log_id"),
    "complaints": ("complaints.json", "complaints", r.Complaint, "complaint_id"),
    "batch_queries": ("batch_queries_10.json", None, r.BatchQuery, "request_id"),
}


@dataclass(frozen=True)
class LoadReport:
    duplicates: dict[str, tuple[str, ...]]  # collection -> ID of each removed repeat
    unknown_fields: dict[str, tuple[str, ...]]  # collection -> fields that were ignored


@dataclass(frozen=True)
class Dataset:
    tables: dict[str, dict[str, object]]  # collection -> ID -> record, in file order
    report: LoadReport

    def all(self, collection: str) -> list:
        return list(self.tables[collection].values())

    def get(self, collection: str, record_id: str):
        try:
            return self.tables[collection][record_id]
        except KeyError:
            raise NotFoundError(f"no record {record_id!r} in {collection}") from None

    def tenant_of_client(self, client_id: str) -> str:
        return self.get("personas", client_id).authorized_tenant


def unique_rows(rows: list, record_type: type, id_field: str, where: str):
    """Parse rows; return records by ID, removed repeat IDs and unrecognised field names."""
    kept: dict[str, tuple[dict, object]] = {}
    repeats: list[str] = []
    unknown: set[str] = set()
    known = set(record_type.__dataclass_fields__)
    # These two source names are renamed so that the attribute states its unit.
    known |= {"day_pnl_pct", "quarter_return_pct"}

    for index, row in enumerate(rows):
        if not isinstance(row, dict):
            raise DataError(f"{where}[{index}] is not an object")
        try:
            record = record_type.parse(row)
        except DataError as exc:
            raise DataError(f"{where}[{index}]: {exc}") from exc
        unknown |= row.keys() - known
        key = getattr(record, id_field)
        if key not in kept:
            kept[key] = (row, record)
        elif kept[key][0] == row:
            repeats.append(key)
        else:
            raise DataError(f"{where}[{index}]: conflicting records share {id_field} {key!r}")

    return {k: record for k, (_, record) in kept.items()}, tuple(repeats), tuple(sorted(unknown))


def load_dataset(data_dir: Path = paths.STARTER_PACK / "data") -> Dataset:
    tables, duplicates, unknown_fields, cache = {}, {}, {}, {}
    for name, (filename, list_key, record_type, id_field) in SOURCES.items():
        if filename not in cache:
            cache[filename] = read_json(data_dir / filename)
        document = cache[filename]
        if list_key is not None:
            document = document.get(list_key) if isinstance(document, dict) else None
        if not isinstance(document, list):
            raise DataError(f"{filename}: expected a list for {name}")
        tables[name], repeats, unknown = unique_rows(document, record_type, id_field, filename)
        if repeats:
            duplicates[name] = repeats
        if unknown:
            unknown_fields[name] = unknown
    return Dataset(tables, LoadReport(duplicates, unknown_fields))
