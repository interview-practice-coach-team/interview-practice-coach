"""训练记录仓库边界：本地 JSON 或当前登录用户的 Supabase 记录。"""

from __future__ import annotations

from pathlib import Path

from .accounts import AuthError, AuthSession, SupabaseAuth
from . import storage
from .cloud_store import CloudStoreError, CloudTrainingStore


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

    def list_full_records(self, limit: int = 10) -> list[dict]:
        records = []
        for item in self.list_records()[: max(1, int(limit))]:
            loaded, _ = self.load_record(item["path"])
            if loaded is not None:
                records.append(loaded)
        return records

    def load_record(self, path: str) -> tuple[dict | None, str]:
        return storage.load_record(path)


class CloudRecordStore:
    """把统一的仓库接口适配到 CloudTrainingStore。"""

    def __init__(
        self,
        inner: CloudTrainingStore,
        session: AuthSession,
        auth: SupabaseAuth | None = None,
        on_session_refreshed=None,
    ):
        self.inner = inner
        self.session = session
        self.user_id = session.user_id
        self.auth = auth
        self.on_session_refreshed = on_session_refreshed

    def _run(self, operation):
        try:
            return operation(self.inner)
        except CloudStoreError as exc:
            if exc.status_code not in (401, 403) or self.auth is None or not self.session.refresh_token:
                raise
            try:
                refreshed = self.auth.refresh(self.session.refresh_token)
            except AuthError as refresh_error:
                raise CloudStoreError(str(refresh_error), status_code=exc.status_code) from refresh_error
            if not refreshed.user_id or not refreshed.access_token:
                raise CloudStoreError("登录刷新结果无效，请重新登录", status_code=exc.status_code)
            self.session = refreshed
            self.user_id = refreshed.user_id
            self.inner = CloudTrainingStore(
                self.inner.base_url,
                self.inner.anon_key,
                refreshed.access_token,
                table=self.inner.table,
                http=self.inner.http,
                timeout=self.inner.timeout,
            )
            if self.on_session_refreshed is not None:
                self.on_session_refreshed(refreshed)
            return operation(self.inner)

    def save_record(self, record: dict) -> tuple[bool, str]:
        try:
            return self._run(
                lambda store: store.save_record(
                    record, self.user_id, raise_on_error=True
                )
            )
        except CloudStoreError as exc:
            return False, str(exc)

    def list_records(self) -> list[dict]:
        return self._run(lambda store: store.list_records(self.user_id))

    def list_full_records(self, limit: int = 10) -> list[dict]:
        return self._run(lambda store: store.list_full_records(self.user_id, limit=limit))

    def load_record(self, path: str) -> tuple[dict | None, str]:
        session_id = str(path or "")
        if session_id.startswith("cloud:"):
            session_id = session_id[len("cloud:"):]
        try:
            return self._run(
                lambda store: store.load_record(
                    session_id, self.user_id, raise_on_error=True
                )
            )
        except CloudStoreError as exc:
            return None, str(exc)


def cloud_configured(cfg: dict) -> bool:
    return bool(str(cfg.get("supabase_url") or "").strip() and str(cfg.get("supabase_anon_key") or "").strip())


def build_record_store(
    cfg: dict,
    session: AuthSession | None = None,
    http=None,
    base_dir: str | Path | None = None,
    auth=None,
    on_session_refreshed=None,
):
    """构建当前运行模式对应的仓库。

    一旦启用 Supabase，就绝不能在未登录时退回本地目录，否则会把服务器上的
    共享历史错误展示给匿名访问者。
    """
    if not cloud_configured(cfg):
        return LocalRecordStore(cfg.get("data_dir") or "data", base_dir=base_dir)
    if session is None or not session.user_id or not session.access_token:
        raise AccountRequiredError("请先登录账号，再访问训练记录")
    auth_client = auth or SupabaseAuth(
        str(cfg["supabase_url"]),
        str(cfg["supabase_anon_key"]),
        http=http,
    )
    inner = CloudTrainingStore(
        str(cfg["supabase_url"]),
        str(cfg["supabase_anon_key"]),
        session.access_token,
        table=str(cfg.get("supabase_records_table") or "training_records"),
        http=http,
    )
    return CloudRecordStore(
        inner,
        session,
        auth=auth_client,
        on_session_refreshed=on_session_refreshed,
    )
