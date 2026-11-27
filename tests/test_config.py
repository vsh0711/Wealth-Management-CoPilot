from datetime import date

import pytest

from copilot import paths
from copilot.config import ConfigError, load_settings

VALID = {
    "reference_date": "2026-11-27",
    "threads": "4",
    "ram_cap_gb": "6.0",
    "disk_budget_gb": "10.0",
    "seed": "42",
    "hosted_provider": '"none"',
}


def write(tmp_path, values):
    file = tmp_path / "settings.toml"
    file.write_text("".join(f"{k} = {v}\n" for k, v in values.items()), encoding="utf-8")
    return file


def test_shipped_settings_match_approved_decisions():
    s = load_settings()
    assert s.reference_date == date(2026, 11, 27)
    assert (s.threads, s.ram_cap_gb, s.disk_budget_gb) == (4, 6.0, 10.0)
    assert s.hosted_provider == "none"


def test_reference_date_can_be_overridden():
    assert load_settings(reference_date=date(2026, 10, 31)).reference_date == date(2026, 10, 31)


def test_override_does_not_change_the_file():
    before = paths.SETTINGS_FILE.read_bytes()
    load_settings(reference_date=date(2026, 1, 1))
    assert paths.SETTINGS_FILE.read_bytes() == before


@pytest.mark.parametrize(
    "key, value",
    [
        ("threads", "0"),
        ("threads", "5"),
        ("threads", "2.5"),
        ("threads", "true"),
        ("ram_cap_gb", "6.5"),
        ("ram_cap_gb", "0"),
        ("ram_cap_gb", "nan"),
        ("ram_cap_gb", '"6"'),
        ("disk_budget_gb", "11"),
        ("seed", "-1"),
        ("seed", "4294967296"),
        ("reference_date", '"2026-11-27"'),
        ("reference_date", "2026-11-27T10:00:00"),
        ("hosted_provider", '"openai"'),
    ],
)
def test_bad_value_is_rejected(tmp_path, key, value):
    with pytest.raises(ConfigError, match=key):
        load_settings(write(tmp_path, {**VALID, key: value}))


def test_missing_key_is_rejected(tmp_path):
    values = {k: v for k, v in VALID.items() if k != "seed"}
    with pytest.raises(ConfigError, match="seed"):
        load_settings(write(tmp_path, values))


def test_unknown_key_is_rejected(tmp_path):
    with pytest.raises(ConfigError, match="thread_count"):
        load_settings(write(tmp_path, {**VALID, "thread_count": "4"}))


def test_missing_file_is_rejected(tmp_path):
    with pytest.raises(ConfigError, match="not found"):
        load_settings(tmp_path / "absent.toml")


@pytest.mark.parametrize("content", [b"threads = = 4", b"\xff\xfe bad bytes"])
def test_unreadable_file_is_rejected(tmp_path, content):
    file = tmp_path / "settings.toml"
    file.write_bytes(content)
    with pytest.raises(ConfigError, match="invalid TOML"):
        load_settings(file)
