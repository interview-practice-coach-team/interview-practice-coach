"""重答提升：单一练习重点与成分变化测试。"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from core import interview
from core.llm import MockInterviewer


def check(name: str, cond: bool, detail: str = ""):
    print(f"[{'PASS' if cond else 'FAIL'}] {name}" + (f"  -> {detail}" if detail else ""))
    if not cond:
        raise SystemExit(1)


def _turn(components: dict, **extra) -> dict:
    return {
        "answer": "我负责组织活动，效果不错。",
        "answer_sufficient": True,
        "components": components,
        "feedback": {},
        **extra,
    }


def main():
    print("== 重答提升：只改一件事 ==")
    ai_missing = _turn(
        {
            "具体经历": {"present": False, "by": "ai", "evidence": []},
            "自己的行动": {"present": True, "by": "program", "evidence": ["我负责"]},
            "结果": {"present": False, "by": "program", "evidence": []},
            "数字": {"present": False, "by": "program", "evidence": []},
        }
    )
    focus = interview.practice_focus(ai_missing)
    check("优先补清最基础的具体经历", focus["component"] == "具体经历", str(focus))
    check(
        "AI 标注的成分不冒充程序核对",
        "AI 暂未识别到具体经历" in focus["why"] and "程序核对" not in focus["why"],
        focus["why"],
    )
    check("提供可直接照着写的句式", bool(focus["starter"]), str(focus))

    program_missing = _turn(
        {
            "具体经历": {"present": True, "by": "program", "evidence": ["有一次"]},
            "自己的行动": {"present": True, "by": "program", "evidence": ["我负责"]},
            "结果": {"present": False, "by": "program", "evidence": []},
            "数字": {"present": True, "by": "program", "evidence": ["10 人"]},
        }
    )
    focus = interview.practice_focus(program_missing)
    check("只挑一个最值得改的缺失成分", focus["component"] == "结果", str(focus))
    check("提示明确写出程序核对", "程序核对" in focus["why"], focus["why"])
    check("不需要编造数字或结果", "不要编造" in focus["template"], focus["template"])

    complete = _turn(
        {
            "具体经历": {"present": True, "by": "ai", "evidence": []},
            "自己的行动": {"present": True, "by": "program", "evidence": ["我负责"]},
            "结果": {"present": True, "by": "program", "evidence": ["最终到场"]},
            "数字": {"present": True, "by": "program", "evidence": ["80 人"]},
        }
    )
    focus = interview.practice_focus(
        complete,
        {"kind": "improvement", "text": "把开头改成一句结论再展开。", "quote": "我负责组织活动"},
    )
    check("四项齐全时采用已核验改进建议", focus["kind"] == "improvement", str(focus))
    check("练习目标可直接判断是否做到", "一句结论" in focus["target"], focus["target"])
    check("保留建议对应的回答原句", focus["quote"] == "我负责组织活动", str(focus))

    insufficient = _turn({}, answer_sufficient=False)
    focus = interview.practice_focus(insufficient)
    check("证据不足先练讲完整一件事", focus["kind"] == "basics", str(focus))

    print("== 重答前后成分变化 ==")
    before = {
        "具体经历": {"present": True, "by": "ai"},
        "自己的行动": {"present": True, "by": "program"},
        "结果": {"present": False, "by": "program"},
        "数字": {"present": False, "by": "program"},
    }
    after = {
        "具体经历": {"present": True, "by": "ai"},
        "自己的行动": {"present": True, "by": "program"},
        "结果": {"present": True, "by": "program"},
        "数字": {"present": True, "by": "program"},
    }
    changes = interview.component_changes(before, after)
    check(
        "只列出真正发生变化的成分",
        [row["name"] for row in changes] == ["结果", "数字"],
        str(changes),
    )
    check("明确标出从无到有", all(row["direction"] == "added" for row in changes), str(changes))
    check(
        "变化记录标明判定来源",
        all(row["by"] == "program" for row in changes),
        str(changes),
    )
    reversed_changes = interview.component_changes(after, before)
    check(
        "也能识别重答后反而丢掉成分",
        [row["direction"] for row in reversed_changes] == ["removed", "removed"],
        str(reversed_changes),
    )

    print("== 重答提示词携带上一版对照 ==")

    class CapturingInterviewer(MockInterviewer):
        def __init__(self):
            super().__init__()
            self.instructions: list[str] = []

        def generate_feedback(self, scene, question, answer, extra_instruction=""):
            self.instructions.append(extra_instruction)
            return super().generate_feedback(
                scene, question, answer, extra_instruction=extra_instruction
            )

    capturing = CapturingInterviewer()
    record = {
        "scene": "学生组织面试",
        "rounds": [
            {
                "question": "请讲一次你组织活动的经历。",
                "answer": "上一版只说我很负责。",
            }
        ],
    }
    entry = interview.add_reanswer(
        record,
        0,
        "这一次我负责组织迎新，最终到场80人。",
        capturing,
        practice_target="在行动后补充可核对的结果",
        focus={"kind": "component", "component": "结果"},
    )
    instruction = capturing.instructions[0]
    check("提示词包含上一版原文作为对照", "上一版只说我很负责" in instruction)
    check("明确上一版不能当作本次证据", "不能当作本次回答的证据" in instruction)
    check("明确引用必须来自本次重答", "必须逐字来自本次重答" in instruction)
    check("重答记录保存唯一练习重点快照", entry.get("practice_focus", {}).get("component") == "结果")

    print("\nREANSWER GROWTH TESTS PASSED")


if __name__ == "__main__":
    main()
