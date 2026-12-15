from __future__ import annotations

from dataclasses import dataclass, asdict
from datetime import datetime, timezone
import hashlib
import html
import math
from typing import Any

from .journal_store import JournalStore, JournalStoreError


@dataclass
class JournalEntry:
    symbol: str
    side: str
    entry: float | None
    stop_loss: float | None
    take_profit: float | None
    notes: str = ""
    status: str = "OPEN"
    result: str | None = None
    created_at: str = ""
    exit_price: float | None = None
    pnl: float | None = None
    closed_at: str = ""
    # Appended to preserve the original positional constructor contract.
    take_profit_2: float | None = None
    take_profit_3: float | None = None


_STORE = JournalStore()
_ENTRY_FIELDS = {"symbol", "side", "entry", "stop_loss", "take_profit", "take_profit_2", "take_profit_3", "notes", "status", "result", "created_at", "exit_price", "pnl", "closed_at"}
_REQUIRED_ENTRY_FIELDS = {"symbol", "side", "entry", "stop_loss", "take_profit"}


def _to_entry(item: dict) -> JournalEntry:
    """Validate persisted entry data before constructing the domain object."""
    if not isinstance(item, dict):
        raise JournalStoreError("invalid journal entry structure")
    if not _REQUIRED_ENTRY_FIELDS.issubset(item) or set(item) - _ENTRY_FIELDS:
        raise JournalStoreError("invalid journal entry structure")
    normalized = dict(item)
    normalized.setdefault("take_profit_2", None)
    normalized.setdefault("take_profit_3", None)
    normalized.setdefault("notes", "")
    normalized.setdefault("status", "OPEN")
    normalized.setdefault("result", None)
    normalized.setdefault("created_at", "")
    normalized.setdefault("exit_price", None)
    normalized.setdefault("pnl", None)
    normalized.setdefault("closed_at", "")
    if not isinstance(normalized["symbol"], str) or not isinstance(normalized["side"], str):
        raise JournalStoreError("invalid journal entry structure")
    if any(value is not None and (isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(float(value))) for value in (normalized["entry"], normalized["stop_loss"], normalized["take_profit"], normalized["take_profit_2"], normalized["take_profit_3"], normalized["exit_price"], normalized["pnl"])):
        raise JournalStoreError("invalid journal entry structure")
    if not isinstance(normalized["notes"], str) or not isinstance(normalized["status"], str):
        raise JournalStoreError("invalid journal entry structure")
    if normalized["result"] is not None and not isinstance(normalized["result"], str):
        raise JournalStoreError("invalid journal entry structure")
    if not isinstance(normalized["created_at"], str) or not isinstance(normalized["closed_at"], str):
        raise JournalStoreError("invalid journal entry structure")
    return JournalEntry(**normalized)


def _load(user_id: int) -> list[JournalEntry]:
    return [_to_entry(item) for item in reversed(_STORE.list(user_id, limit=1000))]


def _save(user_id: int, entries: list[JournalEntry]) -> None:
    _STORE.replace(user_id, [asdict(item) for item in entries])


def add_entry(user_id: int, entry: JournalEntry) -> JournalEntry:
    if not entry.created_at:
        entry.created_at = datetime.now(timezone.utc).isoformat()
    _STORE.add(user_id, asdict(entry))
    return entry


def list_entries(user_id: int, limit: int = 10) -> list[JournalEntry]:
    entries = _load(user_id)
    return list(reversed(entries))[:limit]


def journal_entry_token(user_id: int, entry: JournalEntry | dict[str, Any]) -> str:
    """Return a short stable identity token for a Telegram close action."""
    values = asdict(entry) if isinstance(entry, JournalEntry) else entry
    defaults = {"take_profit_2": None, "take_profit_3": None, "created_at": ""}
    identity = "|".join(str(values.get(key, defaults.get(key, ""))) for key in (
        "symbol", "side", "entry", "stop_loss", "take_profit", "take_profit_2", "take_profit_3", "created_at"
    ))
    return hashlib.sha256(f"{user_id}|{identity}".encode("utf-8")).hexdigest()[:10]


