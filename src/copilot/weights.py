"""Pack the trained V1 and V2 checkpoints for submission, and check them after unpacking.

    uv run python -m copilot.weights --out dist/copilot_weights.zip
    uv run python -m copilot.weights --check

The checkpoints are those named in config/test_eval.toml for the active models. Every weight
file is compared with the SHA-256 in its run log. Base models are not included: they download
at pinned revisions with `copilot.model_files`.
"""

import argparse
import json
import sys
import zipfile
from pathlib import Path

from copilot import paths
from copilot.config import read_toml
from copilot.domain.errors import DataError
from copilot.model_files import sha256
from copilot.registry import ROLES, load_registry

VERSIONS = ("v1", "v2")
LOGS = ("run.json", "history.csv", "loss.png")  # kept beside the checkpoint when present


def wanted(active: dict[str, str], checkpoints: dict) -> list[tuple[str, str, str, str]]:
    """(role, model, run ID, checkpoint) for every version of every role."""
    found = []
    for version in VERSIONS:
        for role in ROLES:
            run_id, _, checkpoint = checkpoints[version][role].partition("/")
            if not run_id or not checkpoint:
                raise DataError(f"{version} {role}: expected run/checkpoint")
            found.append((role, active[role], run_id, checkpoint))
    return found


def checked(runs: Path, chosen: list[tuple[str, str, str, str]]) -> list[Path]:
    """The files to pack. Raises if a file is absent or differs from its run log."""
    files = []
    for role, model, run_id, checkpoint in chosen:
        run = runs / model / run_id
        name = f"{role} {run_id}/{checkpoint}"
        try:
            log = json.loads((run / "run.json").read_text(encoding="utf-8"))
            recorded = log["checkpoints"][checkpoint]["files"]
        except (OSError, ValueError, KeyError) as exc:
            raise DataError(f"{name}: no usable run log ({type(exc).__name__})") from exc
        for file, record in sorted(recorded.items()):
            path = run / checkpoint / file
            if not path.is_file():
                raise DataError(f"{name}: {file} is missing")
            if sha256(path) != record["sha256"]:
                raise DataError(f"{name}: {file} differs from the run log")
            files.append(path)
        files += [run / log_file for log_file in LOGS if (run / log_file).is_file()]
    return files


def pack(files: list[Path], root: Path, out: Path) -> int:
    """Write the zip with paths relative to the project folder."""
    out.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(out, "x", zipfile.ZIP_STORED) as bundle:
        for path in files:
            bundle.write(path, path.relative_to(root).as_posix())
    return out.stat().st_size


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--out", type=Path, help="write the zip here (never overwritten)")
    action.add_argument("--check", action="store_true", help="verify the unpacked checkpoints")
    args = parser.parse_args(argv)
    try:
        registry = load_registry()
        chosen = wanted({role: registry.active(role).key for role in ROLES},
                        read_toml(paths.CONFIG_DIR / "test_eval.toml"))
        files = checked(paths.ARTIFACTS_DIR / "runs", chosen)
        if args.out:
            size = pack(files, paths.ROOT, args.out.resolve())
            print(f"{len(files)} files, {size / 1e9:.2f} GB: {args.out}")
            print(f"SHA-256 {sha256(args.out)}")
        else:
            print(f"{len(chosen)} checkpoints match their run logs")
    except (DataError, OSError, KeyError, ValueError) as exc:
        print(f"stopped: {exc}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
