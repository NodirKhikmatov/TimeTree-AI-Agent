from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from timetree.analytics import build_user_profile
from timetree.llm import chat_json, get_client

PROJECT_ROOT = Path(__file__).resolve().parent.parent
OUTPUT_DIR = PROJECT_ROOT / "outputs" / "contexts"


def _deterministic_summary(profile: dict[str, Any]) -> str:
    s = profile["activity_summary"]
    lines = [
        f"관측 기간(가시 이벤트): {s.get('first_event_date')} ~ {s.get('last_event_date')}",
        f"보이는 일정 수: {s['visible_event_count']}, 그중 본인이 작성: {s['authored_visible_event_count']}",
        f"캘린더 용도별 개수: {profile.get('event_counts_by_calendar_purpose')}",
        f"본인 작성 상위 제목: {profile.get('top_authored_titles')[:5]}",
    ]
    return "\n".join(lines)


def build_llm_narrative(profile: dict[str, Any]) -> dict[str, Any]:
    """검증 가능한 수치/표본만 입력으로 LLM이 요약 (추측 최소화 지시)."""
    system = (
        "너는 캘린더 데이터 분석가이자 요약가이다. "
        "입력 JSON에 있는 사실만 한국어로 정리하라. "
        "데이터에 없는 전제는 쓰지 말고, 불확실하면 '알 수 없음'이라고 명시하라. "
        "출력은 JSON 한 개로: {\"summary_ko\": \"...\", "
        "\"confirmed_facts\": [\"...\"], \"unknowns\": [\"...\"], "
        "\"agent_use_hints\": [\"2번 에이전트가 활용할 짧은 힌트\"]}"
    )
    payload = {
        "structured_profile": profile,
    }
    return chat_json(system, json.dumps(payload, ensure_ascii=False))


def generate_context_bundle(user_id: int, use_llm: bool = True) -> dict[str, Any]:
    structured = build_user_profile(user_id)
    out: dict[str, Any] = {
        "user_id": int(user_id),
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "structured_profile": structured,
    }
    if use_llm:
        try:
            get_client()
            out["llm_narrative"] = build_llm_narrative(structured)
        except Exception as e:
            out["llm_narrative_error"] = str(e)
            out["deterministic_narrative"] = _deterministic_summary(structured)
    else:
        out["deterministic_narrative"] = _deterministic_summary(structured)
    return out


def write_context_json(user_id: int, use_llm: bool = True) -> Path:
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    bundle = generate_context_bundle(user_id, use_llm=use_llm)
    path = OUTPUT_DIR / f"user_{user_id}.json"
    path.write_text(json.dumps(bundle, ensure_ascii=False, indent=2), encoding="utf-8")
    return path
