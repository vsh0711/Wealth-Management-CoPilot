"""Watch this process's memory while training, on any operating system."""

import threading

import psutil

from copilot.domain.errors import DomainError

GIB = 1024**3


class MemoryLimitError(DomainError, RuntimeError):
    """The process grew past the configured RAM limit."""


class MemoryMonitor:
    """Samples resident memory in a background thread and keeps the highest value."""

    def __init__(self, limit_gib: float, interval: float = 0.1, read=None):
        process = psutil.Process()
        self._read = read or (lambda: process.memory_info().rss)
        self.limit_gib, self.interval = limit_gib, interval
        self.peak_bytes = 0
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    def sample(self) -> None:
        self.peak_bytes = max(self.peak_bytes, self._read())

    def _run(self) -> None:
        while not self._stop.wait(self.interval):
            self.sample()

    def __enter__(self):
        self.sample()
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()
        return self

    def __exit__(self, *_):
        self._stop.set()
        self._thread.join()
        self.sample()

    @property
    def peak_gib(self) -> float:
        return self.peak_bytes / GIB

    def check(self) -> None:
        """Call between training steps."""
        self.sample()
        if self.peak_gib > self.limit_gib:
            raise MemoryLimitError(
                f"memory reached {self.peak_gib:.2f} GiB, above the {self.limit_gib} GiB limit")
