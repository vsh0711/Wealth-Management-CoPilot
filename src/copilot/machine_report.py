"""Collect what is needed to plan training on a machine, and check that the project runs there.

    uv run python -m copilot.machine_report --label W1 --tests

Writes reports/machine_<label>.json. It records no user name, computer name or folder path.
"""

import argparse
import json
import os
import platform
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

from copilot import model_files, paths, smoke
from copilot.config import load_settings
from copilot.registry import EMBEDDER_ROLE, load_registry

LABEL = re.compile(r"[A-Za-z0-9_-]{1,20}")
MATRIX = 1024
SECONDS = 3.0


def run_text(command: list[str], timeout: float = 20) -> str | None:
    """The command's output, or None if it is missing or fails."""
    try:
        done = subprocess.run(command, capture_output=True, text=True, errors="replace",
                              timeout=timeout)
    except (OSError, subprocess.SubprocessError):
        return None
    return done.stdout.strip() if done.returncode == 0 else None


def scrub(text: str) -> str:
    """Remove the project and home folders, in either slash style."""
    for folder, name in ((paths.ROOT, "<project>"), (Path.home(), "~")):
        for form in (str(folder), folder.as_posix(), str(folder).replace("\\", "\\\\")):
            text = text.replace(form, name)
    return text


def windows_registry(key: str, value: str):
    if sys.platform != "win32":
        return None
    import winreg

    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, key) as handle:
            return winreg.QueryValueEx(handle, value)[0]
    except OSError:
        return None


def machine() -> dict:
    import psutil

    name = windows_registry(r"HARDWARE\DESCRIPTION\System\CentralProcessor\0",
                            "ProcessorNameString")
    memory = psutil.virtual_memory()
    battery = psutil.sensors_battery()
    scheme = None
    if sys.platform == "win32":
        found = re.search(r"\(([^)]*)\)", run_text(["powercfg", "/getactivescheme"]) or "")
        scheme = found.group(1) if found else None
    long_paths = windows_registry(r"SYSTEM\CurrentControlSet\Control\FileSystem",
                                  "LongPathsEnabled")
    return {
        "system": platform.system(), "release": platform.release(),
        "version": platform.version(), "architecture": platform.machine(),
        "cpu": (name or smoke.cpu_name()).strip(),
        "physical_cores": psutil.cpu_count(logical=False), "logical_cores": os.cpu_count(),
        "ram_total_gib": round(memory.total / 1024**3, 1),
        "ram_free_gib": round(memory.available / 1024**3, 1),
        "disk_free_gib": round(shutil.disk_usage(paths.ROOT).free / 1024**3, 1),
        "plugged_in": None if battery is None else battery.power_plugged,
        "power_plan": scheme,
        "long_paths_enabled": None if long_paths is None else bool(long_paths),
    }


def tools() -> dict:
    return {"python": platform.python_version(), "uv": run_text(["uv", "--version"]),
            "git": run_text(["git", "--version"])}


def folder_flags(root: Path = paths.ROOT) -> dict:
    text = str(root)
    return {"inside_onedrive": "onedrive" in text.lower(), "path_length": len(text),
            "path_is_ascii": text.isascii()}


def compute_speed(seconds: float = SECONDS) -> dict:
    """Matrix multiplication speed at the capped thread count, as a rough training guide."""
    from copilot.runtime import cap_threads

    threads = cap_threads(load_settings().threads)
    import torch

    a, b = torch.rand(MATRIX, MATRIX), torch.rand(MATRIX, MATRIX)
    a @ b  # warm up
    count, started = 0, time.perf_counter()
    while time.perf_counter() - started < seconds:
        a @ b
        count += 1
    elapsed = time.perf_counter() - started
    return {"torch": torch.__version__, "threads": threads,
            "gflops": round(2 * MATRIX**3 * count / elapsed / 1e9, 1)}


def model_status() -> dict:
    status = {}
    for spec in load_registry().candidates(EMBEDDER_ROLE):
        try:
            model_files.verify(spec)
            status[spec.key] = "present and verified"
        except Exception as exc:  # report any problem as text
            status[spec.key] = scrub(str(exc))
    return status


def parse_tests(output: str, returncode: int) -> dict:
    lines = [l for l in output.splitlines() if l.strip()]
    return {
        "passed": returncode == 0,
        "summary": scrub(lines[-1]) if lines else "no output",
        "failed": [scrub(l)[:300] for l in lines if l.startswith(("FAILED ", "ERROR "))],
    }


def run_tests() -> dict:
    try:
        done = subprocess.run(
            [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider"], cwd=paths.ROOT,
            capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=900,
            env={**os.environ, "PYTHONUTF8": "1"})
    except subprocess.TimeoutExpired:
        return {"passed": False, "summary": "tests exceeded 15 minutes", "failed": []}
    return parse_tests(done.stdout, done.returncode)


def collect(label: str, tests: bool = False, seconds: float = SECONDS) -> dict:
    if not LABEL.fullmatch(label):
        raise ValueError("label must be 1 to 20 letters, digits, - or _")
    checks = smoke.run_checks()
    return {
        "label": label, "machine": machine(), "tools": tools(), "folder": folder_flags(),
        "smoke": [{**c, "detail": scrub(c["detail"])} for c in checks],
        "speed": compute_speed(seconds), "models": model_status(),
        "tests": run_tests() if tests else None,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--label", required=True, help="a short name such as W1 or W2")
    parser.add_argument("--tests", action="store_true", help="also run the test suite")
    args = parser.parse_args(argv)
    try:
        report = collect(args.label, args.tests)
    except ValueError as exc:
        parser.error(str(exc))
    out = paths.ROOT / "reports" / f"machine_{args.label}.json"
    out.parent.mkdir(exist_ok=True)
    out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8", newline="\n")

    ok = all(c["ok"] for c in report["smoke"]) and (not args.tests or report["tests"]["passed"])
    failed = [c["check"] for c in report["smoke"] if not c["ok"]]
    print(f"CPU: {report['machine']['cpu']}")
    print(f"RAM: {report['machine']['ram_total_gib']} GiB, "
          f"free disk: {report['machine']['disk_free_gib']} GiB")
    print(f"Speed: {report['speed']['gflops']} GFLOPs at {report['speed']['threads']} threads")
    print(f"Smoke test: {'passed' if not failed else 'FAILED ' + ', '.join(failed)}")
    if args.tests:
        print(f"Tests: {report['tests']['summary']}")
    print(f"Report written to reports/{out.name}. Send this file back.")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
