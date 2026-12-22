"""本地/云端记录仓库选择与配置测试。"""

from __future__ import annotations

import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from core.accounts import AuthSession
from core.cloud_store import CloudStoreError
from core.config import load_config
from core.repository import (
    AccountRequiredError,
    CloudRecordStore,
    LocalRecordStore,
    build_record_store,
)


def check(label: str, condition: bool, detail=""):
    if not condition:
        raise AssertionError(f"{label}: {detail}")
    print(f"[PASS] {label}")


def test_unconfigured_uses_local_store_and_round_trip():
    with tempfile.TemporaryDirectory() as tmp:
        cfg = {"data_dir": tmp, "supabase_url": "", "supabase_anon_key": ""}
        store = build_record_store(cfg)
        check("未配置 Supabase 时使用本地仓库", isinstance(store, LocalRecordStore))
        record = {
            "session_id": "local-001",
            "scene": "学生组织面试",
            "role": "候选人",
            "goal": "练表达",
            "created_at": "2026-12-21 10:00:00",
            "rounds": [],
        }
        ok, message = store.save_record(record)
        check("本地仓库保存成功", ok and message == "ok", f"{ok} {message}")
        listed = store.list_records()
        check("本地仓库可以列出记录", len(listed) == 1 and listed[0]["session_id"] == "local-001")
        loaded, status = store.load_record(listed[0]["path"])
        check("本地仓库可以读回记录", loaded == record and status == "ok")


def test_relative_local_data_dir_is_anchored_to_application_root():
    with tempfile.TemporaryDirectory() as tmp:
        cfg = {"data_dir": "data", "supabase_url": "", "supabase_anon_key": ""}
        store = build_record_store(cfg, base_dir=tmp)
        check("相对数据目录锚定到应用根目录", Path(store.data_dir) == (Path(tmp) / "data").resolve(), store.data_dir)


def test_cloud_config_requires_login_and_never_falls_back_to_shared_local_data():
    cfg = {
        "data_dir": "data",
        "supabase_url": "https://project.supabase.co",
        "supabase_anon_key": "anon",
    }
    try:
        build_record_store(cfg)
    except AccountRequiredError as exc:
        check("启用云端后未登录不会退回共享本地记录", "登录" in str(exc), str(exc))
    else:
        raise AssertionError("云端配置但未登录时必须拒绝构建记录仓库")


def test_authenticated_cloud_store_uses_current_user():
    session = AuthSession("token-a", "refresh", "user-a", "a@example.com")
    cfg = {
        "data_dir": "data",
        "supabase_url": "https://project.supabase.co",
        "supabase_anon_key": "anon",
        "supabase_records_table": "training_records",
    }
    store = build_record_store(cfg, session=session)
    check("登录后构建云端仓库", isinstance(store, CloudRecordStore))
    check("仓库绑定当前登录用户", store.user_id == "user-a" and store.inner.access_token == "token-a")


def test_supabase_ini_configuration_is_loaded_as_strings():
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "config.ini"
        path.write_text(
            "[supabase]\nurl = https://example.supabase.co\nanon_key = public-key\n"
            "records_table = training_records\n",
            encoding="utf-8",
        )
        cfg = load_config(path)
        check("读取 Supabase URL", cfg["supabase_url"] == "https://example.supabase.co")
        check("读取 Supabase anon key", cfg["supabase_anon_key"] == "public-key")


class FakeResponse:
    def __init__(self, status_code, payload=None, text=""):
        self.status_code = status_code
        self._payload = payload
        self.text = text

    def json(self):
        return self._payload


class FakeHttp:
    def __init__(self, responses):
        self.responses = list(responses)
        self.calls = []

    def request(self, method, url, **kwargs):
        self.calls.append((method, url, kwargs))
        response = self.responses.pop(0)
        if isinstance(response, Exception):
            raise response
        return response


class FakeAuth:
    def __init__(self, new_session):
        self.new_session = new_session
        self.refresh_tokens = []

    def refresh(self, token):
        self.refresh_tokens.append(token)
        return self.new_session


def test_expired_cloud_token_refreshes_once_and_retries_with_new_jwt():
    old = AuthSession("old-access", "old-refresh", "user-a", "a@example.com")
    new = AuthSession("new-access", "new-refresh", "user-a", "a@example.com")
    record = {"session_id": "s1", "scene": "A", "created_at": "2026-12-21", "rounds": []}
    http = FakeHttp([
        FakeResponse(401, {"message": "JWT expired"}, "expired"),
        FakeResponse(200, [{"record": record}], "ok"),
    ])
    auth = FakeAuth(new)
    callbacks = []
    cfg = {
        "data_dir": "data",
        "supabase_url": "https://project.supabase.co",
        "supabase_anon_key": "anon",
    }
    store = build_record_store(
        cfg,
        session=old,
        http=http,
        auth=auth,
        on_session_refreshed=callbacks.append,
    )
    records = store.list_records()
    check("过期令牌自动刷新并重试成功", len(records) == 1 and records[0]["session_id"] == "s1")
    check("刷新使用 refresh token", auth.refresh_tokens == ["old-refresh"], str(auth.refresh_tokens))
    check("重试请求改用新 access token", http.calls[1][2]["headers"]["Authorization"] == "Bearer new-access", str(http.calls[1][2]["headers"]))
    check("刷新后的会话回传界面", callbacks == [new] and store.session == new, str(callbacks))


def test_cloud_list_error_is_not_silently_converted_to_empty():
    session = AuthSession("expired", "", "user-a", "a@example.com")
    http = FakeHttp([FakeResponse(401, {"message": "expired"}, "expired")])
    cfg = {"data_dir": "data", "supabase_url": "https://project.supabase.co", "supabase_anon_key": "anon"}
    store = build_record_store(cfg, session=session, http=http)
    try:
        store.list_records()
    except CloudStoreError as exc:
        check("无法刷新时把登录错误交给界面", exc.status_code == 401 and "登录已过期" in str(exc), str(exc))
    else:
        raise AssertionError("没有 refresh token 时不能伪装成空历史")


def main():
    test_unconfigured_uses_local_store_and_round_trip()
    test_relative_local_data_dir_is_anchored_to_application_root()
    test_cloud_config_requires_login_and_never_falls_back_to_shared_local_data()
    test_authenticated_cloud_store_uses_current_user()
    test_supabase_ini_configuration_is_loaded_as_strings()
    test_expired_cloud_token_refreshes_once_and_retries_with_new_jwt()
    test_cloud_list_error_is_not_silently_converted_to_empty()
    print("\nREPOSITORY TESTS PASSED")


if __name__ == "__main__":
    main()
