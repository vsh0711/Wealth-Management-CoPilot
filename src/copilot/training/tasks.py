"""The two kinds of training task, chosen by a model's role and loader.

Swapping a model of the same loader type needs only a registry change.
"""

import json
from collections import Counter
from pathlib import Path

import torch
from torch import nn

from copilot.config import ConfigError
from copilot.domain.errors import DataError
from copilot.registry import ModelSpec
from copilot.training import data
from copilot.training.settings import RoleSettings

IGNORE = -100
POOLING = {"encoder_classifier": "mean", "cross_encoder": "first"}
GENERATIVE = ("causal_lm_lora",)
CPU_DTYPE = torch.float32


def macro_f1(truth: list[int], predicted: list[int], classes: int) -> float:
    """Unweighted mean F1 over the classes that occur in the truth or the predictions."""
    scores = []
    for label in range(classes):
        hits = sum(t == p == label for t, p in zip(truth, predicted))
        actual, guessed = truth.count(label), predicted.count(label)
        if actual or guessed:
            scores.append(2 * hits / (actual + guessed))
    return sum(scores) / len(scores) if scores else 0.0


def pad(sequences: list[list[int]], value: int) -> torch.Tensor:
    width = max(map(len, sequences))
    return torch.tensor([s + [value] * (width - len(s)) for s in sequences], dtype=torch.long)


def pool(hidden: torch.Tensor, attention_mask: torch.Tensor, pooling: str) -> torch.Tensor:
    """One vector per text: the first token, or the mean over real tokens."""
    if pooling == "first":
        return hidden[:, 0]
    mask = attention_mask.unsqueeze(-1).to(hidden.dtype)
    return (hidden * mask).sum(1) / mask.sum(1).clamp(min=1e-9)


class ClassifierModel(nn.Module):
    """A pretrained encoder with one new linear head per label set."""

    def __init__(self, backbone, heads: dict[str, list[str]], pooling: str):
        super().__init__()
        self.backbone, self.pooling = backbone, pooling
        size = backbone.config.hidden_size
        self.heads = nn.ModuleDict({n: nn.Linear(size, len(v)) for n, v in heads.items()})

    def forward(self, input_ids, attention_mask, **extra):
        hidden = self.backbone(input_ids=input_ids, attention_mask=attention_mask,
                               **extra).last_hidden_state
        pooled = pool(hidden, attention_mask, self.pooling)
        return {name: head(pooled) for name, head in self.heads.items()}


class ClassifierTask:
    def __init__(self, spec: ModelSpec, folder: Path, settings: RoleSettings):
        from transformers import AutoModel, AutoTokenizer

        self.spec, self.settings = spec, settings
        self.labels = data.head_labels(spec.role)
        self.tokenizer = AutoTokenizer.from_pretrained(folder, local_files_only=True)
        backbone = AutoModel.from_pretrained(folder, local_files_only=True, dtype=CPU_DTYPE)
        self.model = ClassifierModel(backbone, self.labels, POOLING[spec.loader])
        # The pooler layer is not used by either pooling choice, so it is not trained.
        pooler = getattr(backbone, "pooler", None)
        if pooler is not None:
            pooler.requires_grad_(False)
        self.truncated = 0

    def parameter_groups(self) -> list[dict]:
        base = [p for p in self.model.backbone.parameters() if p.requires_grad]
        return [{"params": base, "lr": self.settings.learning_rate},
                {"params": list(self.model.heads.parameters()),
                 "lr": self.settings.head_learning_rate}]

    def encode(self, rows: list[dict]) -> list[dict]:
        examples = []
        for row in rows:
            first, second = data.classifier_texts(self.spec.role, row)
            first = self.spec.input_prefix + first
            full = self.tokenizer(first, second)["input_ids"]
            encoded = self.tokenizer(first, second, truncation=True,
                                     max_length=self.settings.max_length)
            self.truncated += len(full) > self.settings.max_length
            labels = {}
            for head, values in self.labels.items():
                column = data.HEADS[self.spec.role][head][1]
                if row[column] not in values:
                    raise DataError(f"{row['id']}: unknown {column} {row[column]!r}")
                labels[head] = values.index(row[column])
            examples.append({"inputs": dict(encoded), "labels": labels})
        return examples

    def collate(self, batch: list[dict]) -> tuple[dict, dict]:
        inputs = {}
        for key in batch[0]["inputs"]:
            fill = self.tokenizer.pad_token_id if key == "input_ids" else 0
            inputs[key] = pad([e["inputs"][key] for e in batch], fill)
        labels = {h: torch.tensor([e["labels"][h] for e in batch]) for h in self.labels}
        return inputs, labels

    def loss(self, batch: list[dict]) -> tuple[torch.Tensor, int]:
        inputs, labels = self.collate(batch)
        logits = self.model(**inputs)
        total = sum(nn.functional.cross_entropy(logits[h], labels[h]) for h in self.labels)
        return total, len(batch)

    def evaluate(self, examples: list[dict]) -> dict:
        self.model.eval()
        truth, predicted = {h: [] for h in self.labels}, {h: [] for h in self.labels}
        total, count = 0.0, 0
        with torch.inference_mode():
            for start in range(0, len(examples), self.settings.batch_size):
                batch = examples[start:start + self.settings.batch_size]
                inputs, labels = self.collate(batch)
                logits = self.model(**inputs)
                for head in self.labels:
                    total += nn.functional.cross_entropy(
                        logits[head], labels[head], reduction="sum").item()
                    truth[head] += labels[head].tolist()
                    predicted[head] += logits[head].argmax(1).tolist()
                count += len(batch)
        metrics = {"val_loss": total / count}
        for head, values in self.labels.items():
            metrics[f"{head}_macro_f1"] = macro_f1(truth[head], predicted[head], len(values))
            metrics[f"{head}_accuracy"] = sum(
                t == p for t, p in zip(truth[head], predicted[head])) / count
        metrics["macro_f1"] = sum(metrics[f"{h}_macro_f1"] for h in self.labels) / len(self.labels)
        return metrics

    def save(self, folder: Path) -> None:
        from safetensors.torch import save_file

        self.model.backbone.save_pretrained(folder)
        self.tokenizer.save_pretrained(folder)
        save_file({k: v.contiguous() for k, v in self.model.heads.state_dict().items()},
                  folder / "heads.safetensors")
        (folder / "labels.json").write_text(json.dumps(
            {"heads": self.labels, "pooling": self.model.pooling,
             "input_prefix": self.spec.input_prefix,
             "max_length": self.settings.max_length}, indent=2), encoding="utf-8")


