"""账号与云端记录边界的离线测试。

不访问真实 Supabase；只替换 HTTP 传输层。这样既检验实际请求路径和返回解析，
也能在 CI 中稳定运行。
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from core.accounts import AuthError, SupabaseAuth, safe_account_label
from core.cloud_store import CloudTrainingStore


class FakeResponse:
    def __init__(self, status_code: int, payload=None, text: str = ""):
        self.status_code = status_code
        self._payload = payload
        self.text = text or (json.dumps(payload, ensure_ascii=False) if payload is not None else "")

    def json(self):
        if self._payload is None:
            raise ValueError("no json")
        return self._payload


class FakeHttp:
    def __init__(self, responses):
        self.responses = list(responses)
        self.calls = []

    def request(self, method, url, **kwargs):
        self.calls.append((method, url, kwargs))
        if not self.responses:
            raise AssertionError(f"unexpected request: {method} {url}")
        response = self.responses.pop(0)
        if isinstance(response, Exception):
            raise response
        return response


def check(label: str, condition: bool, detail=""):
    if not condition:
        raise AssertionError(f"{label}: {detail}")
    print(f"[PASS] {label}")


def test_password_sign_in():
    http = FakeHttp([
        FakeResponse(200, {
            "access_token": "access-a",
            "refresh_token": "refresh-a",
            "expires_in": 3600,
            "user": {"id": "user-a", "email": "a@example.com"},
        })
    ])
    auth = SupabaseAuth("https://project.supabase.co/", "anon", http=http)
    session = auth.sign_in("a@example.com", "password123")
    check("登录解析用户和令牌", session.user_id == "user-a" and session.access_token == "access-a")
    method, url, kwargs = http.calls[0]
    check("登录调用密码授权端点", method == "POST" and url.endswith("/auth/v1/token?grant_type=password"))
    check("登录请求包含 anon key", kwargs["headers"]["apikey"] == "anon")
    check("登录只提交邮箱和密码", kwargs["json"] == {"email": "a@example.com", "password": "password123"})


def test_sign_up_with_confirmation():
    http = FakeHttp([
        FakeResponse(200, {"user": {"id": "user-b", "email": "b@example.com"}, "session": None})
    ])
    auth = SupabaseAuth("https://project.supabase.co", "anon", http=http)
    result = auth.sign_up("b@example.com", "password123")
    check("需邮箱确认的注册不冒充已登录", result.session is None and result.confirmation_required)
    check("注册结果有用户可读提示", "邮箱" in result.message)


def test_expired_token_error_is_recoverable():
    http = FakeHttp([FakeResponse(401, {"msg": "JWT expired"})])
    auth = SupabaseAuth("https://project.supabase.co", "anon", http=http)
    try:
        auth.sign_in("a@example.com", "wrong")
    except AuthError as exc:
        check("认证错误变为可恢复中文提示", "过期" in str(exc) or "不正确" in str(exc), str(exc))
    else:
        raise AssertionError("401 应抛出 AuthError")


def test_cloud_upsert_and_read_back():
    record = {
        "session_id": "s-001",
        "scene": "学生组织面试",
        "created_at": "2026-12-21 10:00:00",
        "rounds": [{"answer": "我组织了一次活动。"}],
    }
    http = FakeHttp([
        FakeResponse(201, text=""),
        FakeResponse(200, [{"record": record}]),
    ])
    store = CloudTrainingStore("https://project.supabase.co", "anon", "access-a", http=http)
    ok, message = store.save_record(record, "user-a")
    check("云端保存成功", ok and message == "ok", f"{ok} {message}")
    method, url, kwargs = http.calls[0]
    check("云端使用 upsert", method == "POST" and "on_conflict=session_id" in url)
    check("云端请求使用用户 JWT", kwargs["headers"]["Authorization"] == "Bearer access-a")
    check("云端记录写入所属用户", kwargs["json"]["user_id"] == "user-a")
    check("保存后执行读回校验", http.calls[1][0] == "GET" and "session_id=eq.s-001" in http.calls[1][1])


def test_cloud_read_back_mismatch():
    record = {"session_id": "s-002", "scene": "A", "rounds": [{"answer": "x"}]}
    changed = {**record, "rounds": [{"answer": "changed"}]}
    http = FakeHttp([
        FakeResponse(201, text=""),
        FakeResponse(200, [{"record": changed}]),
    ])
    store = CloudTrainingStore("https://project.supabase.co", "anon", "access", http=http)
    ok, message = store.save_record(record, "u")
    check("读回不一致时报告失败", not ok and "读回" in message, message)


def test_cloud_list_and_load():
    records = [
        {"session_id": "s2", "scene": "求职", "created_at": "2026-12-22", "rounds": []},
        {"session_id": "s1", "scene": "学生会", "created_at": "2026-12-21", "rounds": [{"answer": "x"}]},
    ]
    http = FakeHttp([
        FakeResponse(200, [{"record": r} for r in records]),
        FakeResponse(200, [{"record": records[1]}]),
    ])
    store = CloudTrainingStore("https://project.supabase.co", "anon", "access", http=http)
    listed = store.list_records("user-a")
    check("云端列表解析两条记录", len(listed) == 2 and listed[0]["session_id"] == "s2", str(listed))
    check("云端列表不暴露本地文件路径", listed[0]["path"] == "cloud:s2", str(listed[0]))
    loaded, status = store.load_record("s1", "user-a")
    check("云端可按账号加载记录", loaded and status == "ok" and loaded["scene"] == "学生会")
    check("加载请求同时限定用户", "user_id=eq.user-a" in http.calls[1][1], http.calls[1][1])


def test_account_label_keeps_email_readable():
    check("界面账号标签保持邮箱可读", safe_account_label("a@example.com") == "a@example.com", safe_account_label("a@example.com"))


def main():
    test_password_sign_in()
    test_sign_up_with_confirmation()
    test_expired_token_error_is_recoverable()
    test_cloud_upsert_and_read_back()
    test_cloud_read_back_mismatch()
    test_cloud_list_and_load()
    test_account_label_keeps_email_readable()
    print("\nACCOUNT/CLOUD TESTS PASSED")


if __name__ == "__main__":
    main()
