"""引用核验与空泛拦截。

这一层是项目"Python 承担结果核验"的落点：AI 返回的每一条评语，
都必须携带逐字引用，并由这里的确定性代码校验引用的真实存在。
"""

from __future__ import annotations

import re

# 全角字符映射：全角 ASCII（U+FF01..U+FF5E）与全角空格（U+3000）转半角。
def _to_halfwidth(text: str) -> str:
    out = []
    for ch in text:
        code = ord(ch)
        if code == 0x3000:
            out.append(" ")
        elif 0xFF01 <= code <= 0xFF5E:
            out.append(chr(code - 0xFEE0))
        else:
            out.append(ch)
    return "".join(out)


def normalize_for_match(text: str) -> str:
    """把文本归一到可比较的形式：去空白、全角转半角、小写。"""
    return re.sub(r"\s+", "", _to_halfwidth(text)).lower()


def verify_quote(quote: str, answer: str, min_len: int = 4) -> tuple[bool, str]:
    """校验 quote 是否逐字存在于 answer 中。

    返回 (是否通过, 原因)。原因用于界面与报告如实呈现。
    """
    q = normalize_for_match(quote or "")
    a = normalize_for_match(answer or "")
    if not q:
        return False, "empty"
    if len(q) < min_len:
        return False, "too_short"
    if q in a:
        return True, "ok"
    return False, "not_found"


# 空泛表扬词：只有这些词、没有具体解释时，判为空泛。
VAGUE_WORDS = (
    "很好",
    "不错",
    "很棒",
    "非常好",
    "挺好的",
    "挺不错",
    "优秀",
    "厉害",
    "太棒",
    "非常好",
    "加油",
    "继续努力",
    "再接再厉",
    "表现得不错",
    "回答得好",
)

# 出现这些词，说明 AI 给了解释，不算空泛。
EXPLANATION_MARKERS = (
    "因为",
    "由于",
    "比如",
    "例如",
    "具体",
    "一方面",
    "首先",
    "其次",
    "建议",
    "可以改为",
    "你可以",
    "下次",
    "提到",
    "缺少",
    "不足",
    "补充",
    "改为",
    "应当",
    "需要",
    "举个例子",
    "更具体",
)


def detect_vague_feedback(text: str) -> tuple[bool, list[str]]:
    """检测一条 AI 评语是否空泛。

    规则：命中空泛词，且没有出现任何解释标记，判为空泛。
    返回 (是否空泛, 命中的空泛词列表)。
    """
    t = text or ""
    hit = [w for w in VAGUE_WORDS if w in t]
    if not hit:
        return False, []
    has_explanation = any(m in t for m in EXPLANATION_MARKERS)
    return (not has_explanation), hit
