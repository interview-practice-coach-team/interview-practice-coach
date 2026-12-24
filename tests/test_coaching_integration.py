"""限时、题库兜底、场景祝福与老师语气整合测试。"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from core import interview, scenes
from core.llm import BaseInterviewer, MockInterviewer, OpenAICompatInterviewer
from core.timing import normalize_limits


def check(label: str, condition: bool, detail: str = "") -> None:
    if not condition:
        raise AssertionError(f"{label}: {detail}")
    print(f"[PASS] {label}" + (f" -> {detail}" if detail else ""))


def test_summary_includes_timing_and_scene_blessing():
    limits = normalize_limits(True, 60, 90)
    record = interview.new_session(
        "项目答辩",
        "候选人",
        "练项目表达",
        {"provider": "mock", "model": ""},
        min_rounds=2,
        time_limits=limits,
    )
    record["rounds"] = [
        {
            "question": "项目目标是什么？",
            "answer": "解决图书借阅排队问题。",
            "feedback": {},
            "components": {},
            "timing": {"thinking_seconds": 20, "answer_seconds": 40, "timed_out": False, "unanswered": False},
        },
        {
            "question": "怎么验证？",
            "answer": "",
            "feedback": {},
            "components": {},
            "timing": {"thinking_seconds": 60, "answer_seconds": 90, "timed_out": True, "unanswered": True},
        },
    ]
    summary = interview.build_summary(record)
    check("总结包含场景祝福", bool(summary.get("blessing")) and "答辩" in summary["blessing"], str(summary.get("blessing")))
    check("总结包含限时统计", summary["timing"]["timed_out_count"] == 1 and summary["timing"]["unanswered_count"] == 1, str(summary.get("timing")))


def test_timeout_turn_is_deterministic_and_records_no_answer():
    turn = interview.timeout_turn({
        "question": "请解释测试方案。",
        "slide_number": 2,
        "presentation_quote": "响应时间降低60%",
        "focus_dimension": "结果证据",
        "presentation_focus_id": "slide-2:结果证据",
        "question_topic_id": "test_design",
        "question_bank_id": "bank-1",
    })
    check("超时轮保留题目", turn["question"] == "请解释测试方案。")
    check("超时轮答案为空", turn["answer"] == "")
    check("超时轮标记证据不足", turn["answer_sufficient"] is False, str(turn))
    check("超时轮不虚构具体经历", turn["components"]["具体经历"]["present"] is False, str(turn["components"]))
    check("超时轮保留PPT焦点", turn["slide_number"] == 2 and turn["presentation_focus_id"] == "slide-2:结果证据", str(turn))
    check("超时轮保留题库主题", turn["question_topic_id"] == "test_design" and turn["question_bank_id"] == "bank-1", str(turn))


def test_student_org_self_intro_is_capped_at_two_questions():
    class RepeatSelfIntro(BaseInterviewer):
        provider = "openai_compat"

        def generate_feedback(self, *args, **kwargs):
            return {}

        def generate_next_question(self, scene, history, job_context=None, extra_instruction=""):
            return {
                "question": "请再详细说说你的自我介绍，特别是性格特点。",
                "followup_quote": "",
                "requirement_quote": "",
            }

    record = interview.new_session(
        "学生组织面试",
        "候选人",
        "练表达",
        {"provider": "openai_compat", "model": "test"},
        min_rounds=4,
    )
    record["rounds"] = [
        {"question": "请先做个自我介绍。", "answer": "我是大一学生，喜欢宣传工作。", "question_topic_id": "self_intro", "feedback": {}, "components": {}},
        {"question": "再补充一下自我介绍。", "answer": "我做过班级宣传委员。", "question_topic_id": "self_intro", "feedback": {}, "components": {}},
    ]
    result = interview.generate_next_question(RepeatSelfIntro(), record)
    check("自我介绍两问后不再继续", result["question"] != "请再详细说说你的自我介绍，特别是性格特点。", str(result))
    check("切到题库中的其他主题", bool(result.get("question_topic_id")) and result["question_topic_id"] != "self_intro", str(result))


def test_prompts_use_scene_specific_human_tone():
    captured = []
    interviewer = OpenAICompatInterviewer("https://example.invalid", "key", "model")
    interviewer._chat_json = lambda system, user: captured.append((system, user)) or {
        "question": "请说明你为什么选择这个方案。",
        "followup_quote": "我们选择了缓存方案",
        "requirement_quote": "",
    }
    interviewer.generate_next_question(
        "项目答辩",
        [{"question": "请介绍项目。", "answer": "我们选择了缓存方案。", "answer_sufficient": True}],
    )
    system = captured[-1][0]
    check("项目答辩提示使用高校答辩老师口吻", "答辩老师" in system and "聊天助手口吻" in system, system)


def test_mock_self_intro_opener_is_tagged_for_topic_cap():
    record = interview.new_session(
        "学生组织面试",
        "候选人",
        "练表达",
        {"provider": "mock", "model": ""},
        min_rounds=4,
    )
    q = interview.generate_next_question(MockInterviewer(), record)
    check("自我介绍开场题带self_intro主题", q.get("question_topic_id") == "self_intro", str(q))


def main():
    test_summary_includes_timing_and_scene_blessing()
    test_timeout_turn_is_deterministic_and_records_no_answer()
    test_student_org_self_intro_is_capped_at_two_questions()
    test_prompts_use_scene_specific_human_tone()
    test_mock_self_intro_opener_is_tagged_for_topic_cap()
    print("\nCOACHING INTEGRATION TESTS PASSED")


if __name__ == "__main__":
    main()
