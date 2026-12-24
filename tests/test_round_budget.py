"""训练轮数预算：计划轮数必须进入题目规划并随记录保存。"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from core import interview
from core.llm import BaseInterviewer, OpenAICompatInterviewer


def check(label: str, condition: bool, detail: str = "") -> None:
    if not condition:
        raise AssertionError(f"{label}: {detail}")
    print(f"[PASS] {label}" + (f" -> {detail}" if detail else ""))


class ContextCaptureInterviewer(BaseInterviewer):
    provider = "openai_compat"

    def __init__(self) -> None:
        self.context = None

    def generate_feedback(self, *args, **kwargs):
        return {}

    def generate_next_question(self, scene, history, job_context=None, extra_instruction=""):
        self.context = dict(job_context or {})
        answer = history[-1]["answer"]
        return {
            "question": f"请换一个项目难点，说明计划为 {self.context.get('planned_rounds')} 轮时你的判断依据。",
            "followup_quote": answer[:8],
            "requirement_quote": "",
        }


def _one_sufficient_turn() -> dict:
    return {
        "question": "请介绍一次项目经历。",
        "answer": "我在图书管理项目中负责接口联调，最终通过了12项测试。",
        "answer_sufficient": True,
        "feedback": {
            "answer_sufficiency": {
                "status": "足以评价",
                "note": "给出了本人行动和结果。",
            },
            "suggestion": "",
        },
        "components": {
            "具体经历": {"present": True, "by": "program", "evidence": []},
            "自己的行动": {"present": True, "by": "program", "evidence": []},
            "结果": {"present": True, "by": "program", "evidence": []},
            "数字": {"present": True, "by": "program", "evidence": []},
        },
    }


def test_planned_rounds_are_saved_for_new_and_legacy_records():
    print("== 计划轮数写入新记录并兼容旧记录 ==")
    cfg = {"provider": "mock", "model": ""}
    two = interview.new_session(
        "项目答辩", "候选人", "练项目表达", cfg, min_rounds=2
    )
    four = interview.new_session(
        "项目答辩", "候选人", "练项目表达", cfg, min_rounds=4
    )
    check("设置两轮后记录计划轮数为2", two.get("target_rounds") == 2, str(two))
    check("设置四轮后记录计划轮数为4", four.get("target_rounds") == 4, str(four))
    check(
        "旧记录没有 target_rounds 时仍按 min_rounds 解释",
        interview.planned_round_count({"min_rounds": 4}, 4) == 4,
    )


def test_question_context_distinguishes_two_round_and_four_round_sessions():
    print("== 两道与四道进入不同题目规划上下文 ==")
    cfg = {"provider": "openai_compat", "model": "test"}
    results = []
    for planned in (2, 4):
        rec = interview.new_session(
            "项目答辩", "候选人", "练项目表达", cfg, min_rounds=planned
        )
        rec["rounds"].append(_one_sufficient_turn())
        iv = ContextCaptureInterviewer()
        interview.generate_next_question(iv, rec)
        results.append(iv.context)

    two_context, four_context = results
    check(
        "两轮场上下文为计划2、已完成1、剩余1",
        (
            two_context.get("planned_rounds"),
            two_context.get("completed_rounds"),
            two_context.get("remaining_rounds"),
        )
        == (2, 1, 1),
        str(two_context),
    )
    check(
        "四轮场上下文为计划4、已完成1、剩余3",
        (
            four_context.get("planned_rounds"),
            four_context.get("completed_rounds"),
            four_context.get("remaining_rounds"),
        )
        == (4, 1, 3),
        str(four_context),
    )


def test_openai_question_prompt_uses_remaining_round_budget():
    print("== 模型提示明确本场计划与剩余轮数 ==")
    captured = {}
    interviewer = OpenAICompatInterviewer(
        "https://example.invalid", "key", "model"
    )

    def fake_chat(system: str, user: str):
        captured["system"] = system
        captured["user"] = user
        return {
            "question": "请说明这套方案为什么适合当前项目目标？",
            "followup_quote": "我在图书管理项目中负责接口联调",
            "requirement_quote": "",
        }

    interviewer._chat_json = fake_chat
    history = [{
        "question": "请介绍一次项目经历。",
        "answer": "我在图书管理项目中负责接口联调，最终通过了12项测试。",
        "answer_sufficient": True,
        "answer_sufficiency": {"status": "足以评价", "note": "有行动和结果。"},
        "question_basis": "general",
        "requirement_quote": "",
        "competency_id": "",
        "competency_name": "",
        "job_alignment": {},
        "suggestion": "",
        "missing_components": [],
    }]
    interviewer.generate_next_question(
        "项目答辩",
        history,
        {
            "planned_rounds": 2,
            "completed_rounds": 1,
            "remaining_rounds": 1,
        },
    )
    combined = captured["system"] + "\n" + captured["user"]
    check(
        "提示中明确本场共2轮且目前只剩1轮",
        "本场计划共 2 轮" in combined and "剩余 1 轮" in combined,
        combined,
    )
    check(
        "临近结束会要求围绕计划收束而不是无限下钻",
        "不要开启无关的新活动" in combined or "围绕本场目标收束" in combined,
        combined,
    )


def main():
    test_planned_rounds_are_saved_for_new_and_legacy_records()
    test_question_context_distinguishes_two_round_and_four_round_sessions()
    test_openai_question_prompt_uses_remaining_round_budget()
    print("\nROUND BUDGET TESTS PASSED")


if __name__ == "__main__":
    main()
