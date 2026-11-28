"""Run many items at once, but never more than a set number.

Results come back in the order the items were given, each matched to its item, with its own
outcome: one failure does not stop the others. Each attempt has a time limit, the whole run
may have one, and cancelling the run cancels what is in progress. Work that computes must be
handed to a thread (`in_thread`), so the event loop is never blocked.
"""

import asyncio
import random
import time
from collections.abc import Awaitable, Callable, Sequence
from dataclasses import dataclass

from copilot.engine.provider import ProviderTimeout, RateLimited

RETRYABLE = (RateLimited, ProviderTimeout, TimeoutError)


@dataclass(frozen=True)
class Outcome:
    index: int
    status: str  # ok, failed, timeout or cancelled
    value: object = None
    error: str | None = None  # the kind of error only, never its text
    attempts: int = 0
    ms: float = 0.0


async def run(items: Sequence, work: Callable[[object], Awaitable], concurrency: int,
              item_timeout: float, total_timeout: float | None = None, retries: int = 0,
              backoff: float = 0.05, jitter: Callable[[], float] = random.random
              ) -> list[Outcome]:
    if concurrency < 1:
        raise ValueError("concurrency must be at least 1")
    results: list[Outcome | None] = [None] * len(items)
    queue = iter(enumerate(items))  # shared: each worker takes the next item when free

    async def one(index: int, item) -> None:
        began = time.perf_counter()
        attempts, status, value, error = 0, "failed", None, None
        try:
            while True:
                attempts += 1
                try:
                    async with asyncio.timeout(item_timeout):
                        value = await work(item)
                    status, error = "ok", None
                    break
                except RETRYABLE as exc:
                    status = "timeout" if isinstance(exc, (TimeoutError, ProviderTimeout)) \
                        else "failed"
                    error = type(exc).__name__
                    if attempts > retries:
                        break
                    asked = getattr(exc, "retry_after", None)
                    await asyncio.sleep(asked if asked is not None else
                                        backoff * 2 ** (attempts - 1) * (0.5 + jitter() / 2))
                except Exception as exc:  # one item's fault is its own result
                    status, error = "failed", type(exc).__name__
                    break
        except asyncio.CancelledError:
            status, error = "cancelled", "CancelledError"
            raise
        finally:
            results[index] = Outcome(index, status, value, error, attempts,
                                     round((time.perf_counter() - began) * 1000, 3))

    async def worker() -> None:
        for index, item in queue:
            await one(index, item)

    workers = [asyncio.create_task(worker()) for _ in range(min(concurrency, len(items)))]
    try:
        if workers:
            await asyncio.wait(workers, timeout=total_timeout)
    finally:
        for task in workers:
            task.cancel()
        await asyncio.gather(*workers, return_exceptions=True)
    return [r if r is not None else Outcome(i, "cancelled", error="not started")
            for i, r in enumerate(results)]


async def in_thread(executor, function, *arguments):
    """Run computing work off the event loop. A cancelled wait does not stop the thread."""
    return await asyncio.get_running_loop().run_in_executor(executor, function, *arguments)
