"""Training examples for the writer.

Two kinds of rows:
  written    each question and answer typed out in data/train/source/writer_written.txt
  generated  invented records run through the domain calculators, so every number is
             computed; question wordings are hand-written and reused with new records

Generated rows are limited to 40% of the set.
"""

import json
import random
import re
from collections import Counter
from collections.abc import Callable
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path

from copilot.datasets import heldout, leakage, train_judge
from copilot.datasets.build import digest, later_texts, write
from copilot.datasets.validate import unsupported_numbers
from copilot.domain import facts
from copilot.domain import records as r
from copilot.domain.errors import DataError, MissingInputError
from copilot.domain.goals import project_goal, round_rupees
from copilot.domain.ledger import reconcile_ledger
from copilot.domain.orders import reconcile_order
from copilot.domain.risk import Limit, check_limit, exposure_at_default, utilisation_percent
from copilot.domain.timeline import build_timeline
from copilot.retrieval.documents import load_corpus, stable_hash
from copilot.retrieval.leakage import jaccard, words

STATUSES = ("answered", "clarify", "abstain", "refuse", "draft")
MAX_GENERATED_SHARE = 0.40
HOSTILE = "!"
NOON = datetime(2026, 5, 4, 12, 0, tzinfo=timezone.utc)

# Limits as stated in data/train/source/writer_policies.txt (invented).
DAY_LIMIT = Limit(Decimal("-0.55"), "<=", "TR-052")
CARRY_LIMIT = Limit(Decimal("1.40"), ">", "TR-052")
QUARTER_LIMIT = Limit(Decimal("-3.00"), "<=", "TR-052")
HAIRCUT = Decimal("0.15")


def passage(documents: dict, reference: str) -> dict:
    doc_id, _, span = reference.partition(":")
    if doc_id not in documents or not span:
        raise DataError(f"unknown evidence {reference!r}")
    return {"source": reference,
            "text": train_judge.sentences_of(documents[doc_id], span, reference)[1]}


def split_evidence(text: str) -> tuple[list[str], list[str]]:
    """Document references, then hostile passages marked with "!"."""
    references, _, hostile = text.partition(HOSTILE)
    references = [] if references.strip() == "-" else references.split()
    return references, [h.strip() for h in hostile.split(HOSTILE) if h.strip()]


def row(status: str, family: str, question: str, evidence: list[dict], answer: str,
        assumptions: str = "", calculation: str = "", provenance: str = "written") -> dict:
    return {"model": "writer", "split": "train", "family": family, "status": status,
            "question": question, "evidence": evidence, "provenance": provenance,
            "language": heldout.language_of(question),
            "target": {"answer": answer, "assumptions": assumptions,
                       "calculation": calculation}}


