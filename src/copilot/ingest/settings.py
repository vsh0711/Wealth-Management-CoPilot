"""Load config/io.toml; every key is required and positive."""

from pathlib import Path

from copilot import paths
from copilot.config import ConfigError, read_toml

IO_FILE = paths.CONFIG_DIR / "io.toml"
WANTED = {"stream": ("batch_size", "max_line_bytes"), "index": ("batch_size",),
          "runner": ("concurrency", "item_timeout_seconds", "total_timeout_seconds", "retries",
                     "backoff_seconds"),
          "scale": ("seed", "documents", "index_batches", "events", "stream_batches",
                    "concurrency", "fetches", "delay_ms", "bad_documents", "changed_share",
                    "queries", "batch_repeats")}


def load_io_settings(path: Path = IO_FILE) -> dict:
    found = read_toml(path)
    for table, keys in WANTED.items():
        for key in keys:
            value = found.get(table, {}).get(key)
            values = value if isinstance(value, list) else [value]
            low = 0 if key == "retries" else 1e-9
            if not values or any(not isinstance(v, (int, float)) or v < low for v in values):
                raise ConfigError(f"{path.name}: [{table}] {key} must be a positive number")
    return found
