from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path
from threading import Lock
from typing import Callable


class JournalStoreError(RuntimeError):
    """Raised when the persisted journal cannot be read safely."""


class JournalStore:
    """Small dependency-free persistent journal store suitable for Railway volumes."""

    def __init__(self, path: str = "data/journal.json"):
        self.path = Path(path)
        self._lock = Lock()

    def _read(self) -> dict:
        if not self.path.exists():
            return {}
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as error:
            # Never treat a read failure or corrupted JSON as an empty journal:
            # a subsequent write would otherwise silently discard persisted data.
            raise JournalStoreError(f"unable to read journal store: {self.path}") from error
        if not isinstance(data, dict):
            raise JournalStoreError(f"invalid journal store structure: {self.path}")
        for user_id, entries in data.items():
            if not isinstance(user_id, str) or not isinstance(entries, list):
                raise JournalStoreError(f"invalid journal store structure: {self.path}")
            if not all(isinstance(entry, dict) for entry in entries):
                raise JournalStoreError(f"invalid journal store structure: {self.path}")
        return data

    def _write(self, data: dict) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        payload = json.dumps(data, ensure_ascii=False, indent=2)
        fd, temp_name = tempfile.mkstemp(
            prefix=f".{self.path.name}.",
            suffix=".tmp",
            dir=self.path.parent,
        )
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                handle.write(payload)
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(temp_name, self.path)
        finally:
            try:
                os.unlink(temp_name)
            except FileNotFoundError:
                pass

    def add(self, user_id: int, entry: dict) -> None:
        with self._lock:
            data = self._read()
            data.setdefault(str(user_id), []).append(entry)
            self._write(data)

    def list(self, user_id: int, limit: int = 20) -> list[dict]:
        with self._lock:
            data = self._read()
            return list(reversed(data.get(str(user_id), [])))[:limit]

    def replace(self, user_id: int, entries: list[dict]) -> None:
        with self._lock:
            data = self._read()
            data[str(user_id)] = entries
            self._write(data)

    def update_at(self, user_id: int, index: int, updater: Callable[[dict], dict]) -> dict:
        """Atomically update one chronological entry and return the stored value."""
        with self._lock:
            data = self._read()
            entries = data.get(str(user_id), [])
            if index < 0 or index >= len(entries):
                raise IndexError("journal entry not found")
            updated = updater(dict(entries[index]))
            entries[index] = updated
            data[str(user_id)] = entries
            self._write(data)
            return dict(updated)

    def update_newest_at(self, user_id: int, index: int, updater: Callable[[dict], dict]) -> dict:
        """Atomically update an entry using the newest-first index shown to users."""
        with self._lock:
            data = self._read()
            entries = data.get(str(user_id), [])
            if index < 0 or index >= len(entries):
                raise IndexError("journal entry not found")
            storage_index = len(entries) - 1 - index
            updated = updater(dict(entries[storage_index]))
            entries[storage_index] = updated
            data[str(user_id)] = entries
            self._write(data)
            return dict(updated)
