"""The two kinds of router that can be scored: the untrained base (V0) and a checkpoint."""

import json
from pathlib import Path

import numpy
import torch

from copilot.config import ConfigError
from copilot.registry import ModelSpec
from copilot.training.tasks import CPU_DTYPE, POOLING, ClassifierModel, pool


def _encoder(folder: Path):
    from transformers import AutoModel, AutoTokenizer

    tokenizer = AutoTokenizer.from_pretrained(folder, local_files_only=True)
    backbone = AutoModel.from_pretrained(folder, local_files_only=True, dtype=CPU_DTYPE)
    return tokenizer, backbone.eval()


class Checkpoint:
    """A trained router as saved by the trainer."""

    def __init__(self, folder: Path):
        from safetensors.torch import load_file

        try:
            saved = json.loads((folder / "labels.json").read_text(encoding="utf-8"))
        except OSError as exc:
            raise ConfigError(f"no router checkpoint in {folder}") from exc
        self.labels, self.prefix = saved["heads"], saved["input_prefix"]
        self.max_length = saved["max_length"]
        self.tokenizer, backbone = _encoder(folder)
        self.model = ClassifierModel(backbone, self.labels, saved["pooling"])
        self.model.heads.load_state_dict(load_file(folder / "heads.safetensors"))
        self.model.eval()

    def logits(self, texts: list[str]) -> dict[str, numpy.ndarray]:
        batch = self.tokenizer([self.prefix + t for t in texts], padding=True, truncation=True,
                               max_length=self.max_length, return_tensors="pt")
        with torch.inference_mode():
            return {head: out.numpy() for head, out in self.model(**batch).items()}


class Baseline:
    """V0: no training. Each label is picked by closeness to its written description."""

    def __init__(self, spec: ModelSpec, folder: Path, descriptions: dict[str, dict[str, str]],
                 max_length: int, scale: float):
        if spec.loader not in POOLING:
            raise ConfigError(f"{spec.loader} cannot be used as an untrained router")
        self.pooling, self.prefix = POOLING[spec.loader], spec.input_prefix
        self.max_length, self.scale = max_length, scale
        self.tokenizer, self.backbone = _encoder(folder)
        self.labels = {head: list(values) for head, values in descriptions.items()}
        self.anchors = {head: self._vectors(list(values.values()))
                        for head, values in descriptions.items()}

    def _vectors(self, texts: list[str]) -> torch.Tensor:
        batch = self.tokenizer([self.prefix + t for t in texts], padding=True, truncation=True,
                               max_length=self.max_length, return_tensors="pt")
        with torch.inference_mode():
            hidden = self.backbone(**batch).last_hidden_state
        return torch.nn.functional.normalize(
            pool(hidden, batch["attention_mask"], self.pooling), dim=1)

    def logits(self, texts: list[str]) -> dict[str, numpy.ndarray]:
        vectors = self._vectors(texts)
        return {head: (self.scale * vectors @ anchors.T).numpy()
                for head, anchors in self.anchors.items()}
