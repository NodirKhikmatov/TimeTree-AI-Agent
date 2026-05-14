from __future__ import annotations

from pydantic import BaseModel, Field


class EvidenceItem(BaseModel):
    """근거 한 건: 과거 이벤트 인용 또는 계산된 패턴/빈 시간대."""

    kind: str = Field(default="past_event", description="past_event|schedule_gap|user_rhythm|shared_calendar|limitation")
    statement: str = Field(..., description="데이터에 기반한 한국어 문장")
    event_ids: list[str] = Field(default_factory=list)
    confidence: str = Field(default="high", description="high|medium|low")


class ProposedEvent(BaseModel):
    title: str
    start_at: str
    end_at: str
    all_day: bool = False
    calendar_id: int | None = None
    calendar_name: str | None = None
    note: str | None = None
    evidence: list[EvidenceItem] = Field(default_factory=list)


class AgentResponse(BaseModel):
    """과제에서 요구하는 에이전트 응답."""

    reply: str = Field(..., description="사용자에게 보여줄 자연어 답변")
    proposals: list[ProposedEvent] = Field(default_factory=list)
    caveats: list[str] = Field(default_factory=list)
