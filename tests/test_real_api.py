"""真实调用路径的手动测试（需要 config.ini 里有真实密钥）。

    python tests/test_real_api.py

只打印结果与核验结论，不打印密钥。
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from core.config import load_config
from core.llm import LLMError, build_interviewer
from core.verification import detect_vague_feedback, verify_quote


def show(name: str, obj):
    print(f"\n===== {name} =====")
    print(json.dumps(obj, ensure_ascii=False, indent=2))


def main():
    cfg = load_config(ROOT / "config.ini")
    print("provider:", cfg["provider"], "| model:", cfg["model"], "| base:", cfg["api_base"])
    if not cfg.get("api_key"):
        print("未配置 api_key，退出")
        return
    iv = build_interviewer(cfg)

    # 1) 首题
    q1 = iv.generate_next_question(cfg["scene"], [])
    show("首题", q1)

    # 2) 回答 → 反馈
    answer = "我负责组织了上学期的迎新活动，最终有80多人参加，效果不错。"
    fb = iv.generate_feedback(cfg["scene"], q1["question"], answer)
    show("反馈", fb)

    # 3) 核验：引用是否逐字、是否空泛
    print("\n===== 核验结论 =====")
    comments = fb.get("comments", {})
    all_ok = True
    for key in ("切题", "理由", "表达"):
        c = comments.get(key, {})
        quote = c.get("quote", "")
        ok, reason = verify_quote(quote, answer)
        vague, words = detect_vague_feedback(c.get("text", ""))
        flag = "OK" if (ok and not vague) else "X"
        if not (ok and not vague):
            all_ok = False
        print(f"[{flag}] {key}: quote_ok={ok}({reason}) vague={vague}{(' ' + str(words)) if words else ''}")
        print(f"     quote: {quote!r}")
        print(f"     text : {c.get('text', '')}")
    print("\n全部通过：" + ("是" if all_ok else "否（需重试/修正提示词）"))

    # 4) 下一题（追问承接）
    history = [{"question": q1["question"], "answer": answer}]
    q2 = iv.generate_next_question(cfg["scene"], history)
    show("第二题（追问）", q2)
    fq = q2.get("followup_quote", "") or ""
    ok2, reason2 = verify_quote(fq, answer)
    print(f"\n追问引用核验: {ok2} ({reason2})  quote={fq!r}")


if __name__ == "__main__":
    try:
        main()
    except LLMError as exc:
        print("LLMError:", exc)
        sys.exit(1)
