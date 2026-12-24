"""项目答辩页码证据与模型问题校验测试。"""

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


def presentation():
    return {
        "filename": "defense.pptx",
        "slide_count": 3,
        "slides": [
            {
                "slide_number": 1,
                "title": "图书借阅系统",
                "searchable_text": "图书借阅系统",
                "focus_dimensions": ["核心主张"],
                "priority": 0,
            },
            {
                "slide_number": 2,
                "title": "接口优化结果",
                "searchable_text": "我负责接口联调，响应时间降低60%，最终通过12项测试。",
                "focus_dimensions": ["核心主张", "方法依据", "结果证据", "数据可信度", "个人贡献"],
                "priority": 8,
            },
            {
                "slide_number": 3,
                "title": "局限与下一步",
                "searchable_text": "当前测试只覆盖校园网环境，下一步验证高并发。",
                "focus_dimensions": ["核心主张", "局限与反思"],
                "priority": 5,
            },
        ],
    }


class CitedInterviewer(BaseInterviewer):
    provider = "openai_compat"

    def __init__(self, slide=2, quote="响应时间降低60%", focus="结果证据"):
        self.slide = slide
        self.quote = quote
        self.focus = focus
        self.calls = 0

    def generate_feedback(self, *args, **kwargs):
        return {}

    def generate_next_question(self, scene, history, job_context=None, extra_instruction=""):
        self.calls += 1
        return {
            "question": "第2页称响应时间降低60%，请说明这个结果怎样测出来。",
            "followup_quote": "",
            "requirement_quote": "",
            "slide_number": self.slide,
            "presentation_quote": self.quote,
            "focus_dimension": self.focus,
        }


def test_valid_slide_question_is_verified_and_recorded():
    record = interview.new_session(
        "项目答辩",
        "候选人",
        "练项目答辩",
        {"provider": "openai_compat", "model": "test"},
        min_rounds=4,
        presentation=presentation(),
    )
    iv = CitedInterviewer()
    result = interview.generate_next_question(iv, record)
    check("有效页码题一次通过", iv.calls == 1, str(iv.calls))
    check("保留页码和关注方向", result["slide_number"] == 2 and result["focus_dimension"] == "结果证据", str(result))
    check("保留已核验原句", result["presentation_quote"] == "响应时间降低60%", str(result))
    check("记录唯一焦点ID", result["presentation_focus_id"] == "slide-2:结果证据", str(result))


def test_bad_slide_quote_retries_then_falls_back_to_real_slide():
    record = interview.new_session(
        "项目答辩",
        "候选人",
        "练项目答辩",
        {"provider": "openai_compat", "model": "test"},
        min_rounds=4,
        presentation=presentation(),
    )
    iv = CitedInterviewer(quote="这句话不在PPT里")
    result = interview.generate_next_question(iv, record)
    check("假页码引用触发一次重试", iv.calls == 2, str(iv.calls))
    check("重试仍坏后使用程序安全题", result["fallback_used"] is True, str(result))
    slide = next(s for s in presentation()["slides"] if s["slide_number"] == result["slide_number"])
    check("兜底引用真实页文字", result["presentation_quote"] in slide["searchable_text"], str(result))
    check("兜底题明确页码", f"第 {result['slide_number']} 页" in result["question"], result["question"])


def test_same_slide_focus_cannot_be_asked_three_times():
    record = interview.new_session(
        "项目答辩",
        "候选人",
        "练项目答辩",
        {"provider": "openai_compat", "model": "test"},
        min_rounds=4,
        presentation=presentation(),
    )
    record["rounds"] = [
        {"question": "第2页第一个结果问题", "answer": "测试环境是校园网。", "answer_sufficient": False, "feedback": {}, "components": {}, "slide_number": 2, "focus_dimension": "结果证据", "presentation_focus_id": "slide-2:结果证据"},
        {"question": "第2页第二个结果问题", "answer": "还是在校园网测的。", "answer_sufficient": False, "feedback": {}, "components": {}, "slide_number": 2, "focus_dimension": "结果证据", "presentation_focus_id": "slide-2:结果证据"},
    ]
    iv = CitedInterviewer()
    result = interview.generate_next_question(iv, record)
    check("第三问不会再留在同一焦点", result["presentation_focus_id"] != "slide-2:结果证据", str(result))
    check("第三问由程序更换真实页码焦点", result["fallback_used"] is True, str(result))


