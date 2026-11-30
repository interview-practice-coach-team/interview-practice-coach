"""表达成分检测。

四项成分里，"数字""自己的行动"完全由确定性代码判定，
"具体经历""结果"默认也提供启发式兜底（离线/样例模式），
真实模式下可由 AI 标注覆盖。AI 标注与程序判定分开保存，
便于报告"哪些由程序判定、哪些依赖模型"。
"""

from __future__ import annotations

import re

NUMBER_PATTERN = re.compile(
    r"\d+(?:\.\d+)?\s*(?:%|％|个|人|次|天|周|月|年|小时|分钟|分|元|块钱|名|场|页|份|篇)"
    r"|\d{4}\s*[年/-]\s*\d{1,2}\s*[月/-]\s*\d{1,2}"
    r"|(?:大一|大二|大三|大四|上学期|下学期|去年|今年)"
)

ACTION_WORDS = (
    "我负责",
    "我组织",
    "我参与",
    "我做了",
    "我完成",
    "我推动",
    "我解决",
    "我带领",
    "我协调",
    "我整理",
    "我设计",
    "我发起",
    "我担任",
    "我写",
    "我主持",
    "我策划",
    "我提出",
    "我争取",
)

EXPERIENCE_MARKERS = (
    "有一次",
    "曾经",
    "当时",
    "上学期",
    "去年",
    "大一",
    "高中",
    "那次",
    "记得",
    "活动里",
    "项目里",
)

RESULT_MARKERS = (
    "最终",
    "最后",
    "结果是",
    "获得了",
    "拿到了",
    "成功",
    "达到了",
    "完成了",
    "提升了",
    "到场",
    "达到",
    "争取到",
)


def detect_number(text: str) -> tuple[bool, list[str]]:
    hits = [m.group(0) for m in NUMBER_PATTERN.finditer(text or "")]
    return bool(hits), hits


def detect_own_action(text: str) -> tuple[bool, list[str]]:
    t = text or ""
    hits = [w for w in ACTION_WORDS if w in t]
    if hits:
        return True, hits
    # 兜底：第一人称"我" + 一个常见动作动词
    if "我" in t and re.search(r"(做了|完成|负责|组织|参与|解决|带领|协调|设计|发起|担任|策划)", t):
        return True, ["我 + 动作动词"]
    return False, []


def detect_experience(text: str) -> tuple[bool, list[str]]:
    t = text or ""
    hits = [w for w in EXPERIENCE_MARKERS if w in t]
    return bool(hits), hits


def detect_result(text: str) -> tuple[bool, list[str]]:
    t = text or ""
    hits = [w for w in RESULT_MARKERS if w in t]
    return bool(hits), hits


def component_summary(
    text: str,
    ai_experience: bool | None = None,
) -> dict[str, dict]:
    """汇总四项成分的判定结果与证据。

    "数字""自己的行动""结果"由程序判定；"具体经历"优先用 AI 标注，
    AI 不可用时回退到启发式。
    返回结构：
    {"具体经历": {"present": bool, "by": "ai|program", "evidence": [...]}, ...}
    """
    num_present, num_ev = detect_number(text)
    act_present, act_ev = detect_own_action(text)
    exp_present, exp_ev = detect_experience(text)
    res_present, res_ev = detect_result(text)

    if ai_experience is not None:
        exp_present, exp_by = bool(ai_experience), "ai"
    else:
        exp_by = "program"

    return {
        "具体经历": {"present": exp_present, "by": exp_by, "evidence": exp_ev},
        "自己的行动": {"present": act_present, "by": "program", "evidence": act_ev},
        "结果": {"present": res_present, "by": "program", "evidence": res_ev},
        "数字": {"present": num_present, "by": "program", "evidence": num_ev},
    }
