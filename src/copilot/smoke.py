"""Environment smoke test. Loads no model and needs no network.

    uv run python -m copilot.smoke [--out reports/env.json]
"""

import argparse
import json
import os
import platform
import shutil
import sqlite3
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path

from copilot import paths
from copilot.config import load_settings
from copilot.registry import ROLES, load_registry

MIN_CORES = 4
# An "8 GB" laptop reports slightly less than 8 GiB when firmware reserves memory.
MIN_RAM_GIB = 7.5
CORPUS_DOCUMENTS = 30


def check_python() -> str:
    if sys.version_info[:2] != (3, 12):
        raise RuntimeError(f"need Python 3.12, found {platform.python_version()}")
    return platform.python_version()


def check_config() -> str:
    s = load_settings()
    return f"reference_date={s.reference_date} threads={s.threads} seed={s.seed}"


def check_registry() -> str:
    registry = load_registry()
    return ", ".join(f"{role}={registry.active(role).key}" for role in ROLES)


def check_starter_pack() -> str:
    found = len(list((paths.STARTER_PACK / "corpus").glob("*.md")))
    if found != CORPUS_DOCUMENTS:
        raise RuntimeError(f"expected {CORPUS_DOCUMENTS} corpus files, found {found}")
    return f"{found} corpus files"


def check_fts5() -> str:
    db = sqlite3.connect(":memory:")
    try:
        db.execute("CREATE VIRTUAL TABLE t USING fts5(body)")
        db.executemany("INSERT INTO t(body) VALUES (?)", [("ERR-429 retry",), ("other text",)])
        rows = db.execute(
            "SELECT body FROM t WHERE t MATCH ? ORDER BY bm25(t)", ('"ERR-429"',)
        ).fetchall()
    finally:
        db.close()
    if rows != [("ERR-429 retry",)]:
        raise RuntimeError(f"unexpected FTS5 result: {rows}")
    return f"SQLite {sqlite3.sqlite_version}"


def check_cores() -> str:
    cores = os.cpu_count() or 0
    if cores < MIN_CORES:
        raise RuntimeError(f"need {MIN_CORES} cores, found {cores}")
    return f"{cores} logical cores"


def check_ram() -> str:
    import psutil

    total = psutil.virtual_memory().total / 1024**3
    if total < MIN_RAM_GIB:
        raise RuntimeError(f"need about 8 GiB RAM, found {total:.1f}")
    return f"{total:.1f} GiB total"


def check_disk() -> str:
    needed = load_settings().disk_budget_gb
    free = shutil.disk_usage(paths.ROOT).free / 1024**3
    if free < needed:
        raise RuntimeError(f"need {needed} GiB free, found {free:.1f}")
    return f"{free:.1f} GiB free"


def check_torch() -> str:
    from copilot.runtime import cap_threads, set_seed

    settings = load_settings()
    applied = cap_threads(settings.threads)
    set_seed(settings.seed)

    import torch

    result = (torch.ones(2, 2) @ torch.ones(2, 2)).sum().item()
    if result != 8.0:
        raise RuntimeError(f"torch arithmetic returned {result}")
    if torch.get_num_threads() != applied:
        raise RuntimeError(f"thread cap not applied: {torch.get_num_threads()}")
    return f"torch {torch.__version__}, {applied} threads"


def check_libraries() -> str:
    import peft
    import transformers

    return f"transformers {transformers.__version__}, peft {peft.__version__}"


# Order matters: the thread cap in check_torch must run before the libraries load.
CHECKS: tuple[tuple[str, Callable[[], str]], ...] = (
    ("python", check_python),
    ("config", check_config),
    ("registry", check_registry),
    ("starter_pack", check_starter_pack),
    ("sqlite_fts5", check_fts5),
    ("cpu", check_cores),
    ("ram", check_ram),
    ("disk", check_disk),
    ("torch", check_torch),
    ("libraries", check_libraries),
)


CPUINFO = Path("/proc/cpuinfo")


def _linux_cpu() -> str:
    for line in CPUINFO.read_text(encoding="utf-8", errors="replace").splitlines():
        key, _, value = line.partition(":")
        if key.strip() == "model name":
            return value.strip()
    return ""


def _windows_cpu() -> str:
    import winreg

    key = r"HARDWARE\DESCRIPTION\System\CentralProcessor\0"
    with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, key) as handle:
        return str(winreg.QueryValueEx(handle, "ProcessorNameString")[0]).strip()


def _mac_cpu() -> str:
    return subprocess.run(["sysctl", "-n", "machdep.cpu.brand_string"],
                          capture_output=True, text=True, check=True, timeout=5).stdout.strip()


def cpu_name() -> str:
    """The processor's marketing name, falling back to what Python reports."""
    readers = {"darwin": _mac_cpu, "linux": _linux_cpu, "win32": _windows_cpu}
    reader = readers.get(sys.platform)
    if reader:
        try:
            name = reader()
            if name:
                return name
        except (OSError, subprocess.SubprocessError):
            pass
    return platform.processor() or "unknown"


def run_checks(checks=CHECKS) -> list[dict]:
    """Run every check; one failure never hides the others."""
    results = []
    for name, check in checks:
        try:
            results.append({"check": name, "ok": True, "detail": check()})
        except Exception as exc:  # report any failure as a failed check
            results.append({"check": name, "ok": False, "detail": f"{type(exc).__name__}: {exc}"})
    return results


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", type=Path, help="also write the report as JSON")
    args = parser.parse_args(argv)

    report = {"cpu": cpu_name(), "platform": platform.platform(), "checks": run_checks()}
    print(f"CPU: {report['cpu']}\nPlatform: {report['platform']}")
    for r in report["checks"]:
        print(f"[{'PASS' if r['ok'] else 'FAIL'}] {r['check']:<13} {r['detail']}")

    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8", newline="\n")

    failed = sum(not r["ok"] for r in report["checks"])
    print("Smoke test passed." if not failed else f"Smoke test FAILED: {failed} check(s).")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
