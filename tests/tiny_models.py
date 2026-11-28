"""Very small random models saved to disk, so training is tested without any download."""

import json

from tokenizers import Tokenizer, models, pre_tokenizers, processors
from transformers import BertConfig, BertForSequenceClassification, BertModel, LlamaConfig
from transformers import LlamaForCausalLM
from transformers import PreTrainedTokenizerFast

SPECIAL = ["[PAD]", "[UNK]", "[CLS]", "[SEP]", "[EOS]"]


def tokenizer(texts: list[str], pairs: bool) -> PreTrainedTokenizerFast:
    split = pre_tokenizers.Whitespace()
    words = sorted({w for text in texts for w, _ in split.pre_tokenize_str(text)})
    vocab = {word: i for i, word in enumerate(SPECIAL + [w for w in words if w not in SPECIAL])}
    raw = Tokenizer(models.WordLevel(vocab, unk_token="[UNK]"))
    raw.pre_tokenizer = split
    if pairs:
        raw.post_processor = processors.TemplateProcessing(
            single="[CLS] $A [SEP]", pair="[CLS] $A [SEP] $B:1 [SEP]:1",
            special_tokens=[("[CLS]", vocab["[CLS]"]), ("[SEP]", vocab["[SEP]"])])
    names = ["input_ids", "attention_mask"] + (["token_type_ids"] if pairs else [])
    return PreTrainedTokenizerFast(
        tokenizer_object=raw, pad_token="[PAD]", unk_token="[UNK]", eos_token="[EOS]",
        model_input_names=names)


def encoder(folder, texts: list[str]):
    built = tokenizer(texts, pairs=True)
    config = BertConfig(vocab_size=len(built), hidden_size=16, num_hidden_layers=1,
                        num_attention_heads=2, intermediate_size=32,
                        max_position_embeddings=512)
    BertModel(config).save_pretrained(folder)
    built.save_pretrained(folder)
    return folder


def decoder(folder, texts: list[str]):
    built = tokenizer(texts, pairs=False)
    config = LlamaConfig(vocab_size=len(built), hidden_size=16, num_hidden_layers=1,
                         num_attention_heads=2, num_key_value_heads=2, intermediate_size=32,
                         max_position_embeddings=512, pad_token_id=0, eos_token_id=4)
    LlamaForCausalLM(config).save_pretrained(folder)
    built.save_pretrained(folder)
    return folder


def all_texts(rows: list[dict]) -> list[str]:
    return [json.dumps(row, ensure_ascii=False) for row in rows]


def cross_encoder(folder, texts: list[str]):
    """A tiny question-and-passage scorer with one relevance output, as the real bases have."""
    built = tokenizer(texts, pairs=True)
    config = BertConfig(vocab_size=len(built), hidden_size=16, num_hidden_layers=1,
                        num_attention_heads=2, intermediate_size=32,
                        max_position_embeddings=512, num_labels=1)
    BertForSequenceClassification(config).save_pretrained(folder)
    built.save_pretrained(folder)
    return folder
