"""The untrained base scorer (V0) and a trained judge checkpoint."""

import json
from pathlib import Path

import numpy
import torch

from copilot.config import ConfigError
from copilot.training.tasks import CPU_DTYPE, ClassifierModel


def _tokens(tokenizer, pairs: list[tuple[str, str]], max_length: int, prefix: str = ""):
    return tokenizer([prefix + q for q, _ in pairs], [p for _, p in pairs], padding=True,
                     truncation=True, max_length=max_length, return_tensors="pt")


class Relevance:
    """The base model as published: one relevance score for a question and a passage."""

    def __init__(self, folder: Path, max_length: int):
        from transformers import AutoModelForSequenceClassification, AutoTokenizer

        self.max_length = max_length
        self.tokenizer = AutoTokenizer.from_pretrained(folder, local_files_only=True)
        self.model = AutoModelForSequenceClassification.from_pretrained(
            folder, local_files_only=True, dtype=CPU_DTYPE).eval()
        if self.model.config.num_labels != 1:
            raise ConfigError(f"{folder} does not give a single relevance score")

    def score(self, pairs: list[tuple[str, str]]) -> numpy.ndarray:
        batch = _tokens(self.tokenizer, pairs, self.max_length)
        with torch.inference_mode():
            return self.model(**batch).logits[:, 0].numpy()


class Checkpoint:
    """A trained judge as saved by the trainer."""

    def __init__(self, folder: Path):
        from safetensors.torch import load_file
        from transformers import AutoModel, AutoTokenizer

        try:
            saved = json.loads((folder / "labels.json").read_text(encoding="utf-8"))
        except OSError as exc:
            raise ConfigError(f"no judge checkpoint in {folder}") from exc
        self.labels, self.prefix = saved["heads"]["label"], saved["input_prefix"]
        self.max_length = saved["max_length"]
        self.tokenizer = AutoTokenizer.from_pretrained(folder, local_files_only=True)
        backbone = AutoModel.from_pretrained(folder, local_files_only=True, dtype=CPU_DTYPE)
        self.model = ClassifierModel(backbone, saved["heads"], saved["pooling"])
        self.model.heads.load_state_dict(load_file(folder / "heads.safetensors"))
        self.model.eval()

    def logits(self, pairs: list[tuple[str, str]]) -> numpy.ndarray:
        batch = _tokens(self.tokenizer, pairs, self.max_length, self.prefix)
        with torch.inference_mode():
            return self.model(**batch)["label"].numpy()
