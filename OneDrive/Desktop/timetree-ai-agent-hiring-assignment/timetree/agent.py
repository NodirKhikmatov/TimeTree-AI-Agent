from __future__ import annotations

import json
import re
from datetime import datetime
from pathlib import Path
from typing import Any

from timetree.analytics import build_user_profile
from timetree.context_pipeline import OUTPUT_DIR
from timetree.data import dataset
from timetree.llm import chat_json, extract_keywords, get_client
from timetree.models import AgentResponse, EvidenceItem, ProposedEvent
from timetree.scheduling import default_horizon, related_past_events, suggest_timeslot
from timetree.timeparse import SEOUL, event_busy_interval, merge_intervals


def _redact_secrets(text: str) -> str:
    return re.sub(r"sk-[A-Za-z0-9_-]{6,}", "sk-…", text)


def _visible_calendar_ids(user_id: int) -> set[int]:
    ds = dataset()
    uid = int(user_id)
    return {
        int(cu["calendar_id"])
        for cu in ds["calendar_users"]
        if int(cu["user_id"]) == uid
    }


def _allowed_event_ids(user_id: int) -> set[str]:
    cids = _visible_calendar_ids(user_id)
    return {e["event_id"] for e in dataset()["events"] if int(e["calendar_id"]) in cids}


def _pick_private_calendar(profile: dict[str, Any]) -> tuple[int | None, str | None]:
    uid = int(profile["user_id"])
    priv = [c for c in profile["calendars"] if c.get("purpose_normalized") == "private"]
    for c in priv:
        if int(c.get("calendar_author_id")) == uid:
            return int(c["calendar_id"]), c.get("name")
    if priv:
        return int(priv[0]["calendar_id"]), priv[0].get("name")
    if profile["calendars"]:
        c0 = profile["calendars"][0]
        return int(c0["calendar_id"]), c0.get("name")
    return None, None


def _load_saved_narrative(user_id: int) -> dict[str, Any] | None:
    path = OUTPUT_DIR / f"user_{user_id}.json"
    if not path.exists():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        nar = data.get("llm_narrative")
        return nar if isinstance(nar, dict) else None
    except Exception:
        return None


def _iso(dt: datetime) -> str:
    return dt.astimezone(SEOUL).isoformat()


def _interval_overlaps_busy(user_id: int, start: datetime, end: datetime) -> bool:
    busy_raw: list[tuple[datetime, datetime]] = []
    ds = dataset()
    cids = _visible_calendar_ids(user_id)
    for e in ds["events"]:
        if int(e["calendar_id"]) not in cids:
            continue
        try:
            it = event_busy_interval(e)
            busy_raw.append((it.start, it.end))
        except Exception:
            continue
    merged = merge_intervals(busy_raw)
    for bs, be in merged:
        if start < be and end > bs:
            return True
    return False


def _sanitize_proposals(raw: dict[str, Any], user_id: int, allowed_eids: set[str]) -> AgentResponse:
    uid = int(user_id)
    caveats: list[str] = []
    props_out: list[ProposedEvent] = []
    for p in raw.get("proposals") or []:
        try:
            evs: list[EvidenceItem] = []
            for ev in p.get("evidence") or []:
                eids = [x for x in (ev.get("event_ids") or []) if x in allowed_eids]
                if (ev.get("event_ids") or []) and not eids:
                    caveats.append("일부 근거 event_id는 가시 범위에 없어 제거했습니다.")
                evs.append(
                    EvidenceItem(
                        kind=ev.get("kind") or "past_event",
                        statement=str(ev.get("statement") or ""),
                        event_ids=eids,
                        confidence=ev.get("confidence") or "medium",
                    )
                )
            st = datetime.fromisoformat(p["start_at"].replace("Z", "+00:00"))
            en = datetime.fromisoformat(p["end_at"].replace("Z", "+00:00"))
            if st.tzinfo is None:
                st = st.replace(tzinfo=SEOUL)
            if en.tzinfo is None:
                en = en.replace(tzinfo=SEOUL)
            if _interval_overlaps_busy(uid, st, en):
                caveats.append(f"제안 '{p.get('title')}' 시간이 기존 일정과 겹져 제외했습니다.")
                continue
            cid_raw = p.get("calendar_id")
            cid_coerced = int(cid_raw) if cid_raw is not None else None
            props_out.append(
                ProposedEvent(
                    title=str(p.get("title") or "제안 일정"),
                    start_at=_iso(st),
                    end_at=_iso(en),
                    all_day=bool(p.get("all_day")),
                    calendar_id=cid_coerced,
                    calendar_name=p.get("calendar_name"),
                    note=p.get("note"),
                    evidence=evs,
                )
            )
        except Exception:
            caveats.append("일부 제안 항목 파싱에 실패해 건너뛰었습니다.")
            continue
    return AgentResponse(
        reply=str(raw.get("reply") or ""),
        proposals=props_out,
        caveats=caveats + list(raw.get("caveats") or []),
    )


