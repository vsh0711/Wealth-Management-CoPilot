"""No data row may repeat the wording of a case, beyond the overlaps already reported."""

import json

from copilot import paths
from copilot.datasets import leakage
from copilot.engine import devset

# Found after the sets were frozen and reported in the memo. None is a training row.
REPORTED = {"J-testx-085", "J-testx-086", "J-testx-087", "J-testx-088", "RW-058"}


def rows(path):
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line]


def hits(files) -> set[str]:
    corpus = leakage.Corpus(leakage.use_case_texts() + devset.case_texts())
    found = set()
    for path in files:
        for row in rows(path):
            candidate = leakage.Text(row["id"], row.get("text") or row.get("question"))
            if corpus.check(candidate):
                found.add(row["id"])
    return found


def test_no_training_row_repeats_a_case():
    files = sorted((paths.ROOT / "data" / "train").glob("*_train.jsonl"))
    assert len(files) == 3 and hits(files) == set()


def test_other_sets_overlap_only_where_reported():
    data = paths.ROOT / "data"
    files = [*sorted((data / "heldout").rglob("*.jsonl")),
             *sorted(data.glob("runtime_dev*/requests.jsonl"))]
    assert hits(files) == REPORTED
