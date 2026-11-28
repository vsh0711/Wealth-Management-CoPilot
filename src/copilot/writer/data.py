"""Writer validation rows with their key facts. The test split is never read."""

import json
from pathlib import Path

from copilot.datasets import build, heldout, train, writer_extra
from copilot.domain.errors import DataError


def _read(file: Path) -> list[dict]:
    return [json.loads(line) for line in file.read_text(encoding="utf-8").splitlines()]


def validation(heldout_dir: Path = heldout.HELDOUT_DIR) -> tuple[list[dict], dict[str, str]]:
    """The frozen rows plus the approved extra rows; refuses while the extras are a draft."""
    folder = heldout_dir / writer_extra.EXTRA_DIR.name
    manifest_file = folder / "manifest.json"
    manifest = json.loads(manifest_file.read_text(encoding="utf-8")) \
        if manifest_file.is_file() else {}
    if manifest.get("status") != "frozen":
        raise DataError("the extra writer rows are not frozen yet; approve and freeze them first")
    frozen = json.loads((heldout_dir / "manifest.json").read_text(encoding="utf-8"))
    base = heldout_dir / "writer_val.jsonl"
    extra = folder / writer_extra.OUTPUTS["val"]
    facts_file = folder / writer_extra.FACTS_OUTPUT
    hashes = {}
    for file, expected in ((base, frozen["files"]), (extra, manifest["files"]),
                           (facts_file, manifest["files"])):
        hashes[file.name] = build.digest(file)
        if hashes[file.name] != expected[file.name]["sha256"]:
            raise DataError(f"data differs from its manifest: {file.name}")
    facts = json.loads(facts_file.read_text(encoding="utf-8"))
    first = [dict(r, facts=facts[r["id"]], language=heldout.language_of(r["question"]))
             for r in _read(base)]
    return first + _read(extra), hashes


def training_answers(train_dir: Path = train.TRAIN_DIR) -> set[str]:
    return {" ".join(r["target"]["answer"].lower().split())
            for r in _read(train_dir / "writer_train.jsonl")}
