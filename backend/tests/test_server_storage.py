import sqlite3

import pytest

from prices_analyzer import database
from prices_analyzer.server.migration import import_legacy
from prices_analyzer.server.normalization import normalize_card
from prices_analyzer.server.schemas import Card, WatchInput
from prices_analyzer.server.storage import Store


@pytest.fixture
def store(tmp_path):
    storage = Store(tmp_path / "new.sqlite3")
    storage.initialize()
    return storage


def sample(price="100 RUB", quantity=None):
    return normalize_card(
        Card(name="Paper", price=price, quantity=quantity, price_unit="pcs"), "https://example.com/paper"
    )


def test_history_missing_values_idempotency_and_keys(store):
    source = store.source("Test", "https://example.com/")
    first = store.save_observation(source["id"], None, sample(), "2026-01-01T00:00:00Z")
    store.save_observation(source["id"], None, sample(None), "2026-01-02T00:00:00Z")
    offer = store.one("offers", first["id"])
    assert offer["price"] == "100" and offer["quantity"] is None
    assert store.history(first["id"])[1]["price"] is None
    repeated = store.save_observation(source["id"], None, sample(None), "2026-01-02T03:00:00+03:00")
    assert repeated["duplicate"]
    store.save_observation(source["id"], None, sample("0 RUB", "0"), "2026-01-03T00:00:00Z")
    assert store.one("offers", first["id"])["price"] == "0"
    assert len(store.rows("SELECT * FROM offers")) == 1
    store.initialize()
    assert len(store.history(first["id"])) == 3
    with store.connection() as conn:
        assert conn.execute("PRAGMA foreign_keys").fetchone()[0] == 1
        assert conn.execute("PRAGMA integrity_check").fetchone()[0] == "ok"


def test_conflicting_observation_rolls_back(store):
    source = store.source("Test", "https://example.com/")
    store.save_observation(source["id"], None, sample(), "2026-01-01T00:00:00Z")
    with pytest.raises(ValueError, match="Conflicting observation"):
        store.save_observation(source["id"], None, sample("200 RUB"), "2026-01-01T00:00:00Z")
    assert store.rows("SELECT price FROM offers")[0]["price"] == "100"


def test_duplicate_runs_and_watchlist(store):
    source = store.source("Test", "https://example.com/")
    store.create_run(source["id"])
    with pytest.raises(sqlite3.IntegrityError):
        store.create_run(source["id"])
    offer = store.save_observation(source["id"], None, sample())
    watch = store.watch(
        WatchInput(offer_id=offer["id"], target_price="90", target_currency="RUB").model_dump(mode="json")
    )
    assert watch["target_price"] == "90"
    with pytest.raises(sqlite3.IntegrityError):
        store.watch(WatchInput(offer_id=offer["id"]).model_dump(mode="json"))


def test_legacy_migration_preserves_data_and_backups(tmp_path, records):
    legacy = tmp_path / "legacy.sqlite3"
    database.initialize(legacy)
    database.save(legacy, records)
    before = legacy.read_bytes()
    store = Store(tmp_path / "new.sqlite3")
    result = import_legacy(store, legacy)
    assert result["observations"] == 8
    assert legacy.read_bytes() == before
    assert len(list(tmp_path.glob("legacy.sqlite3.backup-*"))) == 1
    assert len(store.rows("SELECT * FROM offers")) == 7
    assert len(store.rows("SELECT * FROM products")) == 3
    assert len(store.rows("SELECT * FROM offer_history")) == 8
    assert all(row["quantity"] is None for row in store.rows("SELECT * FROM offers"))
    assert import_legacy(store, legacy)["already_imported"]
    with pytest.raises(ValueError, match="Legacy database"):
        Store(legacy).initialize()


def test_different_sources_do_not_merge_same_names(store):
    for index in range(2):
        source = store.source(str(index), f"https://example.com/{index}")
        store.save_observation(source["id"], None, sample())
    assert len(store.rows("SELECT * FROM products")) == 2
