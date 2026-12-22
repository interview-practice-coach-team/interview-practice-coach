"""Promptfoo provider that exercises the application's verified feedback path."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from core import interview
from core.config import load_config
from core.llm import build_interviewer


def call_api(prompt, options, context):
    variables = (context or {}).get("vars") or {}
    required = (
        "scene",
        "question",
        "answer",
        "job_title",
        "experience_level",
        "job_description",
        "requirement_quote",
        "competency_name",
    )
    missing = [key for key in required if not variables.get(key)]
    if missing:
        raise ValueError(f"Missing Promptfoo variables: {', '.join(missing)}")

    job_description = str(variables["job_description"])
    requirement_quote = str(variables["requirement_quote"])
    if requirement_quote not in job_description:
        raise ValueError("requirement_quote must be copied from job_description")

    cfg = load_config(ROOT / "config.ini")
    if cfg.get("provider") != "openai_compat" or not cfg.get("api_key"):
        raise RuntimeError(
            "Promptfoo eval requires a real openai_compat model in the local config.ini"
        )

    interviewer = build_interviewer(cfg)
    if getattr(interviewer, "provider", "") != "openai_compat":
        raise RuntimeError("Promptfoo eval refuses to run with the mock interviewer")

    record = interview.new_session(
        str(variables["scene"]),
        "Promptfoo 合成评测候选人",
        "验证岗位反馈引用和判断边界",
        cfg,
        min_rounds=1,
        job_title=str(variables["job_title"]),
        job_description=job_description,
        experience_level=str(variables["experience_level"]),
    )
    question_context = {
        "question_basis": "job_description",
        "requirement_quote": requirement_quote,
        "competency_name": str(variables["competency_name"]),
        "check": {"requirement_quote_ok": True},
    }
    turn = interview.generate_feedback(
        interviewer,
        record,
        str(variables["question"]),
        str(variables["answer"]),
        question_context,
    )
    result = {
        "feedback": turn["feedback"],
        "checks": turn["checks"],
        "issues": turn["issues"],
    }
    return {
        "output": json.dumps(result, ensure_ascii=False),
        "metadata": {"model": cfg["model"], "retries": turn["retries"]},
    }
