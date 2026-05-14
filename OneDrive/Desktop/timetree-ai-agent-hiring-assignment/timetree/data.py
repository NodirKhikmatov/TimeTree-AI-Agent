from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = PROJECT_ROOT / "data"


def _read(name: str) -> Any:
    path = DATA_DIR / name
    with path.open(encoding="utf-8") as f:
        return json.load(f)


@lru_cache(maxsize=1)
def load_users() -> list[dict[str, Any]]:
    return _read("users.json")


@lru_cache(maxsize=1)
def load_calendars() -> list[dict[str, Any]]:
    return _read("calendars.json")


@lru_cache(maxsize=1)
def load_calendar_users() -> list[dict[str, Any]]:
    return _read("calendar_users.json")


@lru_cache(maxsize=1)
def load_events() -> list[dict[str, Any]]:
    return _read("events.json")


def dataset() -> dict[str, Any]:
    return {
        "users": load_users(),
        "calendars": load_calendars(),
        "calendar_users": load_calendar_users(),
        "events": load_events(),
    }


def clear_dataset_cache() -> None:
    load_users.cache_clear()
    load_calendars.cache_clear()
    load_calendar_users.cache_clear()
    load_events.cache_clear()