class WriterTask:
    def __init__(self, spec: ModelSpec, folder: Path, settings: RoleSettings):
        from peft import LoraConfig, TaskType, get_peft_model
        from transformers import AutoModelForCausalLM, AutoTokenizer

        if settings.lora is None:
            raise ConfigError("the writer needs [writer.lora] settings")
        self.spec, self.settings = spec, settings
        self.tokenizer = AutoTokenizer.from_pretrained(folder, local_files_only=True)
        base = AutoModelForCausalLM.from_pretrained(folder, local_files_only=True,
                                                    dtype=CPU_DTYPE)
        base.config.use_cache = False
        lora = settings.lora
        self.model = get_peft_model(base, LoraConfig(
            task_type=TaskType.CAUSAL_LM, r=lora.rank, lora_alpha=lora.alpha,
            lora_dropout=lora.dropout, target_modules=list(lora.target_modules)))
        self.end = self.tokenizer.eos_token_id
        self.pad_id = self.tokenizer.pad_token_id
        if self.pad_id is None:
            self.pad_id = self.end
        self.truncated = 0

    def parameter_groups(self) -> list[dict]:
        return [{"params": [p for p in self.model.parameters() if p.requires_grad],
                 "lr": self.settings.learning_rate}]

    def prompt_ids(self, row: dict) -> list[int]:
        text = data.writer_prompt(row)
        if self.tokenizer.chat_template:
            text = self.tokenizer.apply_chat_template(
                [{"role": "user", "content": text}], tokenize=False, add_generation_prompt=True)
        else:
            text += "\n"
        return self.tokenizer(text, add_special_tokens=False)["input_ids"]

    def encode(self, rows: list[dict]) -> list[dict]:
        examples = []
        for row in rows:
            reply = self.tokenizer(data.writer_reply(row),
                                   add_special_tokens=False)["input_ids"] + [self.end]
            kept = dict(row, evidence=list(row["evidence"]))
            prompt = self.prompt_ids(kept)
            # Whole evidence items are dropped, last first; the question is never cut.
            while len(prompt) + len(reply) > self.settings.max_length and kept["evidence"]:
                kept["evidence"].pop()
                prompt = self.prompt_ids(kept)
            if len(prompt) + len(reply) > self.settings.max_length:
                raise DataError(f"{row['id']}: does not fit in {self.settings.max_length} tokens")
            self.truncated += len(kept["evidence"]) != len(row["evidence"])
            examples.append({"input_ids": prompt + reply,
                             "labels": [IGNORE] * len(prompt) + reply})
        return examples

    def collate(self, batch: list[dict]) -> dict:
        ids = pad([e["input_ids"] for e in batch], self.pad_id)
        mask = pad([[1] * len(e["input_ids"]) for e in batch], 0)
        return {"input_ids": ids, "attention_mask": mask,
                "labels": pad([e["labels"] for e in batch], IGNORE)}

    def loss(self, batch: list[dict]) -> tuple[torch.Tensor, int]:
        inputs = self.collate(batch)
        return self.model(**inputs).loss, len(batch)

    def evaluate(self, examples: list[dict]) -> dict:
        """Loss per reply token. Answer quality is judged separately from generated text."""
        self.model.eval()
        total, tokens = 0.0, 0
        with torch.inference_mode():
            for example in examples:
                inputs = self.collate([example])
                count = sum(label != IGNORE for label in example["labels"][1:])
                total += self.model(**inputs).loss.item() * count
                tokens += count
        return {"val_loss": total / tokens}

    def save(self, folder: Path) -> None:
        self.model.save_pretrained(folder)


def build_task(spec: ModelSpec, folder: Path, settings: RoleSettings):
    if spec.role == "writer":
        if spec.loader not in GENERATIVE:
            raise ConfigError(f"the writer needs a generative loader, not {spec.loader}")
        return WriterTask(spec, folder, settings)
    if spec.role in data.HEADS:
        if spec.loader not in POOLING:
            raise ConfigError(
                f"{spec.loader} has no classification trainer for the {spec.role} yet")
        return ClassifierTask(spec, folder, settings)
    raise ConfigError(f"no training task for role {spec.role}")


def label_counts(role: str, rows: list[dict]) -> dict:
    column = {"router": "intent", "judge": "label", "writer": "status"}[role]
    return dict(sorted(Counter(r[column] for r in rows).items()))
