#!/usr/bin/env python3
"""1번: 4명 user context JSON 생성 (outputs/contexts/)."""

from __future__ import annotations

import argparse

from dotenv import load_dotenv

load_dotenv()

from timetree.context_pipeline import write_context_json
from timetree.data import load_users


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--no-llm",
        action="store_true",
        help="LLM 없이 deterministic 요약만 생성 (API 비용 절약/오프라인)",
    )
    args = parser.parse_args()
    for row in load_users():
        uid = int(row["user_id"])
        path = write_context_json(uid, use_llm=not args.no_llm)
        print(path)


if __name__ == "__main__":
    main()
