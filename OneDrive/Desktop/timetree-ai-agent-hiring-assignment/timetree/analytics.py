from __future__ import annotations

from collections import Counter
from datetime import datetime
from typing import Any

from timetree.data import dataset
from timetree.timeparse import SEOUL, event_busy_interval


def _cal_index() -> dict[int, dict[str, Any]]:
    ds = dataset()
    return {int(c["calendar_id"]): c for c in ds["calendars"]}


def _user_row(uid: int) -> dict[str, Any] | None:
    for u in dataset()["users"]:
        if int(u["user_id"]) == uid:
            return u
    return None


def build_user_profile(user_id: int) -> dict[str, Any]:
    """유저별 관측 가능한 사실만 구조화 (조건 분기 없이 데이터에서 유도)."""
    ds = dataset()
    cal_by_id = _cal_index()
    uid = int(user_id)
    memberships = [cu for cu in ds["calendar_users"] if int(cu["user_id"]) == uid]
    cal_ids = {int(m["calendar_id"]) for m in memberships}
    role_by_cal = {int(m["calendar_id"]): int(m["role"]) for m in memberships}

    visible_events = [e for e in ds["events"] if int(e["calendar_id"]) in cal_ids]
    authored = [e for e in visible_events if int(e["author_id"]) == uid]

    cal_payload = []
    for cid in sorted(cal_ids):
        cal = cal_by_id[cid]
        others = sorted(
            {
                int(cu["user_id"])
                for cu in ds["calendar_users"]
                if int(cu["calendar_id"]) == cid and int(cu["user_id"]) != uid
            }
        )
        cal_payload.append(
            {
                "calendar_id": cid,
                "name": cal.get("name"),
                "purpose_normalized": cal.get("purpose_normalized"),
                "role": role_by_cal.get(cid),
                "calendar_author_id": int(cal.get("author_id")),
                "other_member_user_ids": others,
            }
        )

    by_purpose = Counter()
    for e in visible_events:
        c = cal_by_id[int(e["calendar_id"])]
        by_purpose[c.get("purpose_normalized") or "unknown"] += 1

    title_c_author = Counter(e["title"] for e in authored if e.get("title"))
    top_titles = [{"title": t, "count": n} for t, n in title_c_author.most_common(12)]

    weekday = Counter()
    hour = Counter()
    for e in visible_events:
        if not e.get("all_day"):
            try:
                it = event_busy_interval(e)
                weekday[it.start.strftime("%A")] += 1
                hour[it.start.hour] += 1
            except Exception:
                continue
        else:
            try:
                it = event_busy_interval(e)
                weekday[it.start.strftime("%A")] += 1
            except Exception:
                continue

    spans: list[datetime] = []
    for e in visible_events:
        try:
            spans.append(event_busy_interval(e).start)
        except Exception:
            continue

    date_min = min(spans).date().isoformat() if spans else None
    date_max = max(spans).date().isoformat() if spans else None

    sample: list[dict[str, Any]] = []
    sorted_ev = sorted(
        visible_events,
        key=lambda x: x.get("start_at_ts") or "",
        reverse=True,
    )
    for e in sorted_ev[:40]:
        cal = cal_by_id[int(e["calendar_id"])]
        sample.append(
            {
                "event_id": e["event_id"],
                "title": e.get("title"),
                "start_at_ts": e.get("start_at_ts"),
                "end_at_ts": e.get("end_at_ts"),
                "all_day": bool(e.get("all_day")),
                "calendar_id": int(e["calendar_id"]),
                "calendar_purpose": cal.get("purpose_normalized"),
                "author_id": int(e.get("author_id")),
                "self_authored": int(e.get("author_id")) == uid,
            }
        )

    urow = _user_row(uid) or {}

    return {
        "user_id": uid,
        "profile_device": {
            "timezone": urow.get("timezone"),
            "city": urow.get("city"),
            "lang": urow.get("lang"),
            "os_name": urow.get("os_name"),
        },
        "calendars": cal_payload,
        "activity_summary": {
            "visible_event_count": len(visible_events),
            "authored_visible_event_count": len(authored),
            "first_event_date": date_min,
            "last_event_date": date_max,
            "analysis_timezone": str(SEOUL),
        },
        "event_counts_by_calendar_purpose": dict(by_purpose),
        "top_authored_titles": top_titles,
        "weekday_distribution_visible": dict(weekday),
        "hour_of_day_distribution_timed_visible": {str(h): hour[h] for h in sorted(hour.keys())},
        "recent_visible_events_sample": sample,
        "data_limits": [
            "나이/직업/관계 등 명시 프로필 없음(제공 users.json 필드만 존재)",
            "캘린더에 보이는 이벤트만 관측; 비공개 추정 불가",
        ],
    }
