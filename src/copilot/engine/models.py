"""The three trained roles behind one contract. The engine never names a model."""

import json
import time
from pathlib import Path
from typing import Protocol

from copilot import model_files, paths
from copilot.config import ConfigError
from copilot.domain.errors import DataError
from copilot.engine.contracts import ModelCall
from copilot.engine.provider import Bounded, ProviderTimeout
from copilot.registry import load_registry
from copilot.router import metrics as common
from copilot.training import trainer


class RouterRole(Protocol):
    def classify(self, text: str) -> ModelCall:
        """output: {head: {"label": str, "confidence": float}}"""


class JudgeRole(Protocol):
    def judge(self, question: str, passages: list[str]) -> ModelCall:
        """output: {"labels": [str], "confidences": [float]}"""


class WriterRole(Protocol):
    def write(self, row: dict, max_new_tokens: int) -> ModelCall:
        """output: {"raw": str}"""

    def count(self, row: dict) -> int:
        """Tokens in the prompt this row would give."""


def artifact(role: str, run_checkpoint: str, runs_dir: Path = trainer.RUNS_DIR, spec=None):
    """The folder and ID of the served checkpoint, after checking its files."""
    spec = spec or load_registry().active(role)
    run_id, checkpoint = run_checkpoint.split("/")
    run_dir = runs_dir / spec.key / run_id
    try:
        record = json.loads((run_dir / "run.json").read_text(encoding="utf-8"))
        saved = record["checkpoints"][checkpoint]
    except (OSError, KeyError, ValueError) as exc:
        raise ConfigError(f"no {role} checkpoint {spec.key}/{run_checkpoint}") from exc
    for name, facts in saved["files"].items():
        file = run_dir / checkpoint / name
        if not file.is_file() or model_files.sha256(file) != facts["sha256"]:
            raise DataError(f"{file} is missing or differs from the run log")
    weights = max(saved["files"].items(), key=lambda f: f[1].get("bytes", 0)
                  if isinstance(f[1], dict) else 0)[1]["sha256"]
    return spec, run_dir / checkpoint, f"{spec.key}/{run_checkpoint}@{weights[:12]}"


def temperatures(file: str) -> dict:
    return json.loads((paths.ROOT / file).read_text(encoding="utf-8"))["calibration"]


def _timed(call):
    began = time.perf_counter()
    result = call()
    return result, round((time.perf_counter() - began) * 1000, 3)


class Router:
    def __init__(self, settings: dict):
        from copilot.router.models import Checkpoint

        _, folder, self.id = artifact("router", settings["artifacts"]["router"])
        self.model = Checkpoint(folder)
        self.temperature = {head: v["temperature"] for head, v in
                            temperatures(settings["artifacts"]["router_calibration"]).items()}
        self.bounded = Bounded(settings["provider"]["classifier_timeout_seconds"])

    def classify(self, text: str) -> ModelCall:
        logits, elapsed = _timed(lambda: self.bounded(lambda: self.model.logits([text])))
        output = {}
        for head, values in logits.items():
            shares = common.softmax(values, self.temperature.get(head, 1.0))[0]
            best = int(shares.argmax())
            output[head] = {"label": self.model.labels[head][best],
                            "confidence": round(float(shares[best]), 4)}
        tokens = len(self.model.tokenizer(self.model.prefix + text, truncation=True,
                                          max_length=self.model.max_length)["input_ids"])
        return ModelCall("router", self.id, output, elapsed, tokens, 0)


class Judge:
    def __init__(self, settings: dict):
        from copilot.judge.models import Checkpoint

        _, folder, self.id = artifact("judge", settings["artifacts"]["judge"])
        self.model = Checkpoint(folder)
        self.temperature = temperatures(
            settings["artifacts"]["judge_calibration"])["temperature"]
        self.bounded = Bounded(settings["provider"]["classifier_timeout_seconds"])

    def judge(self, question: str, passages: list[str]) -> ModelCall:
        pairs = [(question, p) for p in passages]
        logits, elapsed = _timed(lambda: self.bounded(lambda: self.model.logits(pairs)))
        shares = common.softmax(logits, self.temperature)
        best = shares.argmax(axis=1)
        tokens = sum(len(self.model.tokenizer(q, p, truncation=True,
                                              max_length=self.model.max_length)["input_ids"])
                     for q, p in pairs)
        output = {"labels": [self.model.labels[i] for i in best],
                  "confidences": [round(float(shares[n][i]), 4) for n, i in enumerate(best)]}
        return ModelCall("judge", self.id, output, elapsed, tokens, 0)


class WriterModel:
    def __init__(self, settings: dict, candidate=None):
        """`candidate` is another registry entry, for comparing it with the one in use."""
        from copilot.writer.generate import Writer

        spec, adapter, self.id = artifact("writer", settings["artifacts"]["writer"],
                                          spec=candidate)
        self.model = Writer(model_files.verify(spec), adapter)
        self.limit = settings["provider"]["timeout_seconds"]
        # Generation itself stops at the limit; it is not left running behind a timeout.
        self.model.model.generation_config.max_time = self.limit

    def count(self, row: dict) -> int:
        return len(self.model.prompt_ids(row))

    def write(self, row: dict, max_new_tokens: int) -> ModelCall:
        made = self.model.reply(row, max_new_tokens)
        if made["cut_off"] and made["ms"] >= self.limit * 1000:
            raise ProviderTimeout(f"generation passed {self.limit} seconds")
        return ModelCall("writer", self.id, {"raw": made["raw"], "cut_off": made["cut_off"]},
                         made["ms"], made["input_tokens"], made["output_tokens"])
