# LLM API 사용 가이드

과제 수행에 필요한 LLM API 접근 정보입니다.

## 접속 정보

| 항목 | 값 |
|---|---|
| **Base URL** | `http://34.146.29.0:4000` |
| **API Key** | 개별 전달된 키 (sk-...) |
| **호환 형식** | OpenAI API 호환 |

## 사용 가능 모델

OpenAI와 Gemini의 모든 모델을 사용할 수 있습니다. 모델명 앞에 프로바이더 prefix를 붙여 호출합니다.

| 프로바이더 | 호출 형식 | 예시 |
|---|---|---|
| OpenAI | `openai/{모델명}` | `openai/gpt-4o`, `openai/gpt-4o-mini`, `openai/gpt-4.1`, `openai/o3-mini` |
| Gemini | `gemini/{모델명}` | `gemini/gemini-2.5-flash`, `gemini/gemini-2.5-pro` |

## 제한 사항

- **예산**: 키당 $5 (초과 시 요청 차단)
- **속도 제한**: 30 RPM (분당 요청), 100K TPM (분당 토큰)
- **만료**: 개별 안내된 기한까지

## 사용 예시

### Python (OpenAI SDK)

```python
from openai import OpenAI

client = OpenAI(
    base_url="http://34.146.29.0:4000",
    api_key="sk-여기에-전달받은-키",
)

response = client.chat.completions.create(
    model="gpt-4o-mini",
    messages=[{"role": "user", "content": "안녕하세요"}],
)
print(response.choices[0].message.content)
```

### Python (스트리밍)

```python
stream = client.chat.completions.create(
    model="gpt-4o-mini",
    messages=[{"role": "user", "content": "안녕하세요"}],
    stream=True,
)
for chunk in stream:
    if chunk.choices[0].delta.content:
        print(chunk.choices[0].delta.content, end="")
```

### curl

```bash
curl -X POST http://34.146.29.0:4000/v1/chat/completions \
  -H "Authorization: Bearer sk-여기에-전달받은-키" \
  -H "Content-Type: application/json" \
  -d '{
    "model": "gpt-4o-mini",
    "messages": [{"role": "user", "content": "안녕하세요"}]
  }'
```

### .env 설정

```env
OPENAI_API_KEY=sk-여기에-전달받은-키
OPENAI_BASE_URL=http://34.146.29.0:4000
```

> 대부분의 OpenAI SDK 기반 라이브러리(LangChain, LlamaIndex 등)는 위 환경변수를 자동으로 인식합니다.

## 남은 예산 확인

```bash
curl -s http://34.146.29.0:4000/key/info \
  -H "Authorization: Bearer sk-여기에-전달받은-키"
```

응답의 `spend`(사용액)과 `max_budget`(한도)으로 남은 예산을 확인할 수 있습니다.

## 참고

- OpenAI API와 완전히 동일한 형식이므로, 기존 OpenAI 코드에서 `base_url`만 변경하면 됩니다.
- Gemini 모델도 동일한 OpenAI 형식으로 호출 가능합니다 (모델명만 `gemini-2.5-flash` 등으로 변경).
