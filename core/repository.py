"""训练记录仓库边界：本地 JSON 或当前登录用户的 Supabase 记录。"""

from __future__ import annotations

from pathlib import Path

from .accounts import AuthSession
from . import storage
from .cloud_store import CloudTrainingStore


class AccountRequiredError(RuntimeError):
    pass


class LocalRecordStore:
    def __init__(self, data_dir: str, base_dir: str | Path | None = None):
        path = Path(data_dir)
        if not path.is_absolute() and base_dir is not None:
            path = Path(base_dir) / path
        self.data_dir = str(path.resolve())
        self.user_id = ""

    def save_record(self, record: dict) -> tuple[bool, str]:
        return storage.save_record(record, self.data_dir)

    def list_records(self) -> list[dict]:
        return storage.list_records(self.data_dir)

    def load_record(self, path: str) -> tuple[dict | None, str]:
        return storage.load_record(path)


class CloudRecordStore:
    """把统一的仓库接口适配到 CloudTrainingStore。"""

    def __init__(self, inner: CloudTrainingStore, user_id: str):
        self.inner = inner
        self.user_id = user_id

    def save_record(self, record: dict) -> tuple[bool, str]:
        return self.inner.save_record(record, self.user_id)

    def list_records(self) -> list[dict]:
        return self.inner.list_records(self.user_id)

    def load_record(self, path: str) -> tuple[dict | None, str]:
        session_id = str(path or "")
        if session_id.startswith("cloud:"):
            session_id = session_id[len("cloud:"):]
        return self.inner.load_record(session_id, self.user_id)


def cloud_configured(cfg: dict) -> bool:
    return bool(str(cfg.get("supabase_url") or "").strip() and str(cfg.get("supabase_anon_key") or "").strip())


def build_record_store(
    cfg: dict,
    session: AuthSession | None = None,
    http=None,
    base_dir: str | Path | None = None,
):
    """构建当前运行模式对应的仓库。

    一旦启用 Supabase，就绝不能在未登录时退回本地目录，否则会把服务器上的
    共享历史错误展示给匿名访问者。
    """
    if not cloud_configured(cfg):
        return LocalRecordStore(cfg.get("data_dir") or "data", base_dir=base_dir)
    if session is None or not session.user_id or not session.access_token:
        raise AccountRequiredError("请先登录账号，再访问训练记录")
    inner = CloudTrainingStore(
        str(cfg["supabase_url"]),
        str(cfg["supabase_anon_key"]),
        session.access_token,
        table=str(cfg.get("supabase_records_table") or "training_records"),
        http=http,
    )
    return CloudRecordStore(inner, session.user_id)
