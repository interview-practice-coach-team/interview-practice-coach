"""思考与回答限时的纯函数状态机。

不依赖 Streamlit；界面只负责保存状态与定时刷新。
"""

from __future__ import annotations

from typing import Any


def normalize_limits(
    enabled: bool,
    thinking_seconds: int | float = 60,
    answer_seconds: int | float = 120,
) -> dict:
    try:
        thinking = int(float(thinking_seconds))
    except (TypeError, ValueError):
        thinking = 60
    try:
        answer = int(float(answer_seconds))
    except (TypeError, ValueError):
        answer = 120
    return {
        "enabled": bool(enabled),
        "thinking_seconds": max(10, min(600, thinking)),
        "answer_seconds": max(10, min(900, answer)),
    }


def new_state(limits: dict | None, now: float) -> dict:
    cfg = normalize_limits(
        bool((limits or {}).get("enabled", False)),
        (limits or {}).get("thinking_seconds", 60),
        (limits or {}).get("answer_seconds", 120),
    )
    if not cfg["enabled"]:
        return {
            "phase": "answering",
            "thinking_started_at": now,
            "thinking_ended_at": now,
            "answer_started_at": now,
            "answer_deadline": None,
            "deadline": None,
        }
    return {
        "phase": "thinking",
        "thinking_started_at": now,
        "thinking_ended_at": None,
        "answer_started_at": None,
        "answer_deadline": None,
        "deadline": now + cfg["thinking_seconds"],
    }


def _effective_limits(limits: dict | None) -> dict:
    return normalize_limits(
        bool((limits or {}).get("enabled", False)),
        (limits or {}).get("thinking_seconds", 60),
        (limits or {}).get("answer_seconds", 120),
    )


def start_answering(state: dict, limits: dict | None, now: float) -> dict:
    cfg = _effective_limits(limits)
    out = dict(state or {})
    if out.get("phase") != "thinking":
        return advance_state(out, cfg, now)
    out["phase"] = "answering"
    out["thinking_ended_at"] = now
    out["answer_started_at"] = now
    out["answer_deadline"] = now + cfg["answer_seconds"] if cfg["enabled"] else None
    out["deadline"] = out["answer_deadline"]
    return out


def advance_state(state: dict | None, limits: dict | None, now: float) -> dict:
    cfg = _effective_limits(limits)
    out = dict(state or new_state(cfg, now))
    if not cfg["enabled"]:
        out["phase"] = "answering"
        out["deadline"] = None
        return out
    phase = out.get("phase")
    if phase == "thinking":
        deadline = float(out.get("deadline") or now)
        if now >= deadline:
            out["phase"] = "answering"
            out["thinking_ended_at"] = deadline
            out["answer_started_at"] = deadline
            out["answer_deadline"] = deadline + cfg["answer_seconds"]
            out["deadline"] = out["answer_deadline"]
    elif phase == "answering":
        deadline = float(out.get("answer_deadline") or now)
        if now >= deadline:
            out["phase"] = "expired"
            out["deadline"] = deadline
    return out


def finish_state(
    state: dict | None,
    limits: dict | None,
    now: float,
    answer: str = "",
) -> dict:
    cfg = _effective_limits(limits)
    current = advance_state(state, cfg, now)
    thinking_start = float(current.get("thinking_started_at") or now)
    thinking_end = current.get("thinking_ended_at")
    answer_start = current.get("answer_started_at")
    phase = current.get("phase")
    timed_out = phase == "expired"
    if thinking_end is None:
        if phase == "thinking":
            thinking_end = min(now, float(current.get("deadline") or now))
        else:
            thinking_end = answer_start if answer_start is not None else now
    if answer_start is None:
        answer_start = thinking_end if thinking_end is not None else now
    answer_end = float(current.get("answer_deadline") or now) if timed_out else now
    thinking_seconds = max(0.0, float(thinking_end) - thinking_start)
    answer_seconds = max(0.0, answer_end - float(answer_start))
    if cfg["enabled"]:
        thinking_seconds = min(thinking_seconds, float(cfg["thinking_seconds"]))
        answer_seconds = min(answer_seconds, float(cfg["answer_seconds"]))
    return {
        "thinking_seconds": round(thinking_seconds, 1),
        "answer_seconds": round(answer_seconds, 1),
        "thinking_limit_seconds": cfg["thinking_seconds"] if cfg["enabled"] else None,
        "answer_limit_seconds": cfg["answer_seconds"] if cfg["enabled"] else None,
        "timed_out": timed_out,
        "unanswered": not bool(str(answer or "").strip()),
    }


def summarize(rounds: list[dict], limits: dict | None) -> dict:
    cfg = _effective_limits(limits)
    rows = [
        turn.get("timing")
        for turn in rounds
        if isinstance(turn, dict) and isinstance(turn.get("timing"), dict)
    ]
    if not cfg["enabled"] or not rows:
        return {
            "enabled": False,
            "timed_rounds": 0,
            "average_thinking_seconds": None,
            "average_answer_seconds": None,
            "timed_out_count": 0,
            "unanswered_count": 0,
            "hint": "",
        }

    def avg(key: str):
        values = [
            float(row[key])
            for row in rows
            if isinstance(row.get(key), (int, float))
        ]
        return round(sum(values) / len(values), 1) if values else None

    timed_out = sum(bool(row.get("timed_out")) for row in rows)
    unanswered = sum(bool(row.get("unanswered")) for row in rows)
    if unanswered:
        hint = f"有 {unanswered} 题在规定时间内没有形成回答，下次先用一句话给出核心结论。"
    elif timed_out:
        hint = f"有 {timed_out} 题到点仍未答完，下一次先压缩背景铺垫，把时间留给行动和结果。"
    else:
        hint = "本轮都在规定时间内完成；继续保持先给结论、再补依据的节奏。"
    return {
        "enabled": True,
        "timed_rounds": len(rows),
        "average_thinking_seconds": avg("thinking_seconds"),
        "average_answer_seconds": avg("answer_seconds"),
        "timed_out_count": timed_out,
        "unanswered_count": unanswered,
        "hint": hint,
    }
