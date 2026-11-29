"""Balance and drift figures."""

from copilot import data_quality, paths


def test_distance_is_zero_for_the_same_mix_and_one_for_none_shared():
    assert data_quality.distance({"a": 0.5, "b": 0.5}, {"a": 0.5, "b": 0.5}) == 0
    assert data_quality.distance({"a": 1.0}, {"b": 1.0}) == 1


def test_every_field_of_every_model_is_measured_and_shares_add_up():
    balance, drift = data_quality.measure(paths.ROOT / "data")
    wanted = {(m, f) for m, fields in data_quality.HEADS.items() for f in fields}
    assert {(r["model"], r["field"]) for r in drift} == wanted
    total: dict = {}
    for row in balance:
        key = row["model"], row["set"], row["field"]
        total[key] = total.get(key, 0) + row["share"]
    assert all(abs(v - 1) < 0.01 for v in total.values())
    assert all(0 <= r[k] <= 1 for r in drift
               for k in ("train_to_validation", "train_to_test", "v1_to_v2"))
