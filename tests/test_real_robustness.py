"""真实模型下的边界压力测试：核验 + 重试在多种答案上是否扛得住。"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from core import interview
from core.config import load_config
from core.llm import build_interviewer

CASES = [
    "还行吧。",
    "我觉得我很适合这个组织，因为我性格开朗。",
    "我每天7点起床，坚持了3年。",
    "我负责组织了３次活动，最后有５０人参加。",  # 全角数字
    "我负责组织上学期的迎新活动，统筹了场地和志愿者，最终到场80多人，还拉到2家赞助。",
]


def main():
    cfg = load_config(ROOT / "config.ini")
    if not cfg.get("api_key"):
        print("未配置 api_key")
        return
    iv = build_interviewer(cfg)
    q = iv.generate_next_question(cfg["scene"], [])["question"]
    record = interview.new_session(cfg["scene"], "候选人", "练表达", cfg, min_rounds=4)
    for i, ans in enumerate(CASES, 1):
        turn = interview.generate_feedback(iv, record, q, ans)
        checks = turn["checks"]
        print(f"\n[{i}] 回答: {ans}")
        print(f"    retries={turn['retries']} issues={turn['issues']}")
        for k in ("切题", "理由", "表达"):
            print(f"      {k}: quote_ok={checks.get(k+'_quote_ok')} vague={checks.get(k+'_vague')}")
        print(f"    成分: " + ", ".join(
            f"{n}={'有' if v['present'] else '缺'}({v['by']})" for n, v in turn["components"].items()
        ))


if __name__ == "__main__":
    main()
