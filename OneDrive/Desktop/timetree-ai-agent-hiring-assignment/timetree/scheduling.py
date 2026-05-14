from __future__ import annotations

from datetime import datetime, time, timedelta
from timetree.data import dataset
from timetree.timeparse import SEOUL, clip_window, event_busy_interval, first_slot, merge_intervals


def visible_busy_intervals_for_user(user_id: int) -> list[tuple[datetime, datetime]]:
    """멤버십에 포함된 모든 캘린더 이벤트를 서울 타임라인에서 병합."""
    ds = dataset()
    uid = int(user_id)
    cal_ids = {int(cu["calendar_id"]) for cu in ds["calendar_users"] if int(cu["user_id"]) == uid}
    events = [e for e in ds["events"] if int(e["calendar_id"]) in cal_ids]
    raw: list[tuple[datetime, datetime]] = []
    for e in events:
        try:
            it = event_busy_interval(e)
            raw.append((it.start, it.end))
        except Exception:
            continue
    return merge_intervals(raw)


def suggest_timeslot(
    user_id: int,
    window_start: datetime,
    window_end: datetime,
    duration_minutes: int = 60,
    work_start_h: int = 9,
    work_end_h: int = 21,
) -> tuple[datetime, datetime] | None:
    """
    단순 가용 탐색: window 내에서 (기본) 09~21시 사이 첫 슬롯.
    """
    busy = visible_busy_intervals_for_user(user_id)
    ws = window_start.astimezone(SEOUL)
    we = window_end.astimezone(SEOUL)
    dur = timedelta(minutes=duration_minutes)

    if ws.date() == we.date():
        days = [ws.date()]
    else:
        days = []
        d = ws.date()
        while d <= we.date():
            days.append(d)
            d += timedelta(days=1)

    for day in days:
        day_start = datetime.combine(day, time(work_start_h, 0), tzinfo=SEOUL)
        day_end = datetime.combine(day, time(work_end_h, 0), tzinfo=SEOUL)
        seg_s = max(day_start, ws)
        seg_e = min(day_end, we)
        if seg_s >= seg_e:
            continue
        day_busy = [(s, e) for s, e in busy if e > seg_s and s < seg_e]
        rel_busy = [(max(s, seg_s), min(e, seg_e)) for s, e in day_busy]
        rel_busy = merge_intervals(rel_busy)
        free = clip_window(seg_s, seg_e, rel_busy)
        slot = first_slot(free, dur)
        if slot:
            return slot
    return None


def default_horizon(user_id: int) -> tuple[datetime, datetime]:
    """데이터셋 이후 2주 가정: 2026-04-01~04-14 (과제 데이터 3월까지)."""
    ws = datetime(2026, 4, 1, 9, 0, tzinfo=SEOUL)
    we = datetime(2026, 4, 14, 21, 0, tzinfo=SEOUL)
    return ws, we


def related_past_events(user_id: int, keywords: list[str], limit: int = 8) -> list[dict]:
    """제목 부분일치로 과거 후보(근거 후보) 추출."""
    if not keywords:
        return []
    ds = dataset()
    uid = int(user_id)
    cal_ids = {int(cu["calendar_id"]) for cu in ds["calendar_users"] if int(cu["user_id"]) == uid}
    hits: list[dict] = []
    for e in ds["events"]:
        if int(e["calendar_id"]) not in cal_ids:
            continue
        title = (e.get("title") or "").lower()
        if any(k.lower() in title for k in keywords):
            hits.append(
                {
                    "event_id": e["event_id"],
                    "title": e.get("title"),
                    "start_at_ts": e.get("start_at_ts"),
                    "author_id": int(e.get("author_id")),
                }
            )
    return hits[:limit]
