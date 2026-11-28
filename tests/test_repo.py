import shutil
import subprocess

import pytest

from copilot import paths

pytestmark = pytest.mark.skipif(
    shutil.which("git") is None or not (paths.ROOT / ".git").exists(),
    reason="needs a Git checkout",
)


def attributes(path):
    out = subprocess.run(
        ["git", "check-attr", "text", "eol", "--", path],
        cwd=paths.ROOT, capture_output=True, text=True, check=True,
        encoding="utf-8").stdout
    return {line.split(": ")[1]: line.split(": ")[2] for line in out.splitlines()}


def ignored(path):
    return subprocess.run(
        ["git", "check-ignore", "-q", "--no-index", path], cwd=paths.ROOT
    ).returncode == 0


def test_project_files_use_lf():
    assert attributes("src/copilot/config.py")["eol"] == "lf"


def test_starter_pack_is_stored_byte_for_byte():
    assert attributes("starter_pack/evaluation/candidate_use_cases.csv")["text"] == "unset"


@pytest.mark.parametrize(
    "path",
    [
        ".venv/x", "models/a.json", "artifacts/run/a.json", "adapter.safetensors", ".env",
        "reports/env.json", "AI_Engineer_Assignment.docx", "PinSec_STUDY_GUIDE.html",
    ],
)
def test_file_is_kept_out_of_git(path):
    assert ignored(path)


@pytest.mark.parametrize(
    "path", ["uv.lock", "config/models.toml", "starter_pack/corpus/kn-001_goal_calculation_policy.md"]
)
def test_file_is_tracked(path):
    assert not ignored(path)
