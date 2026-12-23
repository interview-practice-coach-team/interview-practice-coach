"""表达成分检测。

四项成分里，"数字""自己的行动"完全由确定性代码判定，
"具体经历""结果"默认也提供启发式兜底（离线/样例模式），
真实模式下可由 AI 标注覆盖。AI 标注与程序判定分开保存，
便于报告"哪些由程序判定、哪些依赖模型"。
"""

from __future__ import annotations

import re

NUMBER_PATTERN = re.compile(
    r"(?<![A-Za-z0-9_.-])\d+(?:\.\d+)?\s*"
    r"(?:%|％|个|人|次|天|周|月|年|小时|分钟|秒|毫秒|ms|条|项|倍|"
    r"元|块钱|名|场|页|份|篇)"
    r"|\d+(?:\.\d+)?\s*/\s*\d+(?:\.\d+)?"
    r"|\d{4}\s*[年/-]\s*\d{1,2}\s*[月/-]\s*\d{1,2}",
    re.IGNORECASE,
)

METRIC_VALUE_PATTERN = re.compile(
    r"(?:平均响应|响应时间|响应|延迟|吞吐量|准确率|精确率|召回率|"
    r"F1(?:[- ]?score)?|AUC|ROC[- ]?AUC|通过率|成功率|错误率|完成率|"
    r"转化率|评分|得分)\s*(?:为|是|约|达到|降至|升至|[:：])?\s*"
    r"\d+(?:\.\d+)?\s*(?:%|毫秒|ms|秒|分钟)?",
    re.IGNORECASE,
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
    "那次",
    "曾经有一次",
    "之前有一次",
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
    "降低了",
    "减少了",
    "缩短了",
    "压到",
    "提高到了",
    "改善",
    "节省",
    "实现了",
    "避免了",
)

RESULT_PATTERN = re.compile(
    r"(?:测试|检查|验证|审核|方案|项目)[^，。；;\n]{0,10}通过"
    r"|全部通过"
    r"|(?:降低|减少|缩短|提升|提高|压到)[^，。；;\n]{0,12}",
)


def _unique_limited(items: list[str], limit: int = 5) -> list[str]:
    unique = []
    for item in items:
        value = str(item or "").strip()
        if value and value not in unique:
            unique.append(value)
        if len(unique) >= limit:
            break
    return unique


def detect_number(text: str) -> tuple[bool, list[str]]:
    source = text or ""
    hits = [m.group(0) for m in NUMBER_PATTERN.finditer(source)]
    hits.extend(m.group(0) for m in METRIC_VALUE_PATTERN.finditer(source))
    hits = _unique_limited(hits)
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
    source = text or ""
    hits = [w for w in RESULT_MARKERS if w in source]
    hits.extend(m.group(0) for m in RESULT_PATTERN.finditer(source))
    hits.extend(m.group(0) for m in METRIC_VALUE_PATTERN.finditer(source))
    hits = _unique_limited(hits)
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
