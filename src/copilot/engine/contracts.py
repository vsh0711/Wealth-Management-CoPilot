"""The request and response shapes (starter_pack/contracts) and the one model contract."""

import json
from dataclasses import asdict, dataclass, field

from copilot import paths
from copilot.domain.errors import DataError

CONTRACTS = paths.STARTER_PACK / "contracts"
TYPES = {"object": dict, "array": list, "string": str, "integer": int, "boolean": bool,
         "number": (int, float), "null": type(None)}
MAX_PROMPT_CHARACTERS = 4000


def violations(value, schema: dict, where: str = "$") -> list[str]:
    """Check the parts of JSON Schema that the supplied contracts use."""
    kinds = schema.get("type")
    if kinds is not None:
        kinds = kinds if isinstance(kinds, list) else [kinds]
        fits = any(isinstance(value, TYPES[k])
                   and not (k in ("integer", "number") and isinstance(value, bool))
                   for k in kinds)
        if not fits:
            return [f"{where}: must be {' or '.join(kinds)}"]
    found = []
    if "enum" in schema and value not in schema["enum"]:
        found.append(f"{where}: must be one of {schema['enum']}")
    if "minimum" in schema and isinstance(value, (int, float)) and value < schema["minimum"]:
        found.append(f"{where}: must be at least {schema['minimum']}")
    if isinstance(value, dict):
        found += [f"{where}: {name} is required" for name in schema.get("required", ())
                  if name not in value]
        for name, part in schema.get("properties", {}).items():
            if name in value:
                found += violations(value[name], part, f"{where}.{name}")
    if isinstance(value, list) and "items" in schema:
        for number, item in enumerate(value):
            found += violations(item, schema["items"], f"{where}[{number}]")
    return found


def load_schema(name: str) -> dict:
    return json.loads((CONTRACTS / f"{name}.schema.json").read_text(encoding="utf-8"))


@dataclass(frozen=True)
class Request:
    request_id: str
    user_prompt: str
    actor: dict
    max_total_tokens: int | None = None
    dry_run: bool = True

    @classmethod
    def parse(cls, body: dict) -> "Request":
        problems = violations(body, load_schema("query_request"))
        if problems:
            raise DataError("invalid request: " + "; ".join(problems))
        prompt = body["user_prompt"].strip()
        if not prompt or len(prompt) > MAX_PROMPT_CHARACTERS:
            raise DataError("invalid request: the prompt is empty or too long")
        return cls(body["request_id"], prompt, body["actor"], body.get("max_total_tokens"),
                   body.get("dry_run", True))


class Cancelled(Exception):
    """The person asking stopped the request."""


@dataclass(frozen=True)
class ModelCall:
    """What every model role reports, whichever model fills it."""

    role: str
    artifact_id: str
    output: dict
    latency_ms: float
    input_tokens: int | None
    output_tokens: int | None
    token_source: str = "actual"


@dataclass
class Trace:
    """Everything needed to inspect one decision afterwards."""

    request_id: str
    route: str = ""
    state: str = ""  # answered, clarify, abstain, refuse, draft, permission_denied, ...
    rationale: str = ""
    alternatives: list = field(default_factory=list)
    signals: dict = field(default_factory=dict)
    safety: dict = field(default_factory=dict)
    retrieval: list = field(default_factory=list)
    tools: list = field(default_factory=list)
    action: dict | None = None  # the agent's action, as in agent_action.schema.json
    models: list = field(default_factory=list)
    budget: dict = field(default_factory=dict)
    fallback: str | None = None
    errors: list = field(default_factory=list)
    cache_hit: bool = False
    latency_ms: float = 0.0

    watch = None  # told of each step as it starts; may raise Cancelled

    def step(self, name: str, detail: str = "") -> None:
        if self.watch is not None:
            self.watch(name, detail)

    def call(self, call: ModelCall) -> None:
        self.models.append(asdict(call))
