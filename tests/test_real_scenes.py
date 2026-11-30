"""检查另外两类面试场景在真实调用下是否有乱码。

    python tests/test_real_scenes.py

只打印结果与核验结论，不打印密钥。
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from core.config import load_config
from core.llm import LLMError, build_interviewer
from core.verification import verify_quote

# 常见 UTF-8 被当 GBK 解码后出现的乱码字符
GARBLED_MARKS = ("\ufffd", "锟", "斤拷", "涓", "鏂", "鐢", "鍏")


def garbled(text: str) -> list[str]:
    return [m for m in GARBLED_MARKS if m in text]


def main():
    cfg = load_config(ROOT / "config.ini")
    if not cfg.get("api_key"):
        print("未配置 api_key，退出")
        return
    iv = build_interviewer(cfg)
    scenes = ["求职实习面试", "研究生复试/项目答辩"]
    answer = "我负责组织了上学期的迎新活动，最终有80多人参加，效果不错。"

    for scene in scenes:
        print(f"\n===== 场景：{scene} =====")
        q = iv.generate_next_question(scene, [])
        print("首题:", q.get("question", ""))
        print("首题乱码标记:", garbled(q.get("question", "")) or "无")

        fb = iv.generate_feedback(scene, q.get("question", ""), answer)
        comments = fb.get("comments", {})
        for key in ("切题", "理由", "表达"):
            c = comments.get(key, {})
            hits = garbled(c.get("text", "") + c.get("quote", ""))
            ok, reason = verify_quote(c.get("quote", ""), answer)
            print(f"[{'OK' if ok and not hits else 'X'}] {key}: quote_ok={ok}({reason}) 乱码={hits or '无'}")
            print("     ", c.get("text", "")[:80])

        hist = [{"question": q.get("question", ""), "answer": answer}]
        q2 = iv.generate_next_question(scene, hist)
        ok2, reason2 = verify_quote(q2.get("followup_quote", ""), answer)
        print("追问:", q2.get("question", "")[:80])
        print("追问核验:", ok2, reason2, "乱码:", garbled(q2.get("question", "")) or "无")


if __name__ == "__main__":
    try:
        main()
    except LLMError as exc:
        print("LLMError:", exc)
        sys.exit(1)
