"""跨次训练的确定性趋势统计。

只统计四项表达成分在历次回答中出现/缺失的次数与比例，不生成综合总分。
"""

from __future__ import annotations

COMPONENT_NAMES = ("具体经历", "自己的行动", "结果", "数字")


def _rate(present: int, total: int) -> float | None:
    return round(present * 100.0 / total, 1) if total else None


def build_training_trend(records: list[dict], max_sessions: int = 10) -> dict:
    limit = max(1, int(max_sessions))
    clean = [
        record for record in records
        if isinstance(record, dict) and isinstance(record.get("session_id"), str)
    ]
    clean.sort(key=lambda rec: (str(rec.get("created_at") or ""), rec.get("session_id") or ""))
    selected = clean[-limit:]

    totals = {name: {"present": 0, "missing": 0, "valid": 0} for name in COMPONENT_NAMES}
    sessions = []
    total_rounds = 0
    for record in selected:
        rounds = record.get("rounds")
        if not isinstance(rounds, list):
            rounds = []
        session_counts = {name: {"present": 0, "missing": 0, "valid": 0} for name in COMPONENT_NAMES}
        for turn in rounds:
            if not isinstance(turn, dict):
                continue
            total_rounds += 1
            components = turn.get("components")
            if not isinstance(components, dict):
                continue
            for name in COMPONENT_NAMES:
                info = components.get(name)
                if not isinstance(info, dict) or "present" not in info:
                    continue
                present = bool(info.get("present"))
                for bucket in (session_counts[name], totals[name]):
                    bucket["valid"] += 1
                    bucket["present" if present else "missing"] += 1
        sessions.append(
            {
                "session_id": record["session_id"],
                "created_at": str(record.get("created_at") or ""),
                "scene": str(record.get("scene") or ""),
                "round_count": len(rounds),
                "presence_rate": {
                    name: _rate(session_counts[name]["present"], session_counts[name]["valid"])
                    for name in COMPONENT_NAMES
                },
            }
        )

    components = {}
    for name in COMPONENT_NAMES:
        bucket = totals[name]
        components[name] = {
            "present": bucket["present"],
            "missing": bucket["missing"],
            "rate": _rate(bucket["present"], bucket["valid"]),
        }

    order = {name: index for index, name in enumerate(COMPONENT_NAMES)}
    repeated = [
        {"name": name, "missing_rounds": info["missing"], "missing_rate": _rate(info["missing"], totals[name]["valid"])}
        for name, info in components.items()
        if info["missing"] > 0
    ]
    repeated.sort(key=lambda item: (-item["missing_rounds"], order[item["name"]]))

    return {
        "total_sessions": len(selected),
        "total_rounds": total_rounds,
        "window_size": limit,
        "sessions": sessions,
        "components": components,
        "repeated_missing": repeated,
    }
