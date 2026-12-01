import json
from pathlib import Path

import pytest

from copilot import machine_report, paths


def test_report_holds_what_training_planning_needs():
    report = machine_report.collect("W1", seconds=0.1)
    assert {"cpu", "physical_cores", "logical_cores", "ram_total_gib", "disk_free_gib",
            "architecture", "plugged_in", "power_plan"} <= report["machine"].keys()
    assert report["speed"]["gflops"] > 0 and report["speed"]["threads"] <= 4
    assert set(report["tools"]) == {"python", "uv", "git"}
    assert report["tests"] is None and report["smoke"]


def test_report_names_no_user_folder():
    text = json.dumps(machine_report.collect("W1", seconds=0.1))
    assert str(Path.home()) not in text and str(paths.ROOT) not in text


def test_folders_are_scrubbed_in_either_slash_style():
    text = f"{paths.ROOT}/x and {Path.home().as_posix()}/y"
    assert machine_report.scrub(text) == "<project>/x and ~/y"


@pytest.mark.parametrize("label", ["", "../x", "a b", "x" * 21])
def test_unsafe_label_is_refused(label):
    with pytest.raises(ValueError):
        machine_report.collect(label)


def test_test_output_is_summarised():
    output = f"..F\nFAILED tests/a.py::t - {paths.ROOT} broke\n1 failed, 2 passed in 1s\n"
    result = machine_report.parse_tests(output, 1)
    assert result == {"passed": False, "summary": "1 failed, 2 passed in 1s",
                      "failed": ["FAILED tests/a.py::t - <project> broke"]}
    assert machine_report.parse_tests("", 0)["summary"] == "no output"


def test_missing_command_gives_none():
    assert machine_report.run_text(["definitely-not-a-command"]) is None


@pytest.mark.parametrize("flag, folder", [(True, "C:/Users/a/OneDrive/x"), (False, "C:/work/copilot")])
def test_onedrive_is_flagged(flag, folder):
    assert machine_report.folder_flags(Path(folder))["inside_onedrive"] is flag


def test_windows_script_is_plain_ascii_and_uses_the_locked_environment():
    script = (paths.ROOT / "windows" / "setup.ps1").read_bytes()
    assert script.isascii()  # Windows PowerShell 5 misreads UTF-8 without a marker
    assert b"uv sync --locked" in script and b"ExecutionPolicy" not in script
