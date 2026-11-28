"""Load config/agent.toml."""

from pathlib import Path

from copilot import paths
from copilot.config import ConfigError, read_toml

AGENT_FILE = paths.CONFIG_DIR / "agent.toml"
KINDS = ("trade_alert", "incident_ticket", "complaint_reply")


def load_agent_settings(path: Path = AGENT_FILE) -> dict:
    found = read_toml(path)
    if not 1 <= found.get("limits", {}).get("steps", 0) <= 6:
        raise ConfigError("the step limit must be between 1 and 6 (KN-023)")
    if found["limits"].get("read_retries") not in (0, 1, 2):
        raise ConfigError("read_retries must be 0, 1 or 2")
    for kind in KINDS:
        table = found.get("actions", {}).get(kind, {})
        if not {"words", "approval", "approver_fills"} <= table.keys():
            raise ConfigError(f"[actions.{kind}] needs words, approval and approver_fills")
    return found
