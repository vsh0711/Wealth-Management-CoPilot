"""A deterministic stand-in embedder, so most tests need no downloaded model."""

import hashlib
import re

import numpy


class WordHashEmbedder:
    def __init__(self, key="fake", revision="r1"):
        self.key, self.revision, self.calls = key, revision, []

    def encode(self, texts, kind):
        self.calls.append((kind, len(texts)))
        rows = numpy.zeros((len(texts), 256), dtype=numpy.float32)
        for row, text in zip(rows, texts):
            for word in re.findall(r"\w+", text.lower()):
                row[int(hashlib.md5(word.encode()).hexdigest(), 16) % 256] += 1
            row /= numpy.linalg.norm(row) or 1
        return rows
