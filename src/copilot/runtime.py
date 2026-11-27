"""Process-wide reproducibility and resource settings."""

import os
import random

THREAD_ENV_VARS = (
    "OMP_NUM_THREADS",
    "MKL_NUM_THREADS",
    "OPENBLAS_NUM_THREADS",
    "VECLIB_MAXIMUM_THREADS",
    "NUMEXPR_NUM_THREADS",
)


def cap_threads(threads: int) -> int:
    """Limit CPU threads and return the number applied.

    Call this before other code imports numpy or torch, because the
    environment variables are only read when those libraries load.
    """
    applied = min(threads, os.cpu_count() or threads)
    for name in THREAD_ENV_VARS:
        os.environ[name] = str(applied)
    os.environ["TOKENIZERS_PARALLELISM"] = "false"

    import torch

    torch.set_num_threads(applied)
    if torch.get_num_interop_threads() != 1:
        try:
            torch.set_num_interop_threads(1)
        except RuntimeError:
            # Torch allows this only before any parallel work has started.
            pass
    return applied


def set_seed(seed: int) -> None:
    """Seed every random source used in this project."""
    random.seed(seed)

    import numpy
    import torch

    numpy.random.seed(seed)
    torch.manual_seed(seed)
    torch.use_deterministic_algorithms(True, warn_only=True)
