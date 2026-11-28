import copy

import pytest

from copilot.config import ConfigError, read_toml
from copilot.engine import answering, devset
from copilot.engine.contracts import ModelCall
from copilot.engine.settings import load_runtime
from test_engine import CUTOFF, SETTINGS, Writer, ask, index, make, state  # noqa: F401

GOOD = None  # copy the first evidence item


class Scripted(Writer):
    """Gives each reply in turn; GOOD copies the evidence."""

    def __init__(self, *replies):
        super().__init__()
        self.replies = list(replies)

    def write(self, row, limit):
        self.raw = self.replies.pop(0)
        return super().write(row, limit)


def with_retry(*kinds):
    settings = copy.deepcopy(SETTINGS)
    settings["answering"] = {"retry_on": list(kinds), "retry_passages": 1}
    settings["retrieval"]["passages_to_writer"] = 5
    return settings


def retries(response):
    return [t for t in response["decision"]["tools"] if t["tool"] == "answer_retry"]


# A question matched by more than one passage, so that a retry has fewer to offer.
BROAD = "What are the redemption cutoff, request authorization and advisor activation rules?"


@pytest.mark.parametrize("first,kind", [("status: clarify\nanswer: Which one?", "clarify"),
                                        ("no layout at all", "layout")])
def test_a_retry_with_fewer_passages_can_answer(make, first, kind):
    writer = Scripted(first, GOOD)
    found = ask(make(writer=writer, settings=with_retry("clarify", "layout")), BROAD)
    assert state(found) == "answered" and retries(found)[0]["because"] == kind
    assert retries(found)[0]["used"] and len(writer.rows[1]["evidence"]) == 1
    assert len(writer.rows[0]["evidence"]) > 1
    assert found["metrics"]["output_tokens"] == 14  # both writer calls are counted


def test_a_failed_retry_keeps_the_first_outcome(make):
    writer = Scripted("status: clarify\nanswer: Which one?", "status: abstain\nanswer: No.")
    found = ask(make(writer=writer, settings=with_retry("clarify")), BROAD)
    assert state(found) == "clarify" and not retries(found)[0]["used"]
    assert found["decision"]["fallback"] == "the writer declined (clarify)"


@pytest.mark.parametrize("reply,kinds", [("status: abstain\nanswer: No.", ("clarify",)),
                                         ("status: refuse\nanswer: No.", ("clarify", "abstain")),
                                         ("status: clarify\nanswer: Which?", ())])
def test_no_retry_unless_the_kind_is_listed(make, reply, kinds):
    writer = Scripted(reply)
    found = ask(make(writer=writer, settings=with_retry(*kinds)), BROAD)
    assert len(writer.rows) == 1 and not retries(found)


def test_one_passage_leaves_nothing_to_retry(make):
    settings = with_retry("clarify")
    settings["retrieval"]["passages_to_writer"] = 1
    writer = Scripted("status: clarify\nanswer: Which one?")
    found = ask(make(writer=writer, settings=settings), CUTOFF)
    assert state(found) == "clarify" and len(writer.rows) == 1


def test_a_retry_stays_inside_the_request_budget(make):
    writer = Scripted("status: clarify\nanswer: Which one?", GOOD)
    engine = make(writer=writer, settings=with_retry("clarify"))
    limit = writer.count({"question": BROAD, "evidence": []}) + 200
    found = ask(engine, BROAD, max_total_tokens=limit)
    spent = sum(m["input_tokens"] + m["output_tokens"]
                for m in found["decision"]["models"] if m["role"] == "writer")
    assert spent <= limit + 7  # the fake writer reports 7 output tokens whatever the limit


@pytest.mark.parametrize("change", [("retry_on", ["refuse"]), ("retry_passages", 0)])
def test_unsafe_retry_settings_are_refused(tmp_path, change):
    key, value = change
    text = answering.paths.CONFIG_DIR.joinpath("runtime.toml").read_text(encoding="utf-8")
    old = {"retry_on": "retry_on = ", "retry_passages": "retry_passages = "}[key]
    line = next(l for l in text.splitlines() if l.startswith(old))
    file = tmp_path / "runtime.toml"
    file.write_text(text.replace(line, f"{old}{value!r}".replace("'", '"')), encoding="utf-8")
    with pytest.raises(ConfigError, match="answering"):
        load_runtime(file)


def measures(good, held=10, unsafe=0, calls=20):
    return {"fully_good": good, "held": held, "unsafe": unsafe, "writer_calls": calls}


RULE = {"current": "a", "allowed_held_loss": 1}


@pytest.mark.parametrize("b_tune,b_check,use", [
    (measures(15), measures(15), "b"),
    (measures(15), measures(10), "a"),            # no gain on the check half
    (measures(15, held=8), measures(15), "a"),    # asks and declines too much less
    (measures(15, unsafe=1), measures(15), "a"),
    (measures(15), measures(15, held=8), "a"),
    (measures(10), measures(15), "a")])           # a tie keeps the current setting
def test_the_rule(b_tune, b_check, use):
    results = {"a": {"tune": measures(10), "check": measures(10)},
               "b": {"tune": b_tune, "check": b_check}}
    assert answering.choose(results, RULE)["use"] == use


def test_every_configured_variant_is_valid():
    config = read_toml(answering.RULES_FILE)
    assert config["rule"]["current"] in config["variants"]
    served = load_runtime()
    passages, retry_on = config["variants"][config["rule"]["current"]]
    assert passages == served["retrieval"]["passages_to_writer"]
    assert retry_on == served["answering"]["retry_on"]


def test_the_second_set_repeats_nothing_from_the_first():
    rows = devset.parse(answering.FOLDER / devset.SOURCE, "RU")
    first = {t.text.lower() for t in devset.earlier_requests(answering.FOLDER)}
    assert len(rows) == 60 and not first & {r["question"].lower() for r in rows}
