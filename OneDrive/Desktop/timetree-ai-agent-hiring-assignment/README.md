# TimeTree AI Engineer 채용 과제

과제 전문은 [`ASSIGNMENT.md`](./ASSIGNMENT.md) 를 참고해 주세요. API 접속은 [`LLM_API_GUIDE.md`](./LLM_API_GUIDE.md) 를 따릅니다.

## 의존성

- Python 3.10 이상 권장 (로컬 검증: 3.14)
- `.env` 파일: `.env.example` 을 복사해 키와 Base URL 을 설정합니다.

**보안:** 과제 메일로 받은 API 키는 **Public 저장소·채팅 공유·스크린샷에 넣지 마세요.** 이 저장소는 `.gitignore` 로 `.env` 를 제외합니다. 과제 제출용 zip 을 만들 때만 로컬에서 `.env` 를 폴더에 포함하면 됩니다.

```bash
py -3 -m pip install -r requirements.txt
copy .env.example .env
# .env 의 OPENAI_API_KEY 를 개별 전달 키로 수정
```

## 1번 — 유저 컨텍스트 생성

4명 전체를 `outputs/contexts/user_{user_id}.json` 으로 만듭니다.

```bash
# LLM 으로 narrative 까지 생성 (과제 제출용 권장)
py -3 build_contexts.py

# API 없이 재현 가능한 구조화 프로파일 + deterministic 요약만
py -3 build_contexts.py --no-llm
```

각 파일은 `structured_profile`(코드로만 계산한 관측 사실)과, LLM 호출 성공 시 `llm_narrative`(요약·팩트·에이전트 힌트)를 포함합니다.

## 2번 — 일정 제안 에이전트 (`run_agent`)

코드에서 직접:

```python
from timetree import run_agent

resp = run_agent("8501001", "이번 달 가족 저녁 약속 잡고 싶어")
print(resp.model_dump())
```

CLI:

```bash
py -3 run_agent_cli.py --user-id 8501001 --message "이번 달 가족 저녁 약속 잡고 싶어"
```

- 기본 스케줄 탐색 윈도우: 데이터가 끝나는 2026-03 이후 가정 **`2026-04-01 ~ 04-14`**, 평일 **09:00~21:00** 사이 1시간 빈 슬롯을 코드로 먼저 찾습니다.
- LLM 이 자연어·컨텍스트를 반영해 `reply` 와 `proposals` 를 JSON 으로 만듭니다.
- `event_id` 근거는 **멤버십으로 보이는 이벤트 ID 만** 남기고, 제안 시간이 기존 일정과 겹치면 후처리에서 제외합니다.
- API 키가 없거나 호출에 실패하면 **휴리스틱 경로**로 빈 슬롯·키워드 기반 과거 이벤트만 근거로 1건 제안합니다(고정 문자열 응답 아님).

## 제출 시 체크리스트

- [ ] `outputs/contexts/` 에 유저 4명 JSON
- [ ] `run_agent` 동작 확인
- [ ] 자연어 테스트 입력·출력 샘플 기록(아래 설계 노트 예시 참고)

---

## 설계 노트 (요약)

### 아키텍처

| 구성 요소 | 역할 |
|-----------|------|
| `timetree/analytics.py` | 원본 JSON 로드 후 유저별 가시 이벤트에서 통계·표본 추출 (조건 분기 없음) |
| `timetree/context_pipeline.py` | 1번 산출물 번들 + 선택적 LLM narrative |
| `timetree/scheduling.py` | 멤버십 기준 busy 병합, 단순 빈 슬롯 탐색 |
| `timetree/agent.py` | `run_agent`: 컨텍스트·빈 슬롯·키워드 매칭 과거 일정을 LLM 에 전달, 응답 검증 |
| `timetree/llm.py` | OpenAI 호환 엔드포인트, JSON 응답 |

데이터 흐름: `data/*.json` → structured profile → (optional LLM narrative) → 에이전트 프롬프트 컨텍스트 → `AgentResponse`.

### 신호 vs 노이즈

- **신호**: 캘린더 용도(`purpose_normalized`), 본인 작성 빈도 높은 제목, 요일·시간 분포, 공유 캘린더 멤버 ID, 최근 이벤트 표본(제목·시간·작성자).
- **노이즈/한계**: 한 글자 수준 제목, 프로필 부재로 인한 관계 추정 불가 — `data_limits` 및 에이전트 `caveats` 로 명시.

### 규칙 vs LLM

- **규칙**: busy 구간, 빈 슬롯, 허용 `event_id` 집합, 겹침 제거.
- **LLM**: 자연어 의도 해석, 제안 제목·설명 문장, 근거 문장 구성. 스키마는 `response_format=json_object` 로 고정.

### 검증

- 근거의 `event_ids` 는 가시 이벤트 집합으로 필터.
- 제안 구간이 busy 와 겹치면 제안 삭제.

### 시행착오 / 한계

- 의도 파싱·날짜 지정 없이 “다음주 화요일” 같은 요청은 LLM 없이는 약합니다.
- 올데이 이벤트는 해당 **현지 일** 전체를 막는 방식으로 단순화했습니다.

### 2번 테스트 예시 (직접 실행해 로그를 남기면 됨)

| user_id | message (예시) | 기대 |
|---------|----------------|------|
| 8501002 | `정기적으로 하던 미팅 비슷하게 다음 주도 잡아줘` | 과거 제목 패턴·빈 슬롯 근거 |
| 8501003 | `스타벅스 갈 시간 다음주에 추천해줘` | 제목 키워드 매칭 이벤트 + 빈 슬롯 |
| 8501004 | `우리둘 캘린더에 기념일 잡아줘` | 공유(lover) 캘린더 맥락 시도(데이터에 없으면 제안 0 가능) |

Windows 콘솔 한글 출력이 깨지면 `PYTHONUTF8=1` 또는 PowerShell `[Console]::OutputEncoding = [Text.UTF8Encoding]::UTF8` 를 사용합니다.