def test_exhausted_or_repeated_citation_clears_invalid_slide_binding():
    print("== 候选耗尽或重复题不冒挂页码依据 ==")
    single = {
        "filename": "single.pptx",
        "slide_count": 1,
        "slides": [
            {
                "slide_number": 1,
                "title": "项目结果",
                "searchable_text": "项目结果：响应时间降低60%。",
                "focus_dimensions": ["核心主张"],
                "priority": 5,
            }
        ],
    }
    record = interview.new_session(
        "项目答辩",
        "候选人",
        "练项目答辩",
        {"provider": "openai_compat", "model": "test"},
        min_rounds=4,
        presentation=single,
    )
    record["rounds"] = [
        {"question": "第一问", "answer": "回答1", "answer_sufficient": False, "feedback": {}, "components": {}, "slide_number": 1, "focus_dimension": "核心主张", "presentation_focus_id": "slide-1:核心主张"},
        {"question": "第二问", "answer": "回答2", "answer_sufficient": False, "feedback": {}, "components": {}, "slide_number": 1, "focus_dimension": "核心主张", "presentation_focus_id": "slide-1:核心主张"},
    ]
    iv = CitedInterviewer(slide=1, quote="不存在的原句", focus="核心主张")
    result = interview.generate_next_question(iv, record)
    check("候选耗尽后不再挂未核验页码", result["slide_number"] is None and result["presentation_quote"] == "", str(result))
    check("候选耗尽后返回通用答辩题", result["fallback_used"] is True and "第 1 页" not in result["question"], str(result))

    repeated_record = interview.new_session(
        "项目答辩",
        "候选人",
        "练项目答辩",
        {"provider": "openai_compat", "model": "test"},
        min_rounds=4,
        presentation=presentation(),
    )
    repeated_record["rounds"] = [
        {"question": "第2页称响应时间降低60%，请说明这个结果怎样测出来。", "answer": "第一次回答", "answer_sufficient": False, "feedback": {}, "components": {}, "slide_number": 2, "focus_dimension": "结果证据", "presentation_focus_id": "slide-2:结果证据"},
    ]
    repeated = interview.generate_next_question(CitedInterviewer(), repeated_record)
    check("有效引用但重复题会改用新页码题", repeated["fallback_used"] is True and repeated["presentation_focus_id"] != "slide-2:结果证据", str(repeated))
    check("重复题不会保留旧焦点作为新题依据", repeated["question"] != "第2页称响应时间降低60%，请说明这个结果怎样测出来。", str(repeated))


def test_prompt_contains_slide_candidates_and_required_citation_fields():
    captured = {}
    iv = OpenAICompatInterviewer("https://example.invalid", "key", "test")
    iv._chat_json = lambda system, user: captured.update(system=system, user=user) or {
        "question": "第2页的60%如何测量？",
        "followup_quote": "",
        "requirement_quote": "",
        "slide_number": 2,
        "presentation_quote": "响应时间降低60%",
        "focus_dimension": "结果证据",
    }
    record = interview.new_session(
        "项目答辩",
        "候选人",
        "练项目答辩",
        {"provider": "openai_compat", "model": "test"},
        min_rounds=4,
        presentation=presentation(),
    )
    iv.generate_next_question(
        "项目答辩",
        [],
        {
            "presentation": {
                "filename": "defense.pptx",
                "slide_count": 3,
                "candidates": [
                    {
                        "slide_number": 2,
                        "focus_dimension": "结果证据",
                        "claim_quote": "响应时间降低60%",
                        "priority": 8,
                    }
                ],
            }
        },
    )
    combined = captured["system"] + "\n" + captured["user"]
    check("提示包含候选题候选", "响应时间降低60%" in combined, combined)
    check("提示要求 slide_number 与 presentation_quote", "slide_number" in combined and "presentation_quote" in combined, combined)
    check("项目答辩使用老师口吻", "答辩老师" in combined and "聊天助手口吻" in combined, combined)


def main():
    test_valid_slide_question_is_verified_and_recorded()
    test_bad_slide_quote_retries_then_falls_back_to_real_slide()
    test_same_slide_focus_cannot_be_asked_three_times()
    test_exhausted_or_repeated_citation_clears_invalid_slide_binding()
    test_prompt_contains_slide_candidates_and_required_citation_fields()
    print("\nPRESENTATION DISPATCH TESTS PASSED")


if __name__ == "__main__":
    main()
