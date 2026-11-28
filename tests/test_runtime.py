import os
import random
import subprocess
import sys

import numpy
import torch

from copilot.runtime import THREAD_ENV_VARS, cap_threads, set_seed


def draw():
    return random.random(), numpy.random.rand(), torch.rand(4).tolist()


def test_same_seed_repeats_every_random_source():
    set_seed(42)
    first = draw()
    set_seed(42)
    assert draw() == first


def test_different_seed_changes_every_random_source():
    set_seed(1)
    first = draw()
    set_seed(2)
    assert all(a != b for a, b in zip(first, draw()))


def test_seed_repeats_in_a_new_process():
    code = "from copilot.runtime import set_seed; set_seed(7); import torch; print(torch.rand(4).tolist())"
    runs = {
        subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, check=True, encoding="utf-8").stdout
        for _ in range(2)
    }
    assert len(runs) == 1


def test_thread_cap_is_applied_in_a_new_process():
    code = (
        "import os; from copilot.runtime import cap_threads; applied = cap_threads(2); import torch; "
        "print(applied, torch.get_num_threads(), torch.get_num_interop_threads(), os.environ['OMP_NUM_THREADS'])"
    )
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, check=True, encoding="utf-8")
    assert out.stdout.split() == ["2", "2", "1", "2"]


def test_thread_cap_never_exceeds_the_machine(monkeypatch):
    for name in (*THREAD_ENV_VARS, "TOKENIZERS_PARALLELISM"):
        monkeypatch.setenv(name, "")  # restored after the test
    before = torch.get_num_threads()
    monkeypatch.setattr(os, "cpu_count", lambda: 2)
    try:
        assert cap_threads(4) == 2
        assert all(os.environ[name] == "2" for name in THREAD_ENV_VARS)
    finally:
        torch.set_num_threads(before)


def test_calling_the_cap_twice_is_safe(monkeypatch):
    for name in (*THREAD_ENV_VARS, "TOKENIZERS_PARALLELISM"):
        monkeypatch.setenv(name, "")
    before = torch.get_num_threads()
    try:
        assert cap_threads(2) == cap_threads(2) == 2
    finally:
        torch.set_num_threads(before)
