from __future__ import annotations

import asyncio
from dataclasses import dataclass

import services.telegram.tracker as tracker_module
from services.telegram.tracker import (
    ACTIVE_TRACKS,
    list_tracking,
    refresh_tracking,
    stop_tracking,
    track_report,
)


@dataclass
class Report:
    signal: str
    entry_price: float | None = 100.0
    stop_loss: float | None = 95.0
    take_profit_1: float | None = 105.0
    take_profit_2: float | None = 110.0
    take_profit_3: float | None = 115.0


@dataclass
class Candle:
    high: float
    low: float
    close: float


class FakeMarketData:
    def __init__(self, candles: list[Candle]) -> None:
        self.candles = candles

    async def get_candles_list(self, symbol: str, timeframe: str, limit: int):
        return self.candles


def setup_function() -> None:
    ACTIVE_TRACKS.clear()


def teardown_function() -> None:
    ACTIVE_TRACKS.clear()


async def collect_notification(notifications: list[str], message: str) -> None:
    notifications.append(message)


def _patch_stable_buy_analysis(monkeypatch) -> None:
    class FakeEngine:
        def __init__(self, **kwargs) -> None:
            self.market_data = kwargs["market_data"]

        async def analyze(self, candles, *, symbol: str, timeframe: str):
            return Report("BUY")

    monkeypatch.setattr(tracker_module, "MarketAwareAnalysisEngine", FakeEngine)


def test_track_report_replaces_same_user_symbol_timeframe_and_lists_it() -> None:
    first = track_report(1, "EURUSD", "M15", Report("BUY"))
    second = track_report(1, "EURUSD", "M15", Report("SELL"))

    assert first is not second
    assert list_tracking(1) == [second]
    assert list_tracking(2) == []


def test_stop_tracking_removes_existing_track_and_is_idempotent() -> None:
    track_report(1, "EURUSD", "M15", Report("BUY"))

    assert stop_tracking(1, "EURUSD", "M15") is True
    assert stop_tracking(1, "EURUSD", "M15") is False
    assert list_tracking(1) == []


def test_refresh_tracking_stops_buy_when_stop_loss_is_touched(monkeypatch) -> None:
    _patch_stable_buy_analysis(monkeypatch)
    item = track_report(1, "EURUSD", "M15", Report("BUY"))
    notifications: list[str] = []

    result = asyncio.run(
        refresh_tracking(
            item,
            lambda message: collect_notification(notifications, message),
            FakeMarketData([Candle(high=101.0, low=94.0, close=96.0)]),
        )
    )

    assert result.status == "STOPPED"
    assert notifications and "حد ضرر لمس شد" in notifications[0]
    assert list_tracking(1) == []


def test_refresh_tracking_keeps_tracking_after_tp1_and_completes_after_tp3(monkeypatch) -> None:
    _patch_stable_buy_analysis(monkeypatch)
    item = track_report(1, "EURUSD", "M15", Report("BUY"))
    notifications: list[str] = []

    first = asyncio.run(
        refresh_tracking(
            item,
            lambda message: collect_notification(notifications, message),
            FakeMarketData([Candle(high=106.0, low=99.0, close=105.5)]),
        )
    )
    assert first.status == "PARTIAL_TARGET"
    assert first.reached_targets == ["TP1"]
    assert list_tracking(1) == [item]

    second = asyncio.run(
        refresh_tracking(
            item,
            lambda message: collect_notification(notifications, message),
            FakeMarketData([Candle(high=111.0, low=106.0, close=110.5)]),
        )
    )
    assert second.status == "PARTIAL_TARGET"
    assert second.reached_targets == ["TP1", "TP2"]
    assert list_tracking(1) == [item]

    third = asyncio.run(
        refresh_tracking(
            item,
            lambda message: collect_notification(notifications, message),
            FakeMarketData([Candle(high=116.0, low=111.0, close=115.5)]),
        )
    )
    assert third.status == "TARGET_REACHED"
    assert third.reached_targets == ["TP1", "TP2", "TP3"]
    assert list_tracking(1) == []
    assert len(notifications) == 3


