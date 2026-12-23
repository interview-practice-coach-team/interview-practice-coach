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


def answer_signal_count(text: str) -> int:
    """Count readable Chinese/Latin letters and digits, excluding punctuation."""
    normalized = _to_halfwidth(text or "")
    return len(re.findall(r"[A-Za-z0-9\u3400-\u9fff]", normalized))


def answer_is_too_short(text: str, minimum: int = 12) -> bool:
    """Short answers do not contain enough evidence for personalized evaluation."""
    return answer_signal_count(text) < minimum


def quote_context_is_present(quote: str, text: str, min_len: int = 4) -> bool:
    """Require feedback text to repeat a concrete phrase from its cited quote."""
    q = normalize_for_match(quote or "")
    t = normalize_for_match(text or "")
    if len(q) < min_len or len(t) < min_len:
        return False
    text_ngrams = {t[index:index + min_len] for index in range(len(t) - min_len + 1)}
    return any(
        q[index:index + min_len] in text_ngrams
        for index in range(len(q) - min_len + 1)
    )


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


OFF_TOPIC_TERMS = ("偏离主题", "跑题", "没有回应", "未回应", "答非所问", "偏题")
NEGATIONS_BEFORE_OFF_TOPIC = (
    "没有",
    "并未",
    "不是",
    "并非",
    "不属于",
    "不算",
    "未",
    "不",
    "无",
    "避免",
)


def feedback_reports_off_topic(text: str) -> bool:
    """Return whether an affirmative feedback clause says the answer is off-topic.

    A simple substring check turns "回答没有偏题" into a false warning.  Check each
    clause and ignore an off-topic term when it is immediately negated.
    """
    for clause in re.split(r"[。！？；;\n]+", str(text or "")):
        for term in OFF_TOPIC_TERMS:
            start = 0
            while True:
                index = clause.find(term, start)
                if index < 0:
                    break
                prefix = clause[max(0, index - 8):index]
                if not any(token in prefix for token in NEGATIONS_BEFORE_OFF_TOPIC):
                    return True
                start = index + len(term)
    return False
