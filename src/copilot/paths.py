"""Project locations, resolved from this file so the working directory does not matter."""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CONFIG_DIR = ROOT / "config"
SETTINGS_FILE = CONFIG_DIR / "settings.toml"
MODELS_FILE = CONFIG_DIR / "models.toml"
STARTER_PACK = ROOT / "starter_pack"
MODELS_DIR = ROOT / "models"
ARTIFACTS_DIR = ROOT / "artifacts"
EVAL_DIR = ROOT / "eval"
