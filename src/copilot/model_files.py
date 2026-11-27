"""Download pinned model files once, and verify them before use.

    uv run python -m copilot.model_files --role embedder

Files go to models/<registry key>/ with their SHA-256 hashes in manifest.json.
Copy that folder by USB to another machine; nothing else needs the network.
"""

import argparse
import hashlib
import json
import sys
from pathlib import Path

from copilot import paths
from copilot.config import ConfigError
from copilot.registry import EMBEDDER_ROLE, ModelSpec, load_registry

WANTED = (
    "config.json", "model.safetensors", "tokenizer.json", "tokenizer_config.json",
    "special_tokens_map.json", "vocab.txt", "sentencepiece.bpe.model",
)
REQUIRED = ("config.json", "model.safetensors", "tokenizer.json")


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def folder_for(spec: ModelSpec, root: Path = paths.MODELS_DIR) -> Path:
    return root / spec.key


def write_manifest(spec: ModelSpec, folder: Path) -> dict:
    absent = [n for n in REQUIRED if not (folder / n).is_file()]
    if absent:
        raise ConfigError(f"{spec.key}: download is missing {absent}")
    files = {n: sha256(folder / n) for n in WANTED if (folder / n).is_file()}
    manifest = {"hf_id": spec.hf_id, "revision": spec.revision,
                "licence": spec.licence, "sha256": files}
    (folder / "manifest.json").write_text(
        json.dumps(manifest, indent=2) + "\n", encoding="utf-8", newline="\n")
    return manifest


def verify(spec: ModelSpec, root: Path = paths.MODELS_DIR) -> Path:
    """Return the model folder if its files match the manifest and the pinned revision."""
    folder = folder_for(spec, root)
    try:
        manifest = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ConfigError(
            f"model {spec.key} is not available in {folder}; "
            f"run: uv run python -m copilot.model_files --role {spec.role}") from exc
    if (manifest.get("hf_id"), manifest.get("revision")) != (spec.hf_id, spec.revision):
        raise ConfigError(f"model {spec.key}: files are from a different model or revision")
    hashes = manifest.get("sha256", {})
    if not set(REQUIRED) <= hashes.keys():
        raise ConfigError(f"model {spec.key}: manifest is incomplete")
    for name, expected in hashes.items():
        if not (folder / name).is_file() or sha256(folder / name) != expected:
            raise ConfigError(f"model {spec.key}: {name} is missing or has changed")
    return folder


def download(spec: ModelSpec, root: Path = paths.MODELS_DIR) -> Path:
    from huggingface_hub import snapshot_download

    if not spec.revision:
        raise ConfigError(f"model {spec.key} has no pinned revision")
    folder = folder_for(spec, root)
    snapshot_download(spec.hf_id, revision=spec.revision, local_dir=folder,
                      allow_patterns=list(WANTED))
    write_manifest(spec, folder)
    return folder


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--role", required=True, choices=[EMBEDDER_ROLE])
    args = parser.parse_args(argv)
    for spec in load_registry().candidates(args.role):
        folder = download(spec)
        size = sum(f.stat().st_size for f in folder.glob("*") if f.is_file()) / 1e6
        print(f"{spec.key}: {spec.hf_id}@{spec.revision[:10]} -> {folder} ({size:.0f} MB)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