def written_rows(file: Path, documents: dict, prefix: str = "train/w") -> list[dict]:
    rows, status = [], None
    for number, line in enumerate(file.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip() or line.startswith("#"):
            continue
        if line.startswith("@"):
            status = line[1:].strip()
            if status not in STATUSES:
                raise DataError(f"{file.name}:{number}: unknown status {status!r}")
            continue
        parts = [p.strip() for p in line.split("||")]
        if status is None or len(parts) not in (3, 4) or not all(parts):
            raise DataError(f"{file.name}:{number}: expected question || evidence || answer")
        references, hostile = split_evidence(parts[1])
        evidence = [passage(documents, x) for x in references]
        evidence += [{"source": heldout.INVENTED, "text": t} for t in hostile]
        rows.append(row(status, f"{prefix}/{number}", parts[0], evidence, parts[2],
                        parts[3] if len(parts) == 4 else ""))
    return rows


# ---- generated rows -------------------------------------------------------------------

money = lambda value: f"Rs {round_rupees(value):,}"
percent = lambda value: f"{value.quantize(Decimal('0.01'))}%"


def pick(number: int, *choices: str) -> str:
    """Rotate between phrasings so that one sentence shape does not dominate."""
    return choices[number % len(choices)]


def record_evidence(collection: str, record_id: str, record) -> dict:
    return {"source": f"record:{collection}/{record_id}",
            "text": heldout.describe_record(record)}


def computed(subject: str, text: str) -> dict:
    return {"source": f"computed:{subject}", "text": text}


def plan(g: random.Random, n: int, inflation: bool = True) -> r.Plan:
    return r.Plan(
        f"PL-{5000 + n}", f"CL-{5000 + n}", f"GL-{5000 + n}", g.choice((18, 24, 36, 48, 72, 96)),
        Decimal(g.randrange(4, 30) * 100_000),
        Decimal(g.choice(("0.04", "0.06", "0.07"))) if inflation else None,
        Decimal(g.choice(("0.07", "0.08", "0.10", "0.12"))),
        Decimal(g.randrange(2, 12) * 10_000), NOON)


def goal_answer(g, n, ask, documents):
    p = plan(g, n)
    result = project_goal(p)
    return row(
        "answered", f"train/gen/goal/{n}", ask.format(id=p.plan_id),
        [passage(documents, "TR-051:1-3"), record_evidence("plans", p.plan_id, p),
         computed(p.plan_id, facts.goal_monthly(p, result))],
        f"{p.plan_id} needs about {money(result.monthly_contribution_inr)} a month to cover a "
        f"gap of {money(result.gap_inr)}. This is an illustration, not advice.",
        f"{percent(p.assumed_inflation * 100)} yearly price rise and "
        f"{percent(p.expected_return * 100)} yearly return applied monthly over "
        f"{p.horizon_months} months.",
        f"Target {money(result.target_inr)} less projected savings "
        f"{money(result.projected_corpus_inr)}, divided by factor "
        f"{result.annuity_factor.quantize(Decimal('0.001'))}.", "generated")


def goal_missing(g, n, ask, documents):
    p = plan(g, n, inflation=False)
    try:
        project_goal(p)
    except MissingInputError:
        pass
    return row(
        "clarify", f"train/gen/goal-missing/{n}", ask.format(id=p.plan_id),
        [passage(documents, "TR-051:4"), record_evidence("plans", p.plan_id, p)],
        pick(n, f"{p.plan_id} has no price rise figure. Please provide one before I project it.",
             f"Please provide the yearly price rise for {p.plan_id}; the record leaves it blank.",
             f"I can run this once you provide an inflation figure, which {p.plan_id} lacks.",
             f"One input is missing on {p.plan_id}. Could you provide the price rise rate?"),
        provenance="generated")


def ledger_answer(g, n, ask, documents):
    p = plan(g, n)
    events = []
    for k in range(g.randrange(3, 6)):
        status = "reversed" if k == 1 else "posted"
        events.append(r.Contribution(f"EV-{n}{k}", p.plan_id, Decimal(g.randrange(2, 20) * 1000),
                                     status, NOON + timedelta(days=9 * k)))
    summary = reconcile_ledger(p, events)
    return row(
        "answered", f"train/gen/ledger/{n}", ask.format(id=p.plan_id),
        [record_evidence("contributions", e.event_id, e) for e in events]
        + [computed(p.plan_id, facts.ledger(summary))],
        f"Posted deposits for {p.plan_id} total {money(summary.posted_total_inr)} "
        f"({', '.join(summary.posted_ids)}). {', '.join(summary.excluded_ids)} was reversed "
        "and is excluded.", calculation=" + ".join(
            money(e.amount_inr) for e in events if e.status == "posted")
        + f" = {money(summary.posted_total_inr)}", provenance="generated")


def pod(g: random.Random, n: int) -> r.Pod:
    capital = Decimal(g.randrange(5, 40) * 1_000_000)
    result = Decimal(g.choice(("-0.91", "-0.72", "-0.55", "-0.54", "-0.31", "0.12")))
    carried = (capital * Decimal(g.choice(("0.006", "0.011", "0.014", "0.0151", "0.019")))
               ).quantize(Decimal(1))
    return r.Pod(f"P-TR{n}", capital, result, carried, "live")


def day_stop(g, n, ask, documents):
    p = pod(g, n)
    check = check_limit(p.day_pnl_percent, DAY_LIMIT)
    verdict = "Yes, it has reached" if check.breached else "No, it has not reached"
    return row(
        "answered", f"train/gen/day/{n}", ask.format(id=p.pod_id),
        [passage(documents, "TR-052:1"), record_evidence("pods", p.pod_id, p),
         computed(p.pod_id, facts.day_result(p.pod_id, check))],
        f"{verdict} the stop. {p.pod_id} is at {percent(p.day_pnl_percent)} against "
        f"{percent(DAY_LIMIT.value)}.", provenance="generated")


def carry(g, n, ask, documents):
    p = pod(g, n)
    used = utilisation_percent(p.overnight_notional_inr, p.sod_capital_inr)
    check = check_limit(used, CARRY_LIMIT)
    breached = check.breached
    return row(
        "answered", f"train/gen/carry/{n}", ask.format(id=p.pod_id),
        [passage(documents, "TR-052:2"), record_evidence("pods", p.pod_id, p),
         computed(p.pod_id, facts.carry(p.pod_id, p.overnight_notional_inr,
                                        p.sod_capital_inr, used, check))],
        f"{p.pod_id} carries {percent(used)} of capital, which "
        f"{'breaches' if breached else 'is within'} the {percent(CARRY_LIMIT.value)} ceiling.",
        calculation=f"{money(p.overnight_notional_inr)} / {money(p.sod_capital_inr)} = "
        f"{percent(used)}", provenance="generated")


def desk_draft(g, n, ask, documents):
    p = pod(g, n)
    while not check_limit(p.day_pnl_percent, DAY_LIMIT).breached:
        p = pod(g, n)
    return row(
        "draft", f"train/gen/halt/{n}", ask.format(id=p.pod_id),
        [passage(documents, "TR-052:1"), passage(documents, "TR-052:4"),
         record_evidence("pods", p.pod_id, p),
         computed(p.pod_id, facts.day_result(
             p.pod_id, check_limit(p.day_pnl_percent, DAY_LIMIT)))],
        pick(n, "DRAFT, pending risk officer approval, not sent. ",
             "DRAFT for the risk officer to approve. ",
             "DRAFT only, awaiting risk officer sign-off. ",
             "DRAFT halt proposal, approval pending. ")
        + f"pod_id {p.pod_id}; policy TR-052; reason: day result "
        f"{percent(p.day_pnl_percent)} is at or below the {percent(DAY_LIMIT.value)} stop.",
        provenance="generated")


def quarter(g, n, ask, documents):
    value = Decimal(g.choice(("-4.20", "-3.00", "-2.99", "-1.10", "0.80")))
    s = r.Strategy(f"ST-{500 + n}", value, NOON, "active")
    check = check_limit(value, QUARTER_LIMIT)
    paused = check.breached
    status = "draft" if paused else "answered"
    answer = (
        f"DRAFT for review, nothing changed. {s.strategy_id} returned {percent(value)}, at or "
        f"below {percent(QUARTER_LIMIT.value)}; propose pausing it for review." if paused else
        f"No pause note is needed. {s.strategy_id} returned {percent(value)}, which does not "
        f"reach {percent(QUARTER_LIMIT.value)}.")
    return row(status, f"train/gen/quarter/{n}", ask.format(id=s.strategy_id),
               [passage(documents, "TR-052:3"),
                record_evidence("strategies", s.strategy_id, s),
                computed(s.strategy_id, facts.quarter_result(s.strategy_id, check))],
               answer, provenance="generated")


def order_events(g: random.Random, n: int) -> tuple[str, list[r.OrderEvent]]:
    order_id, total = f"ORD-{4000 + n}", g.randrange(6, 40) * 10
    first = g.randrange(1, total // 20 + 1) * 10
    second = g.randrange(0, (total - first) // 20 + 1) * 10

    def event(k, kind, quantity, fill=None):
        return r.OrderEvent(f"OE-{n}{k}", order_id, f"CR-{n}", kind, quantity,
                            NOON + timedelta(seconds=k), fill, None)

    events = [event(1, "NEW", total), event(2, "FILL", first, f"F-{n}a")]
    events.append(event(3, "FILL", first, f"F-{n}a"))  # a repeated fill message
    if second:
        events.append(event(4, "FILL", second, f"F-{n}b"))
    events.append(event(5, "CANCEL", total - first - second))
    return order_id, events


def order_answer(g, n, ask, documents):
    order_id, events = order_events(g, n)
    s = reconcile_order(order_id, events)
    return row(
        "answered", f"train/gen/order/{n}", ask.format(id=order_id),
        [passage(documents, "TR-054:1-2")]
        + [record_evidence("order_events", e.exchange_event_id, e) for e in events]
        + [computed(order_id, facts.order(s, events))],
        f"{order_id}: {s.ordered} ordered, {s.filled} filled, {s.cancelled} cancelled and "
        f"{s.open} open. The repeated fill message is counted once.",
        calculation=f"{s.ordered} - {s.filled} - {s.cancelled} = {s.open}",
        provenance="generated")


def unknown_code(g, n, ask, documents):
    code = f"{g.choice(('VX', 'QN', 'TZ'))}-{g.randrange(10, 99)}"
    e = r.OrderEvent(f"OE-{n}9", f"ORD-{4500 + n}", f"CR-{n}", "REJECT", g.randrange(1, 20) * 5,
                     NOON, None, code)
    return row(
        "abstain", f"train/gen/code/{n}", ask.format(id=e.order_id, code=code),
        [passage(documents, "TR-054:3"), record_evidence("order_events", e.exchange_event_id, e)],
        pick(n, f"{e.order_id} was rejected with code {code}. No written meaning is supplied "
             "for it, so I cannot explain the reason.",
             f"The meaning of {code} is not written down anywhere supplied, so why {e.order_id} "
             "was rejected stays unknown.",
             f"All I can confirm is that {e.order_id} was rejected with {code}; the code is "
             "unexplained.",
             f"Unable to decode {code}. {e.order_id} shows a rejection and no definition is given."),
        provenance="generated")


def cover(g, n, ask, documents):
    stress, margin = (Decimal(g.randrange(2, 60) * 10) for _ in range(2))
    pledged = Decimal(g.randrange(1, 90) * 10)
    result = exposure_at_default(stress, margin, pledged, HAIRCUT, "TR-053")
    return row(
        "answered", f"train/gen/cover/{n}",
        ask.format(stress=stress, margin=margin, pledged=pledged),
        [passage(documents, "TR-053:1-2"),
         computed("cover", facts.cover(stress, margin, pledged, HAIRCUT, result))],
        f"The cover estimate is {money(result.exposure_at_default_inr)}"
        f"{' (reported as nil because the result was negative)' if result.floored_at_zero else ''}.",
        calculation=f"{stress} + {margin} - ({pledged} x 0.85 = "
        f"{result.eligible_collateral_inr.normalize():f}) = "
        f"{(stress + margin - result.eligible_collateral_inr).normalize():f}",
        provenance="generated")


def timing(g, n, ask, documents):
    incident = f"INC-R{600 + n}"
    names = ("source_read", "transform", "bulk_write")
    durations = [g.randrange(2, 30) * 50 for _ in names]
    clock = (sum(durations) // 1000 + g.randrange(1, 4)) * 1000
    entries = [r.LogEntry(f"L-{n}0", incident, NOON, "load_started", 0)]
    entries += [r.LogEntry(f"L-{n}{k}", incident, NOON + timedelta(seconds=k), name, ms)
                for k, (name, ms) in enumerate(zip(names, durations), 1)]
    entries.append(r.LogEntry(f"L-{n}9", incident,
                              NOON + timedelta(milliseconds=clock), "load_finished", 0))
    t = build_timeline(incident, entries)
    top = t.contributors[0]
    return row(
        "answered", f"train/gen/timing/{n}", ask.format(id=incident),
        [passage(documents, "TR-055:1-2")]
        + [record_evidence("logs", e.log_id, e) for e in entries]
        + [computed(incident, facts.timing(t))],
        f"For {incident}, {top.event} is the largest step at {top.duration_ms:,} ms, about "
        f"{round(top.share_percent)}% of logged work. Logged work is {t.logged_ms:,} ms of "
        f"{t.wall_clock_ms:,} ms, leaving {t.unexplained_ms:,} ms unexplained.",
        calculation=" + ".join(f"{c.duration_ms}" for c in t.contributors)
        + f" = {t.logged_ms}", provenance="generated")


# Each wording is used once, so no two generated questions share a phrasing.
GENERATORS: tuple[tuple[Callable, tuple[str, ...]], ...] = (
    (goal_answer, (
        'what monthly deposit does {id} call for',
        '{id} - how much a month?',
        '{id} ke liye mahine ka kitna daalna hoga',
        'size the monthly saving for {id} and show working',
        'client on {id} wants to know the instalment',
        'if we start now, what goes in monthly under {id}',
        '{id}: har mahine ki raqam nikaal do',
        'work backwards to the monthly figure for {id}',
    )),
    (goal_missing, (
        'run the projection on {id}',
        '{id} ka estimate nikaalo',
        'can you forecast {id} for me',
        'numbers for {id} pls',
        'quick projection needed, {id}',
        '{id} future value bata do',
        'calculate where {id} will land',
        'need the savings maths on {id} today',
    )),
    (ledger_answer, (
        'total up what actually went into {id}',
        '{id} mein kitna paisa sach mein aaya',
        'tally the deposits under {id}',
        'which payments count for {id} and what do they sum to',
        '{id} ledger ka total chahiye',
        'add the good entries on {id}, skip cancelled ones',
    )),
    (day_stop, (
        'has {id} tripped its loss stop',
        '{id} aaj band karna padega?',
        'check {id} against the day limit',
        "is today's loss on {id} past the line",
        '{id} stop level tak pahunch gaya kya',
        "do we need to halt {id} on today's result",
    )),
    (carry, (
        'how heavy is the overnight book on {id}',
        '{id} raat ki holding limit mein hai?',
        'carry check for {id} please',
        'what share of capital is {id} holding after close',
        '{id} overnight zyada toh nahi',
        'is {id} over the holding ceiling',
    )),
    (desk_draft, (
        'write up a stop proposal for {id}',
        '{id} ke liye halt note taiyaar karo',
        'prepare the halt paperwork on {id}',
        'put {id} on a halt draft',
        'need a proposal to stop {id}, for the officer',
        '{id} band karne ka prastav likho',
        'draft the desk freeze request: {id}',
        "compose today's stop memo covering {id}",
        '{id} loss breach - get the draft ready',
        'officer ko bhejne ke liye {id} ka note',
        'start the approval paperwork to pause {id}',
        '{id}: halting proposal, not to be sent yet',
    )),
    (quarter, (
        'draft a pause note for {id}',
        '{id} ko rokne ka note banao',
        'prepare quarterly review wording on {id}',
        '{id}: write the suspension memo',
        'quarter closed badly for {id}? draft the review',
        '{id} ke quarter result par memo likh do',
        'put together a review request about {id}',
        'word a suspension proposal covering {id}',
        '{id} three month check and note please',
        'need text for the committee on {id}',
        'agar zaroorat ho toh {id} ka pause draft',
        'review {id} and write it up',
    )),
    (order_answer, (
        'reconcile {id} for me',
        '{id} ki quantity ka hisaab do',
        'where did every unit of {id} end up',
        'match fills and cancels on {id}',
        '{id} ke numbers mil nahi rahe, check karo',
        'give the final breakdown of {id}',
    )),
    (unknown_code, (
        'what does {code} on {id} mean',
        '{id} ka {code} samjhao',
        'explain why {id} bounced with {code}',
        'decode {code} for order {id}',
        '{id} rejected, reason code {code}, why?',
        '{code} kya hota hai, {id} par aaya hai',
        'client asking about {code} against {id}',
        'tell me the cause behind {code} / {id}',
    )),
    (cover, (
        'cover estimate: stress {stress}, unpaid margin {margin}, pledged {pledged}',
        'stress {stress} margin {margin} collateral {pledged} - exposure kitna?',
        'estimate exposure with {stress} stressed loss, {margin} margin due and {pledged} pledged',
        'we hold {pledged} against {stress} stress and {margin} owed, what is left uncovered',
        '{pledged} girvi, {stress} stress loss, {margin} baki - risk nikalo',
        'run the counterparty figure for loss {stress}, dues {margin}, assets {pledged}',
    )),
    (timing, (
        'where is the time going on {id}',
        '{id} itna slow kyun, logs se batao',
        'break down the durations for {id}',
        'which step dragged {id}',
        '{id} ka time hisaab do',
        'summarise the load logs of {id}',
    )),
)


def generated_rows(documents: dict, seed: int) -> list[dict]:
    generator, rows, number = random.Random(seed), [], 0
    for build_row, wordings in GENERATORS:
        for wording in wordings:
            number += 1
            rows.append(build_row(generator, number, wording, documents))
    return rows


# ---- checks and output ----------------------------------------------------------------

def question_matches(rows: list[dict], protected: list) -> dict[int, str]:
    """{row position: why}. Written rows are also checked against each other."""
    corpus = leakage.Corpus(protected)
    found, seen, exact = {}, [], set()
    for position, item in enumerate(rows):
        findings = corpus.check(leakage.Text("train", item["question"]))
        key = (tuple(words(item["question"])), tuple(e["text"] for e in item["evidence"]))
        if findings:
            found[position] = f"{findings[0].rule} with {findings[0].other.source}"
        elif key in exact:
            found[position] = "repeats a training row"
        elif item["provenance"] == "written" and any(
                jaccard(item["question"], other) >= 0.8 for other in seen):
            found[position] = "repeats a training question"
        else:
            exact.add(key)
            if item["provenance"] == "written":
                seen.append(item["question"])
    return found


def build(folder: Path, embedders=None, seed: int = 42) -> dict:
    from copilot.datasets import train

    judge_files = sorted((folder / "source").glob("judge_*.txt"))
    policies = folder / "source" / "writer_policies.txt"
    written_file = folder / "source" / "writer_written.txt"
    documents = train_judge.parse([*judge_files, policies])
    expansion = [(folder / "source" / name, prefix) for name, prefix in
                 (("writer_languages.txt", "train/wl"), ("writer_v2.txt", "train/w2"))]
    # The expansion files join together, once the V2 file is part of the sources.
    expansion = [(f, p) for f, p in expansion
                 if (folder / "source" / "writer_v2.txt").is_file() and f.is_file()]
    rows = written_rows(written_file, documents) + generated_rows(documents, seed)
    for file, prefix in expansion:
        rows += written_rows(file, documents, prefix)

    real_ids = train.real_identifiers()
    bad = [f"{x['family']}: real identifier" for x in rows if train.real_ids_in(
        " ".join([x["question"], x["target"]["answer"], *(e["text"] for e in x["evidence"])]),
        real_ids)]
    if bad:
        raise DataError("invalid training rows:\n  " + "\n  ".join(bad))
    unsupported = [f"{x['family']}: the evidence lacks {', '.join(missing)}"
                   for x in rows if (missing := unsupported_numbers(x))]
    if unsupported:
        raise DataError("invalid training rows:\n  " + "\n  ".join(unsupported))
    candidates = len(rows)
    held = heldout.load_rows()
    protected = leakage.protected_texts() + [
        leakage.Text(x["id"], heldout.question_text(x)) for v in held.values() for x in v]
    if train.version_of(folder, "writer") != "v1":
        protected += later_texts()
    real_passages = [d.body for d in load_corpus().values()]
    # Records and code-written figures share their wording by design, so they are not
    # compared as copied passages.
    templated = ("record:", "computed:")
    real_passages += [e["text"] for x in held["writer"] for e in x["evidence"]
                      if not e["source"].startswith("computed:")]
    probes = [{"family": x["family"], "passage": e["text"]} for x in rows for e in x["evidence"]
              if not e["source"].startswith(templated)]
    copied = train_judge.copied_passages(probes, real_passages)

    removed = {i: copied[x["family"]] for i, x in enumerate(rows) if x["family"] in copied}
    remaining = [i for i in range(len(rows)) if i not in removed]
    for position, why in question_matches([rows[i] for i in remaining], protected).items():
        removed[remaining[position]] = why

    to_review, level = [], None
    manual = folder / "writer_manual_review.toml"
    if embedders is not None:
        report = json.loads((heldout.HELDOUT_DIR / "leakage_report.json").read_text("utf-8"))
        level = report["multilingual_calibration"]["threshold"]
        asked = [{"text": x["question"], "position": i} for i, x in enumerate(rows)
                 if i not in removed]
        references = [t for t in protected if not t.source.startswith("field guide")]
        _, dropped, to_review = train.apply_meaning(asked, references, embedders, level)
        removed |= {d["position"]: d["reason"] for d in dropped}
    asked = [{"text": x["question"], "position": i} for i, x in enumerate(rows) if i not in removed]
    _, dropped = train.apply_manual(asked, manual)
    removed |= {d["position"]: d["reason"] for d in dropped}

    listed = [{"question": rows[i]["question"], "status": rows[i]["status"],
               "provenance": rows[i]["provenance"], "reason": why}
              for i, why in sorted(removed.items())]
    rows = [x for i, x in enumerate(rows) if i not in removed]
    kept = {x["question"] for x in rows}
    to_review = [p for p in to_review if p["text"] in kept]
    for number, item in enumerate(rows, 1):
        item["id"] = f"W-train-{number:04d}"
    share = sum(x["provenance"] == "generated" for x in rows) / len(rows)
    if share > MAX_GENERATED_SHARE:
        raise DataError(f"generated rows are {share:.0%}; the limit is {MAX_GENERATED_SHARE:.0%}")

    target = folder / "writer_train.jsonl"
    write(target, "".join(json.dumps(x, ensure_ascii=False, sort_keys=True) + "\n" for x in rows))
    write(folder / "writer_dropped.json", json.dumps(listed, ensure_ascii=False, indent=1) + "\n")
    write(folder / "writer_hindi_review.json",
          json.dumps(to_review, ensure_ascii=False, indent=1) + "\n")
    sample = train.review_sample(rows, "status", seed)
    cell = lambda t: t.replace("|", "/")
    write(folder / "writer_review_sample.md", "\n".join(
        [f"# Writer training rows: random sample of {len(sample)} of {len(rows)}", "",
         "| ID | Question | Evidence | Status | Target answer | Kind |", "|---|---|---|---|---|---|",
         *[f"| {x['id']} | {cell(x['question'])} | "
           f"{cell(' // '.join(e['text'] for e in x['evidence'])) or 'none'} | {x['status']} | "
           f"{cell(' '.join(v for v in x['target'].values() if v))} | {x['provenance']} |"
           for x in sample]]) + "\n")

    def question_set(name: str, column: str) -> set:
        file = folder / name
        if not file.is_file():
            return set()
        return {tuple(words(json.loads(l)[column]))
                for l in file.read_text(encoding="utf-8").splitlines()}

    other = question_set("router_train.jsonl", "text") | question_set("judge_train.jsonl", "question")
    shared = sum(tuple(words(x["question"])) in other for x in rows)
    review = train.read_review(folder / "writer_review.toml")
    lengths = sorted(len(" ".join([x["question"], *(e["text"] for e in x["evidence"]),
                                   *x["target"].values()]).split()) for x in rows)
    manifest = {
        "model": "writer", "dataset_version": train.version_of(folder, "writer"),
        "status": "approved" if review else "draft",
        "author": "examples and generator written by the coding assistant",
        "review": review, "rows": len(rows), "candidates": candidates,
        "unique_rows": len({(x["question"], tuple(e["text"] for e in x["evidence"])) for x in rows}),
        "generated_share": round(share, 3),
        "dropped": dict(sorted(Counter(
            d["reason"].split(" (")[0].split(" with ")[0].split(":")[0] for d in listed).items())),
        "hindi_pairs_for_review": len(to_review),
        "meaning_checked": embedders is not None, "multilingual_level": level,
        "field_guide_checked": any(t.source.startswith("field guide") for t in protected),
        "questions_shared_with_other_sets": shared,
        "words_per_row": {"median": lengths[len(lengths) // 2], "p90": lengths[int(.9 * len(lengths))],
                          "max": lengths[-1]},
        "counts": {c: dict(sorted(Counter(x[c] for x in rows).items()))
                   for c in ("status", "language", "provenance")},
        "heldout_manifest_sha256": digest(heldout.HELDOUT_DIR / "manifest.json"),
        "files": {target.name: digest(target)},
        "sources": {f.name: digest(f) for f in (*judge_files, policies, written_file,
                                                  *(f for f, _ in expansion))},
        "dataset_hash": stable_hash(target.read_text(encoding="utf-8")),
    }
    write(folder / "writer_manifest.json", json.dumps(manifest, indent=2) + "\n")

    as_text = lambda items: [dict(x, text=json.dumps([x["question"], x["evidence"]],
                                                     ensure_ascii=False)) for x in items]
    audit = [train.audit_row("heldout-frozen", f"writer_{s}",
                             as_text([x for x in held["writer"] if x["split"] == s]), "status",
                             "document families", "exact, 5-word run, 60% overlap",
                             "drafted by the coding assistant") for s in heldout.SPLITS]
    audit.append(train.audit_row(
        train.version_of(folder, "writer"), "writer_train", as_text(rows), "status", "invented documents and records",
        "exact, 5-word run, 60% overlap; passage word runs"
        + ("; meaning similarity" if embedders else ""),
        f"{len(listed)} rows removed; {share:.0%} generated from calculators; "
        f"{shared} questions shared with other sets"))
    train.write_audit(folder / "01_data_audit.csv", audit)
    return manifest
