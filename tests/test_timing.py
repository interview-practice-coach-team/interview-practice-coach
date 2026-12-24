"""思考/回答限时状态机测试。"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from core import timing


def check(label: str, condition: bool, detail: str = "") -> None:
    if not condition:
        raise AssertionError(f"{label}: {detail}")
    print(f"[PASS] {label}" + (f" -> {detail}" if detail else ""))


def test_thinking_transitions_to_answering_and_expires():
    limits = timing.normalize_limits(True, 60, 60)
    state = timing.new_state(limits, now=100.0)
    check("问题出现后处于思考阶段", state["phase"] == "thinking", str(state))
    check("思考截止为60秒后", state["deadline"] == 160.0, str(state))

    state = timing.advance_state(state, limits, now=130.0)
    check("思考30秒时仍未切到回答", state["phase"] == "thinking", str(state))

    state = timing.start_answering(state, limits, now=130.0)
    check("提前开始后进入回答阶段", state["phase"] == "answering", str(state))
    check("回答截止为开始时刻60秒后", state["deadline"] == 190.0, str(state))

    state = timing.advance_state(state, limits, now=190.0)
    check("回答到点后进入过期阶段", state["phase"] == "expired", str(state))
    result = timing.finish_state(state, limits, now=205.0, answer="已经提交的内容")
    check("思考用时固定为30秒", result["thinking_seconds"] == 30.0, str(result))
    check("回答时间封顶60秒", result["answer_seconds"] == 60.0, str(result))
    check("记录为超时且非空答案不算未作答", result["timed_out"] is True and result["unanswered"] is False, str(result))


def test_thinking_timeout_automatically_starts_answer_timer():
    limits = timing.normalize_limits(True, 60, 90)
    state = timing.new_state(limits, now=0.0)
    state = timing.advance_state(state, limits, now=75.0)
    check("思考超时自动切到回答", state["phase"] == "answering", str(state))
    check("回答起点使用原思考截止时刻", state["answer_started_at"] == 60.0, str(state))
    check("回答截止为思考30秒后的90秒", state["deadline"] == 150.0, str(state))


def test_disabled_limits_start_in_answering_and_legacy_summary_is_empty():
    limits = timing.normalize_limits(False, 60, 60)
    state = timing.new_state(limits, now=10.0)
    check("关闭限时直接进入回答", state["phase"] == "answering", str(state))
    result = timing.finish_state(state, limits, now=22.5, answer="答案")
    check("关闭限时仍记录实际回答用时", result["answer_seconds"] == 12.5, str(result))
    check("关闭限时不判超时", result["timed_out"] is False, str(result))

    summary = timing.summarize([], {"enabled": False})
    check("空或旧记录汇总不崩溃", summary["timed_rounds"] == 0 and summary["average_thinking_seconds"] is None, str(summary))


def test_summary_counts_timeout_and_unanswered():
    limits = timing.normalize_limits(True, 60, 60)
    rounds = [
        {"answer": "完整回答", "timing": {"thinking_seconds": 25, "answer_seconds": 40, "timed_out": False, "unanswered": False}},
        {"answer": "", "timing": {"thinking_seconds": 60, "answer_seconds": 60, "timed_out": True, "unanswered": True}},
        {"answer": "按时回答", "timing": {"thinking_seconds": 55, "answer_seconds": 45, "timed_out": False, "unanswered": False}},
    ]
    summary = timing.summarize(rounds, limits)
    check("平均思考时间正确", summary["average_thinking_seconds"] == 46.7, str(summary))
    check("平均回答时间正确", summary["average_answer_seconds"] == 48.3, str(summary))
    check("统计一次超时和一次未作答", summary["timed_out_count"] == 1 and summary["unanswered_count"] == 1, str(summary))
    check("总结给出客观提示", bool(summary["hint"]), str(summary))


def main():
    test_thinking_transitions_to_answering_and_expires()
    test_thinking_timeout_automatically_starts_answer_timer()
    test_disabled_limits_start_in_answering_and_legacy_summary_is_empty()
    test_summary_counts_timeout_and_unanswered()
    print("\nTIMING TESTS PASSED")


if __name__ == "__main__":
    main()