def _heuristic_agent(
    user_id: int,
    message: str,
    profile: dict[str, Any],
    slot: tuple[datetime, datetime] | None,
    related: list[dict],
    llm_failure: str | None = None,
) -> AgentResponse:
    """LLM 실패 시에도 메시지/데이터에 기반한 최소 동작 (고정 문자열 응답 금지)."""
    uid = int(user_id)
    cid, cname = _pick_private_calendar(profile)
    kws = extract_keywords(message)
    title_guess = next((k for k in kws if len(k) >= 3), None) or (message.strip()[:40] or "새 일정")
    lim_msg = (
        f"LLM 호출 실패, 규칙 기반 대체: {llm_failure}"
        if llm_failure
        else "LLM 호출 없이 규칙 기반으로 제안했습니다(OPENAI_API_KEY·네트워크·모델명 확인)."
    )
    evs: list[EvidenceItem] = [
        EvidenceItem(
            kind="limitation",
            statement=lim_msg[:500],
            event_ids=[],
            confidence="high",
        )
    ]
    for r in related[:3]:
        evs.append(
            EvidenceItem(
                kind="past_event",
                statement=f"유사 과거 제목 관측: {r.get('title')} ({r.get('start_at_ts')})",
                event_ids=[r["event_id"]],
                confidence="medium",
            )
        )
    if slot:
        s, e = slot
        evs.insert(
            0,
            EvidenceItem(
                kind="schedule_gap",
                statement=f"멤버십 캘린더 기준으로 {_iso(s)}~{_iso(e)} 구간이 비어 있습니다(단순 탐색).",
                event_ids=[],
                confidence="medium",
            ),
        )
        return AgentResponse(
            reply=(
                f"요청(\"{message[:80]}\")에 맞춰, 보이는 일정만 고려해 "
                f"가장 이른 가용 1시간 슬롯을 잡았습니다. 더 정교한 제안은 LLM 경로를 사용하세요."
            ),
            proposals=[
                ProposedEvent(
                    title=title_guess,
                    start_at=_iso(s),
                    end_at=_iso(e),
                    all_day=False,
                    calendar_id=cid,
                    calendar_name=cname,
                    evidence=evs,
                )
            ],
            caveats=["자연어 의도 해석은 제한적입니다."]
            + ([f"(진단) {llm_failure}"] if llm_failure else []),
        )
    return AgentResponse(
        reply="가용 시간을 찾지 못했습니다. 기간을 넓히거나 수동으로 시간을 알려주세요.",
        proposals=[],
        caveats=["탐색 윈도우 내 빈 슬롯 없음"]
        + ([f"(진단) {llm_failure}"] if llm_failure else []),
    )


def run_agent(user_id: str, message: str) -> AgentResponse:
    """
    1번 structured_profile(+저장된 narrative)과 캘린더 점유를 바탕으로 제안.
    근거의 event_id는 가시 이벤트 집합으로 필터링한다.
    """
    uid = int(user_id)
    profile = build_user_profile(uid)
    allowed_eids = _allowed_event_ids(uid)
    nar = _load_saved_narrative(uid)

    keywords = extract_keywords(message)
    related = related_past_events(uid, keywords, limit=12)
    ws, we = default_horizon(uid)
    slot = suggest_timeslot(uid, ws, we, duration_minutes=60)
    cid, cname = _pick_private_calendar(profile)

    tool_ctx = {
        "user_id": uid,
        "user_message": message,
        "keywords_guess": keywords,
        "structured_profile": profile,
        "part1_llm_narrative_if_available": nar,
        "related_past_events": related,
        "candidate_free_slot_code": {"start": _iso(slot[0]), "end": _iso(slot[1])} if slot else None,
        "default_private_calendar": {"calendar_id": cid, "name": cname},
        "allowed_event_id_prefix_note": "evidence.event_ids 는 이 목록에만 있어야 함",
        "allowed_event_ids_sample": list(sorted(allowed_eids))[:80],
        "scheduling_hint": "제안 시간대는 반드시 candidate_free_slot_code 와 같거나, "
        "겹침이 없음을 스스로 설명할 수 있어야 한다. 겹침이 있으면 proposals를 비워라.",
    }

    system = (
        "너는 TimeTree 일정 제안 에이전트다. 오직 user_message와 tool_ctx JSON 안의 사실만 근거로 삼아라. "
        "존재하지 않는 이벤트 id를 만들지 마라. event_ids는 tool_ctx.related_past_events 또는 "
        "structured_profile.recent_visible_events_sample 등에 실제로 있는 것만 사용하라. "
        "확신이 없으면 proposals를 비우고 reply에서 부족한 정보를 요청하라. "
        "출력 JSON 스키마: "
        '{"reply": str, "proposals": ['
        '{"title": str, "start_at": ISO8601, "end_at": ISO8601, "all_day": bool, '
        '"calendar_id": int|null, "calendar_name": str|null, "note": str|null, '
        '"evidence": ['
        '{"kind": "past_event"|"schedule_gap"|"user_rhythm"|"shared_calendar"|"limitation", '
        '"statement": str, "event_ids": [str], "confidence": "high"|"medium"|"low"}'
        "]}], "
        '"caveats": [str]}'
    )

    try:
        get_client()
        raw = chat_json(system, json.dumps(tool_ctx, ensure_ascii=False))
        out = _sanitize_proposals(raw, uid, allowed_eids)
        if not out.reply.strip():
            raise ValueError("empty reply")
        return out
    except Exception as e:
        detail = _redact_secrets(f"{type(e).__name__}: {str(e)[:220]}")
        return _heuristic_agent(uid, message, profile, slot, related, llm_failure=detail)


def run_agent_raw(user_id: str, message: str) -> dict[str, Any]:
    return run_agent(user_id, message).model_dump()
