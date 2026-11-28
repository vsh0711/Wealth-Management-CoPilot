"""A stand-in for a slow network source. It only waits; nothing leaves this computer."""

import asyncio
import hashlib

from copilot.engine.provider import RateLimited


class SlowSource:
    """Each key has a fixed delay and fate, so every run behaves the same."""

    def __init__(self, delay_ms: float, seed: int = 42, limited_every: int = 0,
                 hangs: frozenset[str] = frozenset(), broken: frozenset[str] = frozenset()):
        self.delay_ms, self.seed, self.limited_every = delay_ms, seed, limited_every
        self.hangs, self.broken = hangs, broken
        self.calls: dict[str, int] = {}
        self.active = self.peak_active = 0

    def _number(self, key: str) -> int:
        return int(hashlib.sha256(f"{self.seed}:{key}".encode()).hexdigest()[:8], 16)

    def delay(self, key: str) -> float:
        """Seconds: between half and one and a half times the typical delay."""
        return self.delay_ms * (0.5 + self._number(key) % 1000 / 1000) / 1000

    async def fetch(self, key: str) -> str:
        self.calls[key] = self.calls.get(key, 0) + 1
        self.active += 1
        self.peak_active = max(self.peak_active, self.active)
        try:
            if key in self.hangs:
                await asyncio.sleep(3600)
            await asyncio.sleep(self.delay(key))
            if key in self.broken:
                raise ConnectionError(key)
            # A rate-limited key is refused once, then served.
            if self.limited_every and self._number(key) % self.limited_every == 0 \
                    and self.calls[key] == 1:
                raise RateLimited(retry_after=0.01)
            return key
        finally:
            self.active -= 1
