#!/usr/bin/env python3
"""2번: run_agent(user_id, message) 예시 호출."""

from __future__ import annotations

import argparse
import json
import sys

from dotenv import load_dotenv

load_dotenv()

from timetree.agent import run_agent


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        try:
            sys.stdout.reconfigure(encoding="utf-8")
        except Exception:
            pass
    p = argparse.ArgumentParser()
    p.add_argument("--user-id", required=True, help="예: 8501001")
    p.add_argument("--message", required=True)
    args = p.parse_args()
    out = run_agent(args.user_id, args.message)
    print(json.dumps(out.model_dump(), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
