"""Router and judge calls have a time limit."""

import threading

import pytest

from copilot.engine import provider
from test_engine import CUTOFF, Judge, Router, ask, index, make, state  # noqa: F401


def test_a_fast_call_returns_and_reuses_its_thread():
    bounded = provider.Bounded(5)
    first = bounded(threading.get_ident)
    assert bounded(threading.get_ident) == first != threading.get_ident()


def test_a_slow_call_is_given_up_and_later_calls_still_work():
    bounded, release = provider.Bounded(0.05), threading.Event()
    with pytest.raises(provider.ProviderTimeout):
        bounded(release.wait)
    assert bounded(lambda: "next") == "next"
    release.set()


def test_errors_inside_a_call_come_through():
    with pytest.raises(ZeroDivisionError):
        provider.Bounded(5)(lambda: 1 / 0)


@pytest.mark.parametrize("role", ["router", "judge"])
def test_a_model_past_its_limit_gives_a_safe_reply(make, role):  # noqa: F811
    class Slow(Router if role == "router" else Judge):
        def classify(self, text):
            raise provider.ProviderTimeout("too slow")

        def judge(self, question, passages):
            raise provider.ProviderTimeout("too slow")

    engine = make(**{role: Slow()})
    found = ask(engine, CUTOFF)
    assert state(found) == "provider_failure" and "Nothing was changed" in found["answer"]
    assert found["error"] == "too slow" and found["evidence"] == []
    assert engine.cache.hits == 0 and not engine.cache._items
