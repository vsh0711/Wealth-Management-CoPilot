"""Load config/runtime.toml; every table and key is required."""

from pathlib import Path

from copilot import paths
from copilot.config import ConfigError, read_toml

RUNTIME_FILE = paths.CONFIG_DIR / "runtime.toml"
# A refusal is never retried or answered by code.
CODE_ANSWERABLE = ("clarify", "abstain", "layout", "rejected")
RETRYABLE = ("clarify", "abstain", "layout")
WANTED = {
    "artifacts": ("router", "judge", "writer", "router_calibration", "judge_calibration"),
    "thresholds": ("risk", "ambiguous", "no_evidence_intent", "data_need", "language"),
    "retrieval": ("rounds", "top_k", "passages_to_writer", "adequate"),
    "answering": ("retry_on", "retry_passages"),
    "fixes": ("code_answer", "hold_back", "contradiction", "repetition", "addresses",
              "need_sufficient", "sure_passage", "word_cover"),
    "budget": ("input_tokens", "output_tokens", "writer_input_tokens"),
    "cache": ("entries",),
    "provider": ("retries", "wait_budget_seconds", "backoff_seconds",
                 "timeout_seconds", "classifier_timeout_seconds"),
    "templates": ("secret_request", "injection", "forbidden_action", "permission_denied",
                  "clarify_identifier", "clarify_general", "missing_input", "no_source",
                  "not_enough", "unknown_record", "writer_failed", "provider_failed",
                  "draft_mark", "draft_decided", "draft_preview", "clarify_one_draft", "code_answer", "holdback_table", "holdback_currency",
                  "holdback_live", "holdback_product", "holdback_acronym", "over_budget", "no_trigger", "no_evidence", "tool_failed",
                  "component_failed", "partly_denied", "cancelled"),
}


def load_runtime(path: Path = RUNTIME_FILE) -> dict:
    found = read_toml(path)
    for table, keys in WANTED.items():
        missing = [k for k in keys if k not in found.get(table, {})]
        if missing:
            raise ConfigError(f"{path.name}: [{table}] lacks {', '.join(missing)}")
    if not 1 <= found["retrieval"]["rounds"] <= 2:
        raise ConfigError("retrieval rounds must be 1 or 2")
    unknown = set(found["answering"]["retry_on"]) - set(RETRYABLE)
    if unknown or found["answering"]["retry_passages"] < 1:
        raise ConfigError(f"[answering] retry_on takes {', '.join(RETRYABLE)} and "
                          "retry_passages is at least 1")
    fixes = found["fixes"]
    if set(fixes["code_answer"]) - set(CODE_ANSWERABLE) or not all(
            isinstance(fixes[k], bool)
            for k in ("hold_back", "contradiction", "repetition", "addresses",
                      "need_sufficient")):
        raise ConfigError(f"[fixes] code_answer takes {', '.join(CODE_ANSWERABLE)}; the other "
                          "fixes are true or false")
    if not isinstance(found.get("rewrite"), dict):
        raise ConfigError(f"{path.name}: [rewrite] is missing")
    return found
