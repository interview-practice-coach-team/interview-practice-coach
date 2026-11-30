"""生成一份样例训练记录（离线样例模式的固定样例）。"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from core import interview
from core.llm import MockInterviewer


def main():
    interviewer = MockInterviewer()
    cfg = {"provider": "mock", "model": ""}
    record = interview.new_session("学生组织面试", "候选人", "练习结构化表达", cfg, min_rounds=4)
    answers = [
        "我负责组织了上学期的迎新活动，最终有80多人参加，效果不错。",
        "我主要负责写推文和拉赞助，最终拉到2家赞助，推文阅读500多。",
        "我参与了迎新晚会的策划，最后现场来了300人。",
        "我负责协调场地和志愿者，最后活动按时顺利结束。",
    ]
    for ans in answers:
        nq = interview.generate_next_question(interviewer, record)
        turn = interview.generate_feedback(interviewer, record, nq["question"], ans)
        record["rounds"].append(turn)
    interview.add_reanswer(
        record,
        0,
        "我负责组织上学期迎新，具体做了拉赞助、写推文和现场协调，最终拉到2家赞助、到场80多人。",
        interviewer,
    )
    out = ROOT / "samples" / "demo_record.json"
    out.write_text(json.dumps(record, ensure_ascii=False, indent=2), encoding="utf-8")
    print("written", out, "rounds =", len(record["rounds"]))


if __name__ == "__main__":
    main()
