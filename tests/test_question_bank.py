"""学生组织真实题库与场景语气测试。"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from core import question_bank, scenes


def check(label: str, condition: bool, detail: str = "") -> None:
    if not condition:
        raise AssertionError(f"{label}: {detail}")
    print(f"[PASS] {label}" + (f" -> {detail}" if detail else ""))


def test_bank_has_common_role_and_scenario_questions():
    cats = {item["category"] for item in question_bank.STUDENT_ORG_BANK}
    check(
        "题库包含常见、组织角色、假设情境三类",
        {"常见问题", "组织与部门", "假设情境"}.issubset(cats),
        str(cats),
    )
    check("题库不少于24题", len(question_bank.STUDENT_ORG_BANK) >= 24, str(len(question_bank.STUDENT_ORG_BANK)))
    ids = [item["id"] for item in question_bank.STUDENT_ORG_BANK]
    check("题目ID不重复", len(ids) == len(set(ids)))
    check("每题都有主题和关注点", all(item.get("topic_id") and item.get("focus") for item in question_bank.STUDENT_ORG_BANK))


def test_same_topic_is_not_used_more_than_twice_and_self_intro_moves_on():
    record = {
        "scene": "学生组织面试",
        "background": "校学生会宣传部，近期在做迎新和校园歌手大赛宣传",
        "rounds": [
            {"question": "请先自我介绍", "question_topic_id": "self_intro"},
            {"question": "再补充一下你的自我介绍", "question_topic_id": "self_intro"},
        ],
    }
    target = question_bank.select_student_org_target(record)
    check("自我介绍两问后切换主题", target["topic_id"] != "self_intro", str(target))
    check("选题文字非空", bool(target["question"].strip()))


def test_background_can_prioritize_department_questions():
    record = {
        "scene": "学生组织面试",
        "background": "校学生会宣传部，近期活动是校园歌手大赛宣传",
        "rounds": [],
    }
    candidates = question_bank.student_org_candidates(record, limit=30)
    early_text = " ".join(item["question"] for item in candidates[:8])
    check(
        "宣传部背景会把宣传/新媒体问题提前",
        "宣传" in early_text or "推文" in early_text or "海报" in early_text,
        early_text,
    )


def test_scene_roles_and_blessings_are_distinct_and_stable():
    org = scenes.get_scene("学生组织面试")
    defense = scenes.get_scene("项目答辩")
    check("学生组织使用招新面试官口吻", "学长学姐" in org["role_prompt"], org["role_prompt"])
    check("项目答辩使用高校答辩老师口吻", "高校" in defense["role_prompt"] and "答辩老师" in defense["role_prompt"], defense["role_prompt"])
    check("学生组织与项目答辩祝福不同", org["blessings"] != defense["blessings"])
    check(
        "同一场训练祝福稳定",
        scenes.blessing_for("项目答辩", "session-a") == scenes.blessing_for("项目答辩", "session-a"),
    )
    check(
        "两场景都要求同一关注点最多两次",
        org["question_policy"]["max_per_focus"] == 2
        and defense["question_policy"]["max_per_focus"] == 2,
    )


def main():
    test_bank_has_common_role_and_scenario_questions()
    test_same_topic_is_not_used_more_than_twice_and_self_intro_moves_on()
    test_background_can_prioritize_department_questions()
    test_scene_roles_and_blessings_are_distinct_and_stable()
    print("\nQUESTION BANK TESTS PASSED")


if __name__ == "__main__":
    main()
