"""训练流程控制层：状态机 + 对 AI 输出的核验、重试与落盘。

这是"Python 承担关键处理"的主体：
AI 负责"说什么"（提问、评语、标注），Python 负责"算不算数"
（引用核验、空泛拦截、成分统计、重试、状态流转）。
"""

from __future__ import annotations

import time
from typing import Any

from .components import component_summary
from .llm import BaseInterviewer
from .verification import detect_vague_feedback, verify_quote

COMMENT_KEYS = ("切题", "理由", "表达")


def new_session(scene: str, role: str, goal: str, cfg: dict, min_rounds: int = 4, background: str = "") -> dict:
    return {
        "session_id": _new_id(),
        "scene": scene,
        "role": role,
        "goal": goal,
        "background": background,
        "min_rounds": min_rounds,
        "created_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        "provider": cfg.get("provider", "mock"),
        "model": cfg.get("model", "") or "mock",
        "rounds": [],
        "call_log": [],
    }


def _new_id() -> str:
    import os

    return time.strftime("%Y%m%d-%H%M%S") + "-" + os.urandom(3).hex()


def _call_log_entry(kind: str, payload: dict, result: dict) -> dict:
    return {
        "ts": time.strftime("%H:%M:%S"),
        "kind": kind,
        "input_summary": payload,
        "output_summary": result,
    }


def generate_feedback(interviewer: BaseInterviewer, record: dict, question: str, answer: str) -> dict:
    """调用 AI 生成反馈，并做引用核验与空泛拦截（含一次重试）。

    返回包含 feedback 与 checks 的轮次字典。
    """
    scene = record.get("scene", "")
    feedback = interviewer.generate_feedback(scene, question, answer)
    checks, issues = _check_feedback(feedback, answer)
    retries = 0

    # 任何一条引用核验失败或空泛，都重试一次。
    if issues:
        retries = 1
        feedback = interviewer.generate_feedback(scene, question, answer)
        checks, issues = _check_feedback(feedback, answer)

    components = component_summary(
        answer,
        ai_experience=_as_bool(feedback.get("experience")),
    )

    record["call_log"].append(
        _call_log_entry(
            "feedback",
            {"question": question, "answer": answer[:80], "retries": retries},
            {"issues": issues, "checks": checks},
        )
    )

    return {
        "question": question,
        "answer": answer,
        "feedback": {
            "comments": feedback.get("comments", {}),
            "suggestion": feedback.get("suggestion", ""),
        },
        "checks": checks,
        "issues": issues,
        "retries": retries,
        "components": components,
    }


def _check_feedback(feedback: dict, answer: str) -> tuple[dict, list[str]]:
    comments = feedback.get("comments", {})
    checks: dict[str, bool] = {}
    issues: list[str] = []
    for key in COMMENT_KEYS:
        c = comments.get(key)
        if not isinstance(c, dict):
            issues.append(f"{key}评语缺失")
            checks[f"{key}_quote_ok"] = False
            checks[f"{key}_vague"] = False
            continue
        ok, reason = verify_quote(c.get("quote", ""), answer)
        checks[f"{key}_quote_ok"] = ok
        if not ok:
            issues.append(f"{key}评语引用{reason}")
        vague, words = detect_vague_feedback(c.get("text", ""))
        checks[f"{key}_vague"] = vague
        if vague:
            issues.append(f"{key}评语空泛（{','.join(words)}）")
    return checks, issues


def generate_next_question(interviewer: BaseInterviewer, record: dict) -> dict:
    """生成下一问，并核验追问是否承接上一轮回答。"""
    history = [
        {"question": t["question"], "answer": t["answer"]}
        for t in record.get("rounds", [])
        if "answer" in t
    ]
    result = interviewer.generate_next_question(record.get("scene", ""), history)
    q = result.get("question", "")
    follow = result.get("followup_quote", "") or ""

    check: dict[str, Any] = {"followup_quote": follow}
    if history:
        last_answer = history[-1]["answer"]
        ok, reason = verify_quote(follow, last_answer)
        check["followup_quote_ok"] = ok
        check["followup_quote_reason"] = reason
    else:
        check["followup_quote_ok"] = None

    record["call_log"].append(
        _call_log_entry("question", {"round": len(history) + 1}, check)
    )
    return {"question": q, "followup_quote": follow, "check": check}


def add_reanswer(record: dict, round_index: int, new_answer: str, interviewer: BaseInterviewer | None = None) -> dict:
    """记录一次重答：完整反馈、核验结果与成分检测，用于前后对比。"""
    turn = record["rounds"][round_index]
    entry = {"question": turn["question"], "reanswer": new_answer}
    if interviewer is not None:
        # 重答重新让 AI 生成完整反馈；失败则退回启发式成分检测。
        try:
            scene = record.get("scene", "")
            fb = interviewer.generate_feedback(scene, turn["question"], new_answer)
            checks, _ = _check_feedback(fb, new_answer)
            entry["feedback"] = {
                "comments": fb.get("comments", {}),
                "suggestion": fb.get("suggestion", ""),
            }
            entry["checks"] = checks
            entry["components"] = component_summary(new_answer, ai_experience=_as_bool(fb.get("experience")))
        except Exception:
            entry["components"] = component_summary(new_answer)
    else:
        entry["components"] = component_summary(new_answer)
    turn["reanswer"] = entry
    return entry


def build_summary(record: dict) -> dict:
    """整理一次训练的总结：每轮建议 + 反复缺失的成分。"""
    rounds = [t for t in record.get("rounds", []) if "answer" in t]
    items = []
    freq: dict[str, int] = {}
    for i, t in enumerate(rounds, 1):
        comps = t.get("components", {})
        missing = [n for n, info in comps.items() if not info.get("present")]
        for n in missing:
            freq[n] = freq.get(n, 0) + 1
        items.append(
            {
                "round": i,
                "question": t.get("question", ""),
                "suggestion": t.get("feedback", {}).get("suggestion", ""),
                "missing": missing,
            }
        )
    top = sorted(freq.items(), key=lambda kv: -kv[1])
    return {"items": items, "top_missing": top}


def _as_bool(value: Any) -> bool | None:
    if value is None:
        return None
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        return value.strip().lower() in ("true", "1", "yes", "是")
    return bool(value)