def test_refresh_tracking_records_all_targets_crossed_in_one_candle(monkeypatch) -> None:
    _patch_stable_buy_analysis(monkeypatch)
    item = track_report(1, "EURUSD", "M15", Report("BUY"))
    notifications: list[str] = []

    result = asyncio.run(
        refresh_tracking(
            item,
            lambda message: collect_notification(notifications, message),
            FakeMarketData([Candle(high=111.0, low=99.0, close=110.5)]),
        )
    )

    assert result.status == "PARTIAL_TARGET"
    assert result.reached_targets == ["TP1", "TP2"]
    assert "TP1، TP2" in notifications[0]
    assert list_tracking(1) == [item]


def test_refresh_tracking_records_signal_change_and_updates_timestamp(monkeypatch) -> None:
    item = track_report(1, "EURUSD", "M15", Report("BUY"))
    notifications: list[str] = []

    class FakeEngine:
        def __init__(self, **kwargs) -> None:
            self.market_data = kwargs["market_data"]

        async def analyze(self, candles, *, symbol: str, timeframe: str):
            return Report("SELL")

    monkeypatch.setattr(tracker_module, "MarketAwareAnalysisEngine", FakeEngine)

    result = asyncio.run(
        refresh_tracking(
            item,
            lambda message: collect_notification(notifications, message),
            FakeMarketData([Candle(high=101.0, low=99.0, close=100.5)]),
        )
    )

    assert result.last_signal == "SELL"
    assert result.status == "CHANGED"
    assert result.updated_at
    assert notifications and "سیگنال فعلی" in notifications[0]
    assert list_tracking(1) == [item]


def test_track_report_records_creation_event(monkeypatch):
    import services.telegram.tracker as tracker
    class FakeStore:
        def save_all(self, data):
            self.data = data
        def load_all(self):
            return {}
    monkeypatch.setattr(tracker, "_STORE", FakeStore())
    tracker.ACTIVE_TRACKS.clear()
    report = type("Report", (), {
        "signal": "BUY", "entry_price": 100.0, "stop_loss": 95.0,
        "take_profit_1": 105.0, "take_profit_2": 110.0, "take_profit_3": 115.0,
    })()
    item = tracker.track_report(7, "EURUSD", "M15", report)
    assert item.events
    assert item.events[0]["type"] == "CREATED"
    assert item.reached_targets == []


def test_refresh_tracking_preserves_partial_target_state_without_repeating_events(monkeypatch) -> None:
    _patch_stable_buy_analysis(monkeypatch)
    item = track_report(1, "EURUSD", "M15", Report("BUY"))
    notifications: list[str] = []

    asyncio.run(
        refresh_tracking(
            item,
            lambda message: collect_notification(notifications, message),
            FakeMarketData([Candle(high=106.0, low=99.0, close=105.5)]),
        )
    )
    result = asyncio.run(
        refresh_tracking(
            item,
            lambda message: collect_notification(notifications, message),
            FakeMarketData([Candle(high=108.0, low=106.0, close=107.0)]),
        )
    )

    assert result.status == "PARTIAL_TARGET"
    assert result.reached_targets == ["TP1"]
    assert len(notifications) == 1
    assert list_tracking(1) == [item]


def test_refresh_tracking_retires_invalidated_setup_after_notification(monkeypatch) -> None:
    item = track_report(1, "EURUSD", "M15", Report("BUY"))
    notifications: list[str] = []

    class FakeEngine:
        def __init__(self, **kwargs) -> None:
            self.market_data = kwargs["market_data"]

        async def analyze(self, candles, *, symbol: str, timeframe: str):
            return Report("WAIT", entry_price=None, stop_loss=None,
                          take_profit_1=None, take_profit_2=None, take_profit_3=None)

    monkeypatch.setattr(tracker_module, "MarketAwareAnalysisEngine", FakeEngine)
    result = asyncio.run(
        refresh_tracking(
            item,
            lambda message: collect_notification(notifications, message),
            FakeMarketData([Candle(high=101.0, low=99.0, close=100.5)]),
        )
    )

    assert result.status == "INVALIDATED"
    assert notifications and "سیگنال فعلی" in notifications[0]
    assert list_tracking(1) == []
