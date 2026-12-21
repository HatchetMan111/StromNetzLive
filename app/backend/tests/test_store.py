from __future__ import annotations

from stromnetz_live.store import Store


def test_store_success_and_failure_keeps_payload(tmp_path):
    store = Store(tmp_path / "state.db")
    store.init_schema()
    store.save_success("power", {"a": 1}, 1000.0)
    entry = store.get("power")
    assert entry["ok"] is True
    assert entry["payload"] == {"a": 1}
    assert entry["updated_unix"] == 1000.0
    assert entry["error"] is None

    store.save_failure("power", "HTTP 500", 1100.0)
    failed = store.get("power")
    assert failed["ok"] is False
    assert failed["payload"] == {"a": 1}
    assert failed["updated_unix"] == 1000.0
    assert failed["last_attempt_unix"] == 1100.0
    assert failed["error"] == "HTTP 500"


def test_store_failure_without_prior_success(tmp_path):
    store = Store(tmp_path / "state.db")
    store.init_schema()
    store.save_failure("freq", "timeout", 1234.0)
    entry = store.get("freq")
    assert entry["ok"] is False
    assert entry["payload"] == {}
    assert entry["updated_unix"] is None
    assert store.get("unbekannt") is None


def test_store_get_all(tmp_path):
    store = Store(tmp_path / "state.db")
    store.init_schema()
    store.save_success("power", {"x": 1}, 10.0)
    store.save_success("freq", {"y": 2}, 20.0)
    all_entries = store.get_all()
    assert set(all_entries) == {"power", "freq"}
    assert all_entries["freq"]["payload"] == {"y": 2}
