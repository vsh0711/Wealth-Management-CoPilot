import csv
import io
import json

import pytest

from copilot import data_audit
from copilot.datasets import train


def rows():
    text = (train.TRAIN_DIR / data_audit.NAME).read_text(encoding="utf-8")
    return list(csv.DictReader(io.StringIO(text)))


def count(file):
    return sum(1 for _ in file.open(encoding="utf-8"))


def test_the_saved_table_is_up_to_date():
    assert data_audit.main(["--check"]) == 0


def test_rebuilding_the_table_changes_nothing():
    assert data_audit.text(data_audit.table()) == data_audit.text(rows())


@pytest.mark.parametrize("role", data_audit.ROLES)
def test_every_set_is_listed_with_its_version_and_size(role):
    listed = [r for r in rows() if r["source_id"].startswith(role)]
    training = {r["dataset_version"]: int(r["sample_count"])
                for r in listed if r["source_id"] == f"{role}_train"}
    manifest = json.loads((train.TRAIN_DIR / f"{role}_manifest.json").read_text(encoding="utf-8"))
    assert training == {
        "v1": count(train.TRAIN_DIR / "v1" / f"{role}_train.jsonl"),
        manifest["dataset_version"]: count(train.TRAIN_DIR / f"{role}_train.jsonl")}
    held = paths_for(role)
    for split in ("val", "test"):
        total = sum(int(r["sample_count"]) for r in listed
                    if r["source_id"] in (f"{role}_{split}", f"{role}_{split}_extra"))
        assert total == sum(count(f) for f in held[split])


def paths_for(role):
    folder = train.TRAIN_DIR.parent / "heldout"
    return {s: (folder / f"{role}_{s}.jsonl",
                folder / data_audit.EXTRA[role] / f"{role}_{s}_extra.jsonl")
            for s in ("val", "test")}
