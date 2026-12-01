"""Make one zip of the project to carry to another machine by USB.

    uv run python -m copilot.pack_usb --out /Volumes/<usb>/copilot.zip [--models]

Leaves out the environment, caches, generated files, Git history and the assignment
documents. `--models` includes the downloaded model files.
"""

import argparse
import sys
import zipfile
from pathlib import Path

from copilot import paths

# Folder names skipped wherever they appear.
SKIP_ANYWHERE = {".venv", ".git", "__pycache__", ".pytest_cache", ".cache", ".claude",
                 "node_modules"}
# Skipped only at the top of the project.
SKIP_AT_ROOT = {"reports", "artifacts", "models", "AI_Engineer_Assignment.docx",
                "PinSec_STUDY_GUIDE.html", ".env"}
SKIP_NAMES = {".DS_Store", ".env"}
PREFIX = "copilot"


def included(relative: Path, include_models: bool) -> bool:
    parts = relative.parts
    skip_root = SKIP_AT_ROOT - ({"models"} if include_models else set())
    if parts[0] in skip_root or SKIP_ANYWHERE & set(parts) or relative.name in SKIP_NAMES:
        return False
    if relative.suffix.lower() == ".zip":  # never pack other archives
        return False
    return not (parts[0] == "plan" and relative.name.startswith("_"))


def pack(out: Path, include_models: bool = False, root: Path = paths.ROOT) -> list[str]:
    out = out.resolve()
    files = [f for f in sorted(root.rglob("*"))
             if f.is_file() and not f.is_symlink() and f.resolve() != out
             and included(f.relative_to(root), include_models)]
    out.parent.mkdir(parents=True, exist_ok=True)
    names = []
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as archive:
        for file in files:
            name = f"{PREFIX}/{file.relative_to(root).as_posix()}"
            # Model weights do not compress; storing them saves time.
            method = zipfile.ZIP_STORED if file.suffix == ".safetensors" else None
            archive.write(file, name, compress_type=method)
            names.append(name)
    return names


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", type=Path, required=True, help="zip file to create")
    parser.add_argument("--models", action="store_true", help="include models/")
    args = parser.parse_args(argv)
    if args.out.exists():
        parser.error(f"{args.out} already exists; choose a new name")
    names = pack(args.out, args.models)
    print(f"{len(names)} files, {args.out.stat().st_size / 1e6:.0f} MB -> {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
