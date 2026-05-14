from __future__ import annotations

import json
import os
import re
from typing import Any

from dotenv import load_dotenv
from openai import OpenAI

from timetree.data import PROJECT_ROOT

# cwd 와 무관하게 프로젝트 루트의 .env 로드 (CLI/임포트 경로 안전)
load_dotenv(PROJECT_ROOT / ".env")
load_dotenv()

_client: OpenAI | None = None


def get_client() -> OpenAI:
    global _client
    if _client is None:
        load_dotenv(PROJECT_ROOT / ".env")
        key = (os.environ.get("OPENAI_API_KEY") or "").strip()
        if not key:
            raise RuntimeError("OPENAI_API_KEY 환경변수가 필요합니다. LLM_API_GUIDE.md 참고.")
        base = (os.environ.get("OPENAI_BASE_URL") or "http://34.146.29.0:4000").strip()
        _client = OpenAI(base_url=base, api_key=key)
    return _client


def model_name() -> str:
    m = (os.environ.get("OPENAI_MODEL") or "openai/gpt-4o-mini").strip()
    if not m:
        m = "openai/gpt-4o-mini"
    if "/" not in m:
        m = f"openai/{m}"
    return m


def chat_json(system: str, user: str) -> dict[str, Any]:
    client = get_client()
    resp = client.chat.completions.create(
        model=model_name(),
        messages=[
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ],
        response_format={"type": "json_object"},
        temperature=0.2,
    )
    text = resp.choices[0].message.content or "{}"
    return json.loads(text)


def extract_keywords(message: str, max_kw: int = 10) -> list[str]:
    tokens = re.findall(r"[가-힣a-zA-Z0-9]{2,}", message)
    out: list[str] = []
    for t in tokens:
        if t not in out:
            out.append(t)
        if len(out) >= max_kw:
            break
    return out
