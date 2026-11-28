"""A small response cache whose key covers everything that could make an answer stale."""

import copy
import hashlib
import json
from collections import OrderedDict


def key_for(**parts) -> str:
    return hashlib.sha256(json.dumps(parts, sort_keys=True, default=str,
                                     ensure_ascii=False).encode()).hexdigest()


class Cache:
    def __init__(self, entries: int):
        self.entries, self._items = entries, OrderedDict()
        self.hits = self.misses = 0

    def get(self, key: str):
        if key not in self._items:
            self.misses += 1
            return None
        self.hits += 1
        self._items.move_to_end(key)
        return copy.deepcopy(self._items[key])

    def put(self, key: str, value) -> None:
        if self.entries < 1:
            return
        self._items[key] = copy.deepcopy(value)
        self._items.move_to_end(key)
        while len(self._items) > self.entries:
            self._items.popitem(last=False)
