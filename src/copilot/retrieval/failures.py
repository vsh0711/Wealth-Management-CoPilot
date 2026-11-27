"""A plain-language report of failed retrievals: what was expected, what came back and why."""

from copilot.retrieval.documents import split_sentences
from copilot.retrieval.evaluate import Outcome, doc_of
from copilot.retrieval.language import DEVANAGARI
from copilot.retrieval.leakage import words
from copilot.retrieval.retrievers import STOPWORDS

# The setup the project uses; its failures are explained in full.
MAIN_SETUP = "R2-routed"


def sentence(index, label: str) -> str:
    doc_id, number = label.split(":s")
    return split_sentences(index.documents[doc_id].body)[int(number) - 1]


def describe(index, chunk_id: str) -> str:
    """A document's ID and title, for a chunk ID or a record ID."""
    doc = index.documents.get(doc_of(chunk_id))
    return f"{doc.doc_id} {doc.title}" if doc else chunk_id.removeprefix("record:")


def cause_of_miss(index, outcome: Outcome, label: str) -> str:
    """An estimate based on position and shared words."""
    if label.startswith("record:"):
        if label in outcome.returned:
            return "Found, but the lookup returns more than 5 records, so it fell below the top 5."
        return "The record was not returned."
    rank = next((i for i, c in enumerate(outcome.labels(10), 1) if label in c), None)
    if rank:
        return f"Found, but too low: position {rank} (only the top 5 count)."
    if DEVANAGARI.search(outcome.question.question):
        return "The question is in Hindi script and the documents are in English."
    title = index.documents[label.split(":")[0]].title
    shared = (set(words(outcome.question.question))
              & set(words(f"{title} {sentence(index, label)}"))) - STOPWORDS
    if not shared:
        return "No words in common with the answer, and meaning search did not bridge the gap."
    return f"Other passages ranked higher. Only shared words: {', '.join(sorted(shared))}."


def failures(index, outcome: Outcome) -> list[dict]:
    """One entry per missing expected item or per result that should have been hidden."""
    found = {label for chunk in outcome.labels(5) for label in chunk}
    problems = []
    for label in outcome.question.relevant:
        if label in found:
            continue
        if label.startswith("record:"):
            expected = label.removeprefix("record:")
        else:
            expected = f'"{sentence(index, label)}" ({label.split(":")[0]})'
        problems.append({"kind": "missed", "expected": expected,
                         "why": cause_of_miss(index, outcome, label)})
    for chunk_id, state in zip(outcome.returned[:5], outcome.states[:5]):
        if doc_of(chunk_id) in outcome.question.forbidden:
            problems.append({"kind": "shown", "expected": None,
                             "why": f"Showed {describe(index, chunk_id)} ({state}), "
                                    "which must not appear here."})
    return problems


def failure_report(split: str, results: dict[str, list[Outcome]], index) -> str:
    failed = {name: {o.question.id: (o, p) for o in outcomes if (p := failures(index, o))}
              for name, outcomes in results.items()}
    out = [f"# Questions that failed: {split}", "",
           "A question fails when the right answer is not in the top 5 results, "
           "or when a document that should be hidden shows up.",
           "The reasons are automatic estimates.", "",
           "## At a glance", "",
           "| Setup | Failed | Showed a hidden or outdated document |", "|---|---|---|"]
    for name, outcomes in results.items():
        shown = sum(any(x["kind"] == "shown" for x in p) for _, p in failed[name].values())
        out.append(f"| {name} | {len(failed[name])} of {len(outcomes)} | {shown} |")

    main = MAIN_SETUP if MAIN_SETUP in results else next(iter(results), None)
    if main is None:
        return "\n".join(out) + "\n"
    out += ["", f"## Our setup ({main}): {len(failed[main])} failed", ""]
    if not failed[main]:
        out += ["Nothing failed.", ""]
    for outcome, problems in failed[main].values():
        q = outcome.question
        out += [f"### {q.id}: {q.question}", ""]
        for problem in problems:
            if problem["expected"]:
                out.append(f"- **Expected:** {problem['expected']}")
            out.append(f"- **Why:** {problem['why']}")
        top = list(dict.fromkeys(describe(index, c) for c in outcome.returned[:3]))
        out += [f"- **Top results instead:** {'; '.join(top) or 'nothing'}", ""]

    questions = {qid: o.question for by_id in failed.values() for qid, (o, _) in by_id.items()}
    if questions:
        names = list(results)
        out += ["## Every failed question, by setup", "",
                "`x` means that setup failed the question.", "",
                "| Question | " + " | ".join(names) + " |",
                "|---|" + "---|" * len(names)]
        for qid in sorted(questions):
            text = questions[qid].question.replace("|", "/")
            marks = " | ".join("x" if qid in failed[n] else "" for n in names)
            out.append(f"| {qid}: {text} | {marks} |")
    return "\n".join(out) + "\n"
