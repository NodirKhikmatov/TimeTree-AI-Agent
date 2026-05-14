from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

SEOUL = ZoneInfo("Asia/Seoul")
UTC = ZoneInfo("UTC")


@dataclass(frozen=True)
class EventInterval:
    start: datetime
    end: datetime
    event_id: str
    all_day: bool


def _as_tz(d: datetime, tz_name: str | None) -> datetime:
    tz = SEOUL
    if tz_name in ("UTC", "Etc/UTC", "Universal"):
        tz = UTC
    elif tz_name == "Asia/Seoul":
        tz = SEOUL
    if d.tzinfo is None:
        d = d.replace(tzinfo=tz)
    return d.astimezone(SEOUL)


def event_busy_interval(ev: dict) -> EventInterval:
    """이벤트가 사용자 가용 시간에서 차지하는 구간(서울 기준)."""
    sid = ev["event_id"]
    raw_start = datetime.strptime(ev["start_at_ts"], "%Y-%m-%d %H:%M:%S")
    raw_end = datetime.strptime(ev["end_at_ts"], "%Y-%m-%d %H:%M:%S")
    stz = ev.get("start_timezone") or "Asia/Seoul"
    etz = ev.get("end_timezone") or ev.get("start_timezone") or "Asia/Seoul"
    start = _as_tz(raw_start, stz)
    end = _as_tz(raw_end, etz)
    if bool(ev.get("all_day")):
        local_date = start.date()
        start = datetime.combine(local_date, time.min, tzinfo=SEOUL)
        end = datetime.combine(local_date, time.max, tzinfo=SEOUL)
    if end < start:
        end = start + timedelta(hours=1)
    return EventInterval(start=start, end=end, event_id=sid, all_day=bool(ev.get("all_day")))


def merge_intervals(intervals: list[tuple[datetime, datetime]]) -> list[tuple[datetime, datetime]]:
    if not intervals:
        return []
    intervals = sorted(intervals, key=lambda x: x[0])
    merged: list[tuple[datetime, datetime]] = []
    cs, ce = intervals[0]
    for s, e in intervals[1:]:
        if s <= ce:
            ce = max(ce, e)
        else:
            merged.append((cs, ce))
            cs, ce = s, e
    merged.append((cs, ce))
    return merged


def clip_window(
    window_start: datetime, window_end: datetime, busy: list[tuple[datetime, datetime]]
) -> list[tuple[datetime, datetime]]:
    """busy 구간과 겹치지 않는 자유 구간 목록."""
    if window_start >= window_end:
        return []
    if not busy:
        return [(window_start, window_end)]
    free: list[tuple[datetime, datetime]] = []
    cursor = window_start
    for bs, be in busy:
        if bs > window_end:
            break
        if be < window_start:
            continue
        if cursor < bs:
            free.append((cursor, min(bs, window_end)))
        cursor = max(cursor, be)
    if cursor < window_end:
        free.append((cursor, window_end))
    return [(s, e) for s, e in free if e - s > timedelta(0)]


def first_slot(
    free: list[tuple[datetime, datetime]], duration: timedelta
) -> tuple[datetime, datetime] | None:
    for s, e in free:
        if e - s >= duration:
            return (s, s + duration)
    return None
