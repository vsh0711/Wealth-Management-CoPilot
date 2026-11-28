import json
import subprocess
import sys

from copilot import paths, smoke


def test_linux_cpu_name_is_read_from_cpuinfo(tmp_path, monkeypatch):
    cpuinfo = tmp_path / "cpuinfo"
    cpuinfo.write_text("processor\t: 0\nmodel name\t: Test CPU @ 2.0GHz\n", encoding="utf-8")
    monkeypatch.setattr(smoke, "CPUINFO", cpuinfo)
    monkeypatch.setattr(smoke.sys, "platform", "linux")
    assert smoke.cpu_name() == "Test CPU @ 2.0GHz"


def test_cpu_name_falls_back_when_it_cannot_be_read(tmp_path, monkeypatch):
    monkeypatch.setattr(smoke, "CPUINFO", tmp_path / "absent")
    monkeypatch.setattr(smoke.sys, "platform", "linux")
    monkeypatch.setattr(smoke.platform, "processor", lambda: "")
    assert smoke.cpu_name() == "unknown"


def test_a_failing_check_does_not_hide_the_others():
    def broken():
        raise OSError("disk unplugged")

    results = smoke.run_checks((("bad", broken), ("good", lambda: "fine")))
    assert [r["ok"] for r in results] == [False, True]
    assert "disk unplugged" in results[0]["detail"]


def test_failure_gives_a_non_zero_exit(monkeypatch):
    monkeypatch.setattr(smoke, "run_checks", lambda: [{"check": "x", "ok": False, "detail": "no"}])
    assert smoke.main([]) == 1


def test_real_machine_passes_and_writes_report(tmp_path):
    out = tmp_path / "nested" / "env.json"
    # A new process, started elsewhere, as a user would run it.
    run = subprocess.run(
        [sys.executable, "-m", "copilot.smoke", "--out", str(out)],
        capture_output=True, text=True, cwd=tmp_path, timeout=120,
     encoding="utf-8")
    assert run.returncode == 0, run.stdout + run.stderr
    report = json.loads(out.read_text(encoding="utf-8"))
    assert [c["check"] for c in report["checks"]] == [name for name, _ in smoke.CHECKS]
    assert all(c["ok"] for c in report["checks"])
    assert b"\r\n" not in out.read_bytes()


def test_smoke_test_loads_no_model_and_opens_no_network():
    code = (
        "import socket, sys\n"
        "def blocked(*a, **k): raise AssertionError('network used')\n"
        "socket.socket.connect = blocked\n"
        "socket.create_connection = blocked\n"
        "from copilot import smoke\n"
        "sys.exit(smoke.main([]))\n"
    )
    run = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=120, encoding="utf-8")
    assert run.returncode == 0, run.stdout + run.stderr
    assert "from_pretrained" not in (paths.ROOT / "src/copilot/smoke.py").read_text(encoding="utf-8")
