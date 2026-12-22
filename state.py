"""Thread-safe match state and durable JSON persistence."""

from __future__ import annotations

import json
import os
import tempfile
import threading
from copy import deepcopy
from pathlib import Path
from typing import Any


DEFAULT_STATE: dict[str, Any] = {
    "name1": "PLAYER 1",
    "name2": "PLAYER 2",
    "balls1": 0,
    "balls2": 0,
    "racks1": 0,
    "racks2": 0,
    "tournament": "RUSSIAN PYRAMID CHAMPIONSHIP",
    "stage": "FINAL",
    "race_to": 8,
    "current_rack": 1,
    "visible": True,
}

OVERLAY_KEYS = (
    "name1",
    "name2",
    "balls1",
    "balls2",
    "racks1",
    "racks2",
    "tournament",
    "stage",
    "visible",
)

_TEXT_FIELDS = {"name1", "name2", "tournament", "stage"}
_NON_NEGATIVE_FIELDS = {"balls1", "balls2", "racks1", "racks2"}
_POSITIVE_FIELDS = {"race_to", "current_rack"}
_BOOLEAN_FIELDS = {"visible"}


def default_data_path() -> Path:
    """Return a per-user path that remains writable after PyInstaller packaging."""
    app_data = os.environ.get("APPDATA")
    root = Path(app_data) if app_data else Path.home() / "AppData" / "Roaming"
    return root / "PyramidScoreboard" / "match.json"


class MatchState:
    """Owns match data, an in-memory undo stack, and atomic persistence."""

    def __init__(self, data_path: Path | str | None = None, history_limit: int = 100):
        if history_limit < 1:
            raise ValueError("history_limit must be at least 1")
        self.data_path = Path(data_path) if data_path is not None else default_data_path()
        self._lock = threading.RLock()
        self._history: list[dict[str, Any]] = []
        self._history_limit = history_limit
        self._state = deepcopy(DEFAULT_STATE)
        if self.data_path.exists():
            self._state = self._load()

    def snapshot(self) -> dict[str, Any]:
        with self._lock:
            return deepcopy(self._state)

    def overlay_payload(self) -> dict[str, Any]:
        with self._lock:
            return {key: self._state[key] for key in OVERLAY_KEYS}

    def update(self, **changes: Any) -> dict[str, Any]:
        unknown = set(changes) - set(DEFAULT_STATE)
        if unknown:
            raise ValueError(f"Unknown state field(s): {', '.join(sorted(unknown))}")
        if not changes:
            return self.snapshot()

        with self._lock:
            updated = {**self._state, **changes}
            self._validate(updated)
            if updated == self._state:
                return deepcopy(self._state)
            self._persist(updated)
            self._remember(self._state)
            self._state = updated
            return deepcopy(self._state)

    def adjust_score(self, player: int, score_type: str, delta: int) -> dict[str, Any]:
        if player not in (1, 2):
            raise ValueError("player must be 1 or 2")
        if score_type not in ("balls", "racks"):
            raise ValueError("score_type must be 'balls' or 'racks'")
        if delta not in (-1, 1):
            raise ValueError("delta must be -1 or 1")
        key = f"{score_type}{player}"
        with self._lock:
            value = max(0, self._state[key] + delta)
            return self.update(**{key: value})

    def next_rack(self) -> dict[str, Any]:
        with self._lock:
            return self.update(
                current_rack=self._state["current_rack"] + 1,
                balls1=0,
                balls2=0,
            )

    def reset_balls(self) -> dict[str, Any]:
        return self.update(balls1=0, balls2=0)

    def reset_match(self) -> dict[str, Any]:
        return self.update(balls1=0, balls2=0, racks1=0, racks2=0, current_rack=1)

    def swap_players(self) -> dict[str, Any]:
        with self._lock:
            return self.update(
                name1=self._state["name2"],
                name2=self._state["name1"],
                balls1=self._state["balls2"],
                balls2=self._state["balls1"],
                racks1=self._state["racks2"],
                racks2=self._state["racks1"],
            )

    def undo(self) -> dict[str, Any] | None:
        with self._lock:
            if not self._history:
                return None
            previous = self._history[-1]
            self._persist(previous)
            self._history.pop()
            self._state = deepcopy(previous)
            return deepcopy(self._state)

    def _remember(self, state: dict[str, Any]) -> None:
        self._history.append(deepcopy(state))
        if len(self._history) > self._history_limit:
            del self._history[0]

    def _load(self) -> dict[str, Any]:
        try:
            with self.data_path.open("r", encoding="utf-8") as file:
                persisted = json.load(file)
        except (OSError, json.JSONDecodeError) as error:
            raise ValueError(f"Could not read match data at {self.data_path}: {error}") from error
        if not isinstance(persisted, dict):
            raise ValueError(f"Match data at {self.data_path} must contain a JSON object")
        state = {**deepcopy(DEFAULT_STATE), **persisted}
        self._validate(state)
        return state

    @staticmethod
    def _validate(state: dict[str, Any]) -> None:
        for key in _TEXT_FIELDS:
            if not isinstance(state[key], str):
                raise ValueError(f"{key} must be a string")
        for key in _NON_NEGATIVE_FIELDS:
            value = state[key]
            if isinstance(value, bool) or not isinstance(value, int) or value < 0:
                raise ValueError(f"{key} must be a non-negative integer")
        for key in _POSITIVE_FIELDS:
            value = state[key]
            if isinstance(value, bool) or not isinstance(value, int) or value < 1:
                raise ValueError(f"{key} must be a positive integer")
        for key in _BOOLEAN_FIELDS:
            if not isinstance(state[key], bool):
                raise ValueError(f"{key} must be a boolean")

    def _persist(self, state: dict[str, Any]) -> None:
        self.data_path.parent.mkdir(parents=True, exist_ok=True)
        temporary_path: str | None = None
        try:
            with tempfile.NamedTemporaryFile(
                mode="w",
                encoding="utf-8",
                dir=self.data_path.parent,
                prefix=f".{self.data_path.name}.",
                suffix=".tmp",
                delete=False,
            ) as file:
                temporary_path = file.name
                json.dump(state, file, ensure_ascii=False, indent=2)
                file.write("\n")
                file.flush()
                os.fsync(file.fileno())
            os.replace(temporary_path, self.data_path)
        except OSError:
            if temporary_path and os.path.exists(temporary_path):
                os.unlink(temporary_path)
            raise
