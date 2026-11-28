"""Calls to a model provider with bounded retries, and a stub that fails on request.

The local writer is the only real provider. The stub exists to test failure handling.
"""

import random
import time


class ProviderError(Exception):
    """The provider gave no result within the retry limits."""


class RateLimited(Exception):
    def __init__(self, retry_after: float | None = None):
        super().__init__("ERR-429")
        self.retry_after = retry_after


class ProviderTimeout(Exception):
    pass


class Stub:
    """Raises the scripted failures in order, then behaves normally."""

    def __init__(self, script: list):
        self.script = list(script)
        self.calls = 0

    def __call__(self, function):
        self.calls += 1
        if self.script:
            failure = self.script.pop(0)
            if failure is not None:
                raise failure
        return function()


def local(function):
    return function()


def call(function, settings: dict, events: list, through=local, sleep=time.sleep,
         jitter=random.random):
    """Run an idempotent call. Honour Retry-After, else back off with jitter (KN-019)."""
    waited = 0.0
    for attempt in range(settings["retries"] + 1):
        try:
            return through(function)
        except (RateLimited, ProviderTimeout) as exc:
            name = "429" if isinstance(exc, RateLimited) else "timeout"
            asked = getattr(exc, "retry_after", None)
            wait = asked if asked is not None else \
                settings["backoff_seconds"] * 2 ** attempt * (0.5 + jitter() / 2)
            last = attempt == settings["retries"]
            too_long = waited + wait > settings["wait_budget_seconds"]
            events.append({"attempt": attempt + 1, "failure": name,
                           "wait_seconds": None if last or too_long else round(wait, 3)})
            if last or too_long:
                raise ProviderError(f"gave up after {attempt + 1} attempt(s): {name}") from exc
            sleep(wait)
            waited += wait
    raise ProviderError("no attempt was made")
