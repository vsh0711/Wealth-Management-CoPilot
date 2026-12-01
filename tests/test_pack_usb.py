import zipfile

import pytest

from copilot import pack_usb


@pytest.fixture
def project(tmp_path):
    root = tmp_path / "p"
    for name in ["src/a.py", "uv.lock", "windows/setup.ps1", "eval/q.json", "src/models/keep.py",
                 ".venv/x", ".git/config", "src/__pycache__/a.pyc", "reports/r.json",
                 "artifacts/index/db", "models/m/model.safetensors", ".env", ".DS_Store",
                 "AI_Engineer_Assignment.docx", "PinSec_STUDY_GUIDE.html", "plan/_draft.html",
                 "plan/plan.html", "windows.zip", "src/old.ZIP"]:
        (root / name).parent.mkdir(parents=True, exist_ok=True)
        (root / name).write_text("x", encoding="utf-8")
    return root


KEPT = {"copilot/src/a.py", "copilot/uv.lock", "copilot/windows/setup.ps1",
        "copilot/eval/q.json", "copilot/src/models/keep.py", "copilot/plan/plan.html"}


def test_usb_zip_holds_only_what_the_other_machine_needs(project, tmp_path):
    out = tmp_path / "c.zip"
    names = pack_usb.pack(out, root=project)
    assert set(names) == KEPT == set(zipfile.ZipFile(out).namelist())


def test_models_are_included_on_request(project, tmp_path):
    names = pack_usb.pack(tmp_path / "c.zip", include_models=True, root=project)
    assert set(names) == KEPT | {"copilot/models/m/model.safetensors"}


def test_zip_inside_the_project_does_not_contain_itself(project):
    assert "copilot/self.zip" not in pack_usb.pack(project / "self.zip", root=project)


def test_existing_zip_is_not_overwritten(tmp_path):
    out = tmp_path / "c.zip"
    out.write_text("keep", encoding="utf-8")
    with pytest.raises(SystemExit):
        pack_usb.main(["--out", str(out)])
    assert out.read_text(encoding="utf-8") == "keep"
