import json
import shutil

import pytest

from copilot import heldout_scores
from copilot.datasets import heldout
from copilot.domain.errors import DataError


@pytest.mark.parametrize("role,count", [("router", 390), ("judge", 240), ("writer", 150)])
def test_only_frozen_test_rows_are_read(role, count):
    rows, hashes = heldout_scores.test_rows(role)
    assert len(rows) == count and all(r["split"] == "test" for r in rows)
    assert len({r["id"] for r in rows}) == count
    assert not any("_val" in name for name in hashes)
    if role == "writer":
        assert all(r["facts"] and r["language"] for r in rows)


def test_altered_test_rows_are_refused(tmp_path):
    folder = tmp_path / "heldout"
    shutil.copytree(heldout.HELDOUT_DIR, folder)
    file = folder / "router_test.jsonl"
    file.write_text(file.read_text(encoding="utf-8") + "\n", encoding="utf-8")
    with pytest.raises(DataError, match="differs from its manifest"):
        heldout_scores.test_rows("router", folder)


def test_a_saved_result_on_other_data_is_not_replaced(tmp_path):
    target = heldout_scores.result_file("router", "V0", tmp_path)
    target.write_text(json.dumps({"data": {}}), encoding="utf-8")
    with pytest.raises(DataError, match="not replaced"):
        heldout_scores.run("router", tmp_path, scorer=None)
    assert json.loads(target.read_text(encoding="utf-8")) == {"data": {}}
