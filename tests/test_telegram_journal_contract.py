from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor

import pytest

from services.telegram import journal as journal_module
from services.telegram.journal import JournalEntry
from services.telegram.journal_store import JournalStore, JournalStoreError


def _entry(symbol: str) -> JournalEntry:
    return JournalEntry(
        symbol=symbol,
        side="BUY",
        entry=100.0,
        stop_loss=95.0,
        take_profit=105.0,
    )


def test_add_and_list_preserve_newest_first_order(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(journal_module, "_STORE", JournalStore(str(tmp_path / "journal.json")))

    journal_module.add_entry(11, _entry("EURUSD"))
    journal_module.add_entry(11, _entry("GBPUSD"))

    entries = journal_module.list_entries(11)
    assert [entry.symbol for entry in entries] == ["GBPUSD", "EURUSD"]


def test_journal_order_survives_reload_between_store_instances(tmp_path, monkeypatch) -> None:
    path = str(tmp_path / "journal.json")
    first = JournalStore(path)
    monkeypatch.setattr(journal_module, "_STORE", first)

    journal_module.add_entry(12, _entry("EURUSD"))
    journal_module.add_entry(12, _entry("USDJPY"))

    monkeypatch.setattr(journal_module, "_STORE", JournalStore(path))
    assert [entry.symbol for entry in journal_module.list_entries(12)] == ["USDJPY", "EURUSD"]


def test_close_entry_updates_selected_entry_without_reordering(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(journal_module, "_STORE", JournalStore(str(tmp_path / "journal.json")))

    journal_module.add_entry(13, _entry("EURUSD"))
    journal_module.add_entry(13, _entry("GBPUSD"))

    closed = journal_module.close_entry(13, 0, "TP1")
    entries = journal_module.list_entries(13)

    assert closed.symbol == "GBPUSD"
    assert closed.status == "CLOSED"
    assert closed.result == "TP1"
    assert closed.exit_price == 105.0
    assert closed.pnl == 5.0
    assert [entry.symbol for entry in entries] == ["GBPUSD", "EURUSD"]
    assert entries[0].status == "CLOSED"
    assert entries[0].result == "TP1"


def test_close_entry_rejects_invalid_index(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(journal_module, "_STORE", JournalStore(str(tmp_path / "journal.json")))

    with pytest.raises(IndexError, match="journal entry not found"):
        journal_module.close_entry(14, 0, "TP1")


def test_concurrent_adds_do_not_lose_journal_entries(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(journal_module, "_STORE", JournalStore(str(tmp_path / "journal.json")))

    with ThreadPoolExecutor(max_workers=8) as executor:
        list(executor.map(lambda index: journal_module.add_entry(15, _entry(f"PAIR{index}")), range(40)))

    entries = journal_module.list_entries(15, limit=100)
    assert len(entries) == 40
    assert {entry.symbol for entry in entries} == {f"PAIR{index}" for index in range(40)}


def test_corrupt_store_fails_closed_without_overwriting_data(tmp_path) -> None:
    path = tmp_path / "journal.json"
    original = "{not-valid-json"
    path.write_text(original, encoding="utf-8")
    store = JournalStore(str(path))

    with pytest.raises(JournalStoreError, match="unable to read journal store"):
        store.add(16, {"symbol": "EURUSD"})

    assert path.read_text(encoding="utf-8") == original


def test_corrupt_store_is_not_reported_as_empty(tmp_path) -> None:
    path = tmp_path / "journal.json"
    path.write_text("[broken", encoding="utf-8")
    store = JournalStore(str(path))

    with pytest.raises(JournalStoreError, match="unable to read journal store"):
        store.list(17)


@pytest.mark.parametrize(
    "payload",
    [
        "[]",
        "null",
        '{"16": "not-a-list"}',
        '{"16": ["not-an-entry-object"]}',
    ],
)
def test_structurally_invalid_store_fails_closed(tmp_path, payload) -> None:
    path = tmp_path / "journal.json"
    path.write_text(payload, encoding="utf-8")
    store = JournalStore(str(path))

    with pytest.raises(JournalStoreError, match="invalid journal store structure"):
        store.list(16)

    assert path.read_text(encoding="utf-8") == payload


@pytest.mark.parametrize(
    "payload",
    [
        '{"18": [{"symbol": "EURUSD"}]}',
        '{"18": [{"symbol": "EURUSD", "side": "BUY", "entry": "100", "stop_loss": 95, "take_profit": 105}]}',
        '{"18": [{"symbol": "EURUSD", "side": "BUY", "entry": 100, "stop_loss": 95, "take_profit": 105, "unexpected": true}]}',
    ],
)
def test_invalid_entry_schema_fails_closed(tmp_path, monkeypatch, payload) -> None:
    path = tmp_path / "journal.json"
    path.write_text(payload, encoding="utf-8")
    monkeypatch.setattr(journal_module, "_STORE", JournalStore(str(path)))

    with pytest.raises(JournalStoreError, match="invalid journal entry structure"):
        journal_module.list_entries(18)

    assert path.read_text(encoding="utf-8") == payload


def test_legacy_entry_without_optional_fields_uses_dataclass_defaults(tmp_path, monkeypatch) -> None:
    path = tmp_path / "journal.json"
    payload = '{"19": [{"symbol": "EURUSD", "side": "BUY", "entry": 100, "stop_loss": 95, "take_profit": 105}]}'
    path.write_text(payload, encoding="utf-8")
    monkeypatch.setattr(journal_module, "_STORE", JournalStore(str(path)))

    entries = journal_module.list_entries(19)

    assert len(entries) == 1
    assert entries[0].notes == ""
    assert entries[0].status == "OPEN"
    assert entries[0].result is None
    assert entries[0].created_at == ""


def test_close_entry_calculates_short_trade_loss_and_updates_newest_first(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(journal_module, "_STORE", JournalStore(str(tmp_path / "journal.json")))
    journal_module.add_entry(20, JournalEntry(
        symbol="EURUSD", side="BUY", entry=1.1000, stop_loss=1.0950, take_profit=1.1100
    ))
    journal_module.add_entry(20, JournalEntry(
        symbol="GBPUSD", side="SELL", entry=1.2500, stop_loss=1.2550, take_profit=1.2400
    ))

    closed = journal_module.close_entry(20, 0, "SL")
    stats = journal_module.journal_stats(20)

    assert closed.symbol == "GBPUSD"
    assert closed.exit_price == 1.2550
    assert closed.pnl == pytest.approx(-0.005)
    assert stats["open"] == 1
    assert stats["closed"] == 1
    assert stats["wins"] == 0
    assert stats["losses"] == 1
    assert stats["win_rate"] == 0.0


def test_manual_close_without_exit_price_is_not_counted_as_measured_pnl(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(journal_module, "_STORE", JournalStore(str(tmp_path / "journal.json")))
    journal_module.add_entry(21, _entry("EURUSD"))

    closed = journal_module.close_entry(21, 0, "MANUAL")
    stats = journal_module.journal_stats(21)

    assert closed.status == "CLOSED"
    assert closed.exit_price is None
    assert closed.pnl is None
    assert stats["closed"] == 1
    assert stats["measured"] == 0
    assert stats["win_rate"] == 0.0


def test_journal_formatter_supports_english_and_realized_pnl(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(journal_module, "_STORE", JournalStore(str(tmp_path / "journal.json")))
    journal_module.add_entry(22, _entry("EURUSD"))
    journal_module.close_entry(22, 0, "TP")

    english = journal_module.format_journal(22, language="en")
    persian = journal_module.format_journal(22, language="fa")

    assert "Trading Journal" in english
    assert "P/L" in english
    assert "ژورنال معاملات" in persian


def test_close_entry_rejects_stale_display_token(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(journal_module, "_STORE", JournalStore(str(tmp_path / "journal.json")))
    first = journal_module.add_entry(23, _entry("EURUSD"))
    token = journal_module.journal_entry_token(23, first)
    journal_module.add_entry(23, _entry("GBPUSD"))

    with pytest.raises(ValueError, match="entry changed"):
        journal_module.close_entry(23, 0, "TP", expected_token=token)

    assert journal_module.list_entries(23)[0].symbol == "GBPUSD"
    assert journal_module.list_entries(23)[0].status == "OPEN"


def test_journal_tracks_and_closes_second_and_third_targets(tmp_path, monkeypatch):
    monkeypatch.setattr(journal_module, "_STORE", JournalStore(str(tmp_path / "journal.json")))
    journal_module.add_entry(24, JournalEntry(
        symbol="EURUSD",
        side="BUY",
        entry=1.1000,
        stop_loss=1.0950,
        take_profit=1.1050,
        take_profit_2=1.1100,
        take_profit_3=1.1150,
    ))

    closed = journal_module.close_entry(24, 0, "TP3")

    assert closed.exit_price == 1.1150
    assert closed.pnl == pytest.approx(0.0150)
    assert "TP2 1.11" in journal_module.format_journal(24, language="en")
    assert "TP3 1.115" in journal_module.format_journal(24, language="en")


def test_legacy_journal_records_default_missing_secondary_targets(tmp_path, monkeypatch):
    store = JournalStore(str(tmp_path / "journal.json"))
    monkeypatch.setattr(journal_module, "_STORE", store)
    store.replace(25, [{
        "symbol": "EURUSD",
        "side": "BUY",
        "entry": 1.1,
        "stop_loss": 1.09,
        "take_profit": 1.12,
        "notes": "",
        "status": "OPEN",
        "result": None,
        "created_at": "",
    }])

    restored = journal_module.list_entries(25)[0]
    assert restored.take_profit_2 is None
    assert restored.take_profit_3 is None
    token = journal_module.journal_entry_token(25, restored)
    closed = journal_module.close_entry(25, 0, "MANUAL", expected_token=token)
    assert closed.status == "CLOSED"
