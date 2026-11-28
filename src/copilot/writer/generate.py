"""Run the writer: the untrained base, or the base with a trained adapter."""

import time
from pathlib import Path

import torch

from copilot.training import data
from copilot.training.tasks import CPU_DTYPE


class Writer:
    def __init__(self, folder: Path, adapter: Path | None = None, instructions: str = ""):
        from transformers import AutoModelForCausalLM, AutoTokenizer

        self.instructions = instructions.strip()
        self.tokenizer = AutoTokenizer.from_pretrained(folder, local_files_only=True)
        model = AutoModelForCausalLM.from_pretrained(folder, local_files_only=True,
                                                     dtype=CPU_DTYPE)
        if adapter is not None:
            from peft import PeftModel

            model = PeftModel.from_pretrained(model, adapter)
        self.model = model.eval()
        self.end = self.tokenizer.eos_token_id
        self.pad = self.tokenizer.pad_token_id
        if self.pad is None:
            self.pad = self.end

    def prompt_ids(self, row: dict) -> list[int]:
        """Built exactly as in training; only the untrained baseline adds instructions."""
        text = data.writer_prompt(row)
        if self.instructions:
            text = f"{self.instructions}\n\n{text}"
        if self.tokenizer.chat_template:
            text = self.tokenizer.apply_chat_template(
                [{"role": "user", "content": text}], tokenize=False, add_generation_prompt=True)
        else:
            text += "\n"
        return self.tokenizer(text, add_special_tokens=False)["input_ids"]

    def reply(self, row: dict, max_new_tokens: int) -> dict:
        """Greedy decoding of one row, with actual token counts and time."""
        ids = torch.tensor([self.prompt_ids(row)])
        began = time.perf_counter()
        with torch.inference_mode():
            made = self.model.generate(
                input_ids=ids, attention_mask=torch.ones_like(ids), do_sample=False,
                num_beams=1, max_new_tokens=max_new_tokens, pad_token_id=self.pad,
                eos_token_id=self.end)
        elapsed = time.perf_counter() - began
        new = made[0, ids.shape[1]:].tolist()
        ended = self.end in new
        if ended:
            new = new[:new.index(self.end)]
        return {"raw": self.tokenizer.decode(new, skip_special_tokens=True),
                "input_tokens": ids.shape[1], "output_tokens": len(new) + ended,
                "cut_off": not ended, "ms": round(elapsed * 1000, 3)}
