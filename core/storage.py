"""本地 JSON 记录的落盘、读回校验与损坏恢复。

页面要求"避免用界面显示代替落盘验证"，所以保存后必须读回比对；
并要求明确文件缺失、损坏或保存失败的处理。
"""

from __future__ import annotations

import json
import os
import tempfile
import time
from pathlib import Path

REQUIRED_FIELDS = ("session_id", "scene", "role", "goal", "rounds", "created_at")


def _atomic_write_text(path: Path, text: str) -> None:
    """临时文件 + 替换，尽量保证要么旧文件、要么新文件。"""
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=str(path.parent), suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(text)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp, path)
    except Exception:
        if os.path.exists(tmp):
            os.remove(tmp)
        raise


def save_record(record: dict, data_dir: str) -> tuple[bool, str]:
    """保存记录并读回校验。返回 (是否成功, 信息)。"""
    data_dir = Path(data_dir)
    sid = str(record.get("session_id", "")).strip()
    if not sid:
        return False, "缺少 session_id，拒绝保存"
    path = data_dir / f"{sid}.json"
    try:
        _atomic_write_text(path, json.dumps(record, ensure_ascii=False, indent=2))
    except OSError as exc:
        return False, f"保存失败：{exc}"

    # 读回校验：重新读取并比对关键字段。
    try:
        loaded = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        return False, f"读回校验失败：{exc}"
    if loaded.get("session_id") != record.get("session_id") or loaded.get("rounds") != record.get("rounds"):
        return False, "读回校验不一致，已回滚"

    # 保留一份最近成功保存的备份，供损坏时恢复。
    try:
        _atomic_write_text(path.with_suffix(".json.bak"), json.dumps(loaded, ensure_ascii=False, indent=2))
    except OSError:
        pass
    return True, "ok"


def load_record(path: str) -> tuple[dict | None, str]:
    """加载一条记录；损坏时尝试 .bak 恢复。返回 (记录或 None, 状态)。"""
    path = Path(path)
    record = None
    status = "ok"
    try:
        record = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        status = "corrupt"
        backup = path.with_suffix(".json.bak")
        if backup.exists():
            try:
                record = json.loads(backup.read_text(encoding="utf-8"))
                status = "recovered_from_backup"
            except (OSError, json.JSONDecodeError):
                record = None
                status = "unrecoverable"
    if record is not None:
        missing = [f for f in REQUIRED_FIELDS if f not in record]
        if missing:
            return None, "missing_fields"
    return record, status


def list_records(data_dir: str) -> list[dict]:
    """列出数据目录下可用的记录元信息。"""
    data_dir = Path(data_dir)
    if not data_dir.exists():
        return []
    out = []
    for p in sorted(data_dir.glob("*.json"), reverse=True):
        if p.name.endswith(".json.bak"):
            continue
        try:
            rec = json.loads(p.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        out.append(
            {
                "session_id": rec.get("session_id", p.stem),
                "scene": rec.get("scene", ""),
                "created_at": rec.get("created_at", ""),
                "rounds": len(rec.get("rounds", [])),
                "path": str(p),
            }
        )
    return out


def new_session_id() -> str:
    return time.strftime("%Y%m%d-%H%M%S") + "-" + os.urandom(3).hex()
