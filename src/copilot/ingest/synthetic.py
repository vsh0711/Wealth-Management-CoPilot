"""Small made-up documents and events for the scale test. Seeded: the same seed, same files."""

import json
import random
from datetime import datetime, timedelta, timezone
from pathlib import Path

TOPICS = ("ledger", "settlement", "onboarding", "exposure", "incident", "batch import",
          "reconciliation", "access review", "retention", "escalation")
ACTORS = ("the desk", "an operator", "the reviewer", "the service", "a supervisor")
ACTIONS = ("records", "checks", "approves", "rejects", "reconciles", "archives", "reports")
OBJECTS = ("each entry", "the daily total", "a pending item", "the request log",
           "a flagged row", "the summary sheet")
LIMITS = ("within 2 hours", "before 17:00", "once a day", "after a second check",
          "when the count exceeds 40", "at the end of the week")


def sentence(rng: random.Random) -> str:
    text = f"{rng.choice(ACTORS)} {rng.choice(ACTIONS)} {rng.choice(OBJECTS)} " \
           f"{rng.choice(LIMITS)}."
    return text[0].upper() + text[1:]


def document(number: int, seed: int, revision: int = 0) -> str:
    rng = random.Random(f"{seed}:{number}:{revision}")
    topic = rng.choice(TOPICS)
    doc_id = f"SYN-{number:06d}"
    body = " ".join(sentence(rng) for _ in range(rng.randint(4, 8)))
    return (f"---\ndoc_id: {doc_id}\ntitle: Generated {topic} note {number}\n"
            f"domain: Synthetic\nstatus: active\neffective_date: 2026-01-01\n"
            f"acl: {'restricted' if number % 10 == 0 else 'internal'}\n---\n\n"
            f"# Generated {topic} note {number}\n\n{doc_id} describes {topic}. {body}\n")


def write_document(folder: Path, number: int, seed: int, revision: int = 0) -> Path:
    path = folder / f"syn-{number:06d}.md"
    path.write_text(document(number, seed, revision), encoding="utf-8", newline="\n")
    return path


def corpus(folder: Path, count: int, seed: int, bad: int = 0) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    for number in range(1, count + 1):
        write_document(folder, number, seed)
    for number in range(1, bad + 1):
        (folder / f"zz-bad-{number:03d}.md").write_text(
            "---\ndoc_id: SYN-BAD\nstatus: unknown\n---\nbroken\n", encoding="utf-8",
            newline="\n")


def event(number: int, rng: random.Random) -> dict:
    when = datetime(2026, 11, 1, tzinfo=timezone.utc) \
        + timedelta(seconds=number + rng.randint(-30, 0))  # some arrive out of order
    return {"event_id": f"SYN-{number:08d}", "entity_id": f"ENTITY-{number % 97:02d}",
            "occurred_at_utc": when.strftime("%Y-%m-%dT%H:%M:%SZ"), "event_type": "UPDATE",
            "payload": {"amount": rng.randint(0, 10_000)}, "trace_id": f"BATCH-{number // 100}",
            "source_version": 1}


def stream(path: Path, count: int, seed: int, bad_every: int = 1000, repeat_every: int = 50,
           conflict_every: int = 200) -> dict:
    """Write `count` events plus faults; returns how many of each fault were written."""
    rng = random.Random(seed)
    written = {"events": count, "bad": 0, "repeats": 0, "conflicts": 0}
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        for number in range(1, count + 1):
            row = event(number, rng)
            handle.write(json.dumps(row) + "\n")
            if number % bad_every == 0:
                handle.write('{"event_id": [malformed line\n')
                written["bad"] += 1
            if number % conflict_every == 0:
                handle.write(json.dumps({**row, "payload": {"amount": -1}}) + "\n")
                written["conflicts"] += 1
            elif number % repeat_every == 0:
                handle.write(json.dumps(row) + "\n")
                written["repeats"] += 1
    return written
