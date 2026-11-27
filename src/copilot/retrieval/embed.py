"""Frozen sentence embedders: mean pooling over tokens, then length normalisation."""

from collections.abc import Sequence
from typing import Protocol

import numpy

from copilot import model_files, paths
from copilot.registry import ModelSpec

KINDS = ("query", "passage")


class Embedder(Protocol):
    key: str
    revision: str

    def encode(self, texts: Sequence[str], kind: str) -> numpy.ndarray:
        """Return one unit-length row per text."""


def with_prefix(spec: ModelSpec, texts: Sequence[str], kind: str) -> list[str]:
    if kind not in KINDS:
        raise ValueError(f"kind must be one of {KINDS}")
    prefix = spec.input_prefix if kind == "query" else spec.passage_prefix
    return [prefix + t for t in texts]


class TransformerEmbedder:
    """Loads its model on first use, from verified local files only."""

    def __init__(self, spec: ModelSpec, max_tokens: int = 256, batch_size: int = 16,
                 models_dir=paths.MODELS_DIR):
        self.spec, self.key, self.revision = spec, spec.key, spec.revision
        self.max_tokens, self.batch_size, self.models_dir = max_tokens, batch_size, models_dir
        self._loaded = None

    @property
    def loaded(self) -> bool:
        return self._loaded is not None

    def load(self):
        if self._loaded is None:
            from transformers import AutoModel, AutoTokenizer

            folder = model_files.verify(self.spec, self.models_dir)
            tokenizer = AutoTokenizer.from_pretrained(folder, local_files_only=True)
            model = AutoModel.from_pretrained(folder, local_files_only=True,
                                              dtype="float32").eval()
            self._loaded = tokenizer, model
        return self._loaded

    def encode(self, texts: Sequence[str], kind: str) -> numpy.ndarray:
        import torch

        prepared = with_prefix(self.spec, texts, kind)
        tokenizer, model = self.load()
        if not prepared:
            return numpy.zeros((0, model.config.hidden_size), dtype=numpy.float32)
        rows = []
        with torch.inference_mode():
            for start in range(0, len(prepared), self.batch_size):
                batch = tokenizer(prepared[start:start + self.batch_size], padding=True,
                                  truncation=True, max_length=self.max_tokens,
                                  return_tensors="pt")
                hidden = model(**batch).last_hidden_state
                mask = batch["attention_mask"].unsqueeze(-1).to(hidden.dtype)
                pooled = (hidden * mask).sum(1) / mask.sum(1).clamp(min=1e-9)
                rows.append(torch.nn.functional.normalize(pooled, dim=1).numpy())
        return numpy.concatenate(rows).astype(numpy.float32)
