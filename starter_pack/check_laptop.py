"""Offline, standard-library CPU laptop readiness check. No package installation needed."""
from pathlib import Path
import os, sys, platform, shutil
print("Python:", sys.version.split()[0])
print("Platform:", platform.platform())
print("Logical CPU cores:", os.cpu_count())
print("Available disk GiB:", round(shutil.disk_usage(Path.cwd()).free / (1024**3), 2))
if sys.platform.startswith("linux"):
    try:
        with open("/proc/meminfo", "r") as fh:
            fields = {s.split(":",1)[0]: int(s.split(":",1)[1].strip().split()[0]) for s in fh if ":" in s}
        print("System RAM GiB:", round(fields["MemTotal"]/1024**2,2))
    except (OSError, KeyError, ValueError):
        print("System RAM GiB: unknown")
else:
    print("System RAM: check in OS settings (reference laptop >=8 GiB)")
print("No GPU or API key required. Actual training memory/time must be measured.")
