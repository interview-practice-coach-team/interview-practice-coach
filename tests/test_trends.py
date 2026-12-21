"""跨次训练趋势纯函数测试。"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from core.trends import build_training_trend


def check(label: str, condition: bool, detail=""):
    if not condition:
        raise AssertionError(f"{label}: {detail}")
    print(f"[PASS] {label}")


def comp(present: bool):
    return {"present": present, "by": "program", "evidence": []}


def make_record(sid: str, created: str, rows: list[dict]):
    return {
        "session_id": sid,
        "created_at": created,
        "scene": "学生组织面试",
        "rounds": [{"components": row} for row in rows],
    }


def test_empty_history():
    result = build_training_trend([])
    check("空历史总次数为0", result["total_sessions"] == 0)
    check("空历史不产生重复缺失", result["repeated_missing"] == [])
    check("空历史所有出现率为未计算", all(v["rate"] is None for v in result["components"].values()))


def test_multi_session_rates_and_order():
    r1 = make_record("s1", "2026-12-20 10:00:00", [
        {"具体经历": comp(True), "自己的行动": comp(True), "结果": comp(False), "数字": comp(True)},
        {"具体经历": comp(False), "自己的行动": comp(True), "结果": comp(False), "数字": comp(False)},
    ])
    r2 = make_record("s2", "2026-12-21 10:00:00", [
        {"具体经历": comp(False), "自己的行动": comp(True), "结果": comp(True), "数字": comp(True)},
    ])
    result = build_training_trend([r2, r1])
    check("记录按时间正序排列", [s["session_id"] for s in result["sessions"]] == ["s1", "s2"])
    check("统计全部三次回答轮次", result["total_sessions"] == 2 and result["total_rounds"] == 3)
    check("具体经历出现1/3", result["components"]["具体经历"] == {
        "present": 1, "missing": 2, "rate": 33.3
    }, str(result["components"]["具体经历"]))
    check("自己的行动出现3/3", result["components"]["自己的行动"]["rate"] == 100.0)
    check("数字出现2/3", result["components"]["数字"]["rate"] == 66.7)
    check("反复缺失按次数排序", [x["name"] for x in result["repeated_missing"][:2]] == ["具体经历", "结果"])
    check("首次训练保留逐次缺失率", result["sessions"][0]["presence_rate"]["结果"] == 0.0)


def test_window_keeps_latest_sessions_only():
    records = [
        make_record(f"s{i}", f"2026-12-{i:02d} 10:00:00", [{
            "具体经历": comp(i >= 3),
            "自己的行动": comp(True),
            "结果": comp(True),
            "数字": comp(True),
        }])
        for i in range(1, 6)
    ]
    result = build_training_trend(records, max_sessions=3)
    check("只分析最近三次", [s["session_id"] for s in result["sessions"]] == ["s3", "s4", "s5"])
    check("最近三次具体经历全部出现", result["components"]["具体经历"]["rate"] == 100.0)


def test_legacy_or_invalid_rounds_do_not_crash_or_count_as_missing():
    records = [
        {"session_id": "legacy", "created_at": "2026-12-01", "scene": "旧记录", "rounds": [{"answer": "旧数据"}]},
        {"session_id": "bad", "created_at": "2026-12-02", "scene": "坏数据", "rounds": "not-a-list"},
        "not-a-record",
    ]
    result = build_training_trend(records)
    check("旧记录和坏记录不崩溃", result["total_sessions"] == 2, str(result))
    check("缺字段不伪装成缺失成分", all(v["rate"] is None for v in result["components"].values()))
    # 旧回答仍是真实完成过的一轮；缺的是成分数据，不应把它从训练轮数中删除。
    check("旧回答仍计入训练轮次", result["total_rounds"] == 1)


def main():
    test_empty_history()
    test_multi_session_rates_and_order()
    test_window_keeps_latest_sessions_only()
    test_legacy_or_invalid_rounds_do_not_crash_or_count_as_missing()
    print("\nTREND TESTS PASSED")


if __name__ == "__main__":
    main()