def close_entry(
    user_id: int,
    index: int,
    result: str,
    exit_price: float | None = None,
    *,
    expected_token: str | None = None,
) -> JournalEntry:
    """Close the newest-first entry selected in the Telegram journal."""
    normalized_result = str(result).strip().upper()
    if normalized_result not in {"TP", "TP1", "TP2", "TP3", "SL", "MANUAL"}:
        raise ValueError("result must be TP, TP1, TP2, TP3, SL, or MANUAL")
    if exit_price is not None and (
        isinstance(exit_price, bool) or not isinstance(exit_price, (int, float)) or not math.isfinite(float(exit_price))
    ):
        raise TypeError("exit_price must be a number or None")

    def _close(item: dict) -> dict:
        if expected_token is not None and journal_entry_token(user_id, item) != expected_token:
            raise ValueError("journal entry changed after the close menu was displayed")
        if str(item.get("status", "OPEN")).upper() != "OPEN":
            raise ValueError("journal entry is already closed")
        resolved_exit = exit_price
        if resolved_exit is None and normalized_result in {"TP", "TP1"}:
            resolved_exit = item.get("take_profit_1", item.get("take_profit"))
        elif resolved_exit is None and normalized_result == "TP2":
            resolved_exit = item.get("take_profit_2")
        elif resolved_exit is None and normalized_result == "TP3":
            resolved_exit = item.get("take_profit_3")
        elif resolved_exit is None and normalized_result == "SL":
            resolved_exit = item.get("stop_loss")
        entry = item.get("entry")
        side = str(item.get("side", "")).upper()
        pnl = None
        if resolved_exit is not None and entry is not None:
            pnl = float(resolved_exit) - float(entry)
            if side in {"SELL", "STRONG_SELL"}:
                pnl = -pnl
        item["status"] = "CLOSED"
        item["result"] = normalized_result
        item["exit_price"] = resolved_exit
        item["pnl"] = pnl
        item["closed_at"] = datetime.now(timezone.utc).isoformat()
        return item

    return _to_entry(_STORE.update_newest_at(user_id, index, _close))


def journal_stats(user_id: int) -> dict[str, int | float]:
    entries = list_entries(user_id, limit=1000)
    closed = [entry for entry in entries if entry.status.upper() == "CLOSED"]
    measured = [entry for entry in closed if entry.pnl is not None]
    wins = sum(1 for entry in measured if entry.pnl > 0)
    losses = sum(1 for entry in measured if entry.pnl < 0)
    breakeven = sum(1 for entry in measured if entry.pnl == 0)
    return {
        "total": len(entries),
        "open": sum(1 for entry in entries if entry.status.upper() == "OPEN"),
        "closed": len(closed),
        "measured": len(measured),
        "wins": wins,
        "losses": losses,
        "breakeven": breakeven,
        "win_rate": round((wins / len(measured)) * 100, 2) if measured else 0.0,
        "realized_points": round(sum(float(entry.pnl) for entry in measured), 8),
    }


def format_journal(user_id: int, limit: int = 10, language: str = "fa") -> str:
    entries = list_entries(user_id, limit)
    if not entries:
        return (
            "📒 <b>Trading Journal</b>\n\nNo trades have been recorded yet."
            if language == "en"
            else "📒 <b>ژورنال معاملات</b>\n\nهنوز معامله‌ای ثبت نشده است."
        )
    lines = ["📒 <b>Trading Journal</b>" if language == "en" else "📒 <b>ژورنال معاملات</b>", ""]
    for number, entry in enumerate(entries, 1):
        symbol = html.escape(entry.symbol, quote=False)
        side = html.escape(entry.side, quote=False)
        result = html.escape(str(entry.result or entry.status), quote=False)
        pnl = "—" if entry.pnl is None else f"{entry.pnl:+.5f}"
        targets = (
            f"TP1 {entry.take_profit if entry.take_profit is not None else '—'} | "
            f"TP2 {entry.take_profit_2 if entry.take_profit_2 is not None else '—'} | "
            f"TP3 {entry.take_profit_3 if entry.take_profit_3 is not None else '—'}"
        )
        if language == "en":
            lines.append(
                f"{number}. <b>{symbol}</b> {side} | Entry {entry.entry if entry.entry is not None else '—'} | "
                f"SL {entry.stop_loss if entry.stop_loss is not None else '—'} | {targets} | {result} | P/L {pnl}"
            )
        else:
            lines.append(
                f"{number}. <b>{symbol}</b> {side} | "
                f"ورود {entry.entry if entry.entry is not None else '—'} | "
                f"SL {entry.stop_loss if entry.stop_loss is not None else '—'} | {targets} | {result} | P/L {pnl}"
            )
    return "\n".join(lines)


def export_entries(user_id: int) -> list[dict[str, Any]]:
    return [asdict(entry) for entry in list_entries(user_id, limit=1000)]


__all__ = ["JournalEntry", "add_entry", "list_entries", "close_entry", "journal_entry_token", "journal_stats", "format_journal", "export_entries"]
