"""Packing the trained checkpoints."""

import hashlib
import json
import zipfile

import pytest

from copilot import weights
from copilot.domain.errors import DataError
from copilot.registry import ROLES


def make_runs(root):
    runs = root / "artifacts" / "runs"
    checkpoints = {v: {r: f"{v}/epoch-1" for r in ROLES} for v in weights.VERSIONS}
    active = {r: f"model-{r}" for r in ROLES}
    for version in weights.VERSIONS:
        for role in ROLES:
            folder = runs / active[role] / version
            (folder / "epoch-1").mkdir(parents=True)
            data = f"{role} {version}".encode()
            (folder / "epoch-1" / "model.safetensors").write_bytes(data)
            record = {"sha256": hashlib.sha256(data).hexdigest()}
            (folder / "run.json").write_text(json.dumps(
                {"checkpoints": {"epoch-1": {"files": {"model.safetensors": record}}}}))
            (folder / "history.csv").write_text("epoch\n1\n")
    return runs, weights.wanted(active, checkpoints)


def test_packs_both_versions_of_every_role_with_relative_paths(tmp_path):
    runs, chosen = make_runs(tmp_path)
    assert len(chosen) == 2 * len(ROLES)
    out = tmp_path / "dist" / "w.zip"
    weights.pack(weights.checked(runs, chosen), tmp_path, out)
    with zipfile.ZipFile(out) as bundle:
        names = bundle.namelist()
    assert len(names) == 3 * len(chosen)
    assert all(n.startswith("artifacts/runs/") for n in names)


def test_a_changed_or_missing_weight_file_stops_the_pack(tmp_path):
    runs, chosen = make_runs(tmp_path)
    file = runs / chosen[0][1] / "v1" / "epoch-1" / "model.safetensors"
    file.write_bytes(b"altered")
    with pytest.raises(DataError, match="differs"):
        weights.checked(runs, chosen)
    file.unlink()
    with pytest.raises(DataError, match="missing"):
        weights.checked(runs, chosen)


def test_an_existing_zip_is_not_overwritten(tmp_path):
    runs, chosen = make_runs(tmp_path)
    out = tmp_path / "w.zip"
    out.write_bytes(b"kept")
    with pytest.raises(FileExistsError):
        weights.pack(weights.checked(runs, chosen), tmp_path, out)
    assert out.read_bytes() == b"kept"
