"""Write data/train/01_data_audit.csv from the files as they are now.

    uv run python -m copilot.data_audit            # rewrite the table
    uv run python -m copilot.data_audit --check    # fail if it is out of date

The training-set builders write their own rows; this adds what they leave out (the approved
extra validation and test rows, and the V1 training sets) and states each version correctly.
"""

import argparse
import csv
import io
import json
import sys
from pathlib import Path

from copilot import paths
from copilot.datasets import build, heldout, train
from copilot.domain.errors import DataError

ROLES = ("router", "judge", "writer")
LABELS = {"router": "intent", "judge": "label", "writer": "status"}
EXTRA = {"router": "extra", "judge": "extra_judge", "writer": "extra_writer"}
NAME = "01_data_audit.csv"
TESTS = "exact, 5-word run, 60% overlap; meaning similarity"


def _read(file: Path) -> list[dict]:
    with open(file, newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def _json(file: Path):
    return json.loads(file.read_text(encoding="utf-8"))


def _texts(role: str, rows: list[dict]) -> list[dict]:
    """Each row's input as one text, to count repeats."""
    if role == "router":
        return rows
    if role == "judge":
        return [dict(r, text=f"{r['question']} {r['passage']}") for r in rows]
    return [dict(r, text=json.dumps([r["question"], r["evidence"]], ensure_ascii=False))
            for r in rows]


def extra_rows(role: str, heldout_dir: Path) -> list[dict]:
    folder = heldout_dir / EXTRA[role]
    manifest, report = _json(folder / "manifest.json"), _json(folder / "leakage_report.json")
    if manifest["status"] != "frozen" or not report["meaning_checked"]:
        raise DataError(f"the extra {role} rows are not frozen and fully checked")
    found = []
    for split in heldout.SPLITS:
        file = folder / f"{role}_{split}_extra.jsonl"
        if build.digest(file) != manifest["files"][file.name]["sha256"]:
            raise DataError(f"data differs from its manifest: {file.name}")
        rows = _texts(role, [json.loads(l)
                             for l in file.read_text(encoding="utf-8").splitlines()])
        found.append(train.audit_row(
            "heldout-extra-frozen", f"{role}_{split}_extra", rows, LABELS[role],
            "scenario families" if role == "router" else "document families", TESTS,
            "added after the first frozen rows; drafted by the coding assistant"))
    return found


def table(train_dir: Path = train.TRAIN_DIR,
          heldout_dir: Path = heldout.HELDOUT_DIR) -> list[dict]:
    current = {r["source_id"]: r for r in _read(train_dir / NAME)}
    earlier = {r["source_id"]: r for r in _read(train_dir / "v1" / NAME)}
    found = []
    for role in ROLES:
        for split in heldout.SPLITS:
            found.append(current[f"{role}_{split}"])
        found += extra_rows(role, heldout_dir)
        name = f"{role}_train"
        version = _json(train_dir / f"{role}_manifest.json")["dataset_version"]
        if version != "v1":
            found.append(dict(earlier[name], dataset_version="v1"))
        found.append(dict(current[name], dataset_version=version))
    return found


def text(rows: list[dict]) -> str:
    out = io.StringIO()
    writer = csv.DictWriter(out, fieldnames=train.AUDIT_COLUMNS, lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return out.getvalue()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args(argv)
    file = train.TRAIN_DIR / NAME
    try:
        # The current training rows appear after any V1 rows, so a reread keeps them.
        wanted = text(table())
    except (DataError, OSError, KeyError) as exc:
        print(f"stopped: {exc}")
        return 1
    if args.check:
        same = file.read_text(encoding="utf-8") == wanted
        print("up to date" if same else "OUT OF DATE")
        return 0 if same else 1
    build.write(file, wanted)
    print(f"wrote {file.relative_to(paths.ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
