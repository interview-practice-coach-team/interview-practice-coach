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

from core.accounts import (
    INTERNAL_EMAIL_DOMAIN,
    AuthError,
    SupabaseAuth,
    login_identifier_to_email,
    normalize_username,
    safe_account_label,
    username_to_auth_email,
)
from core.cloud_store import CloudStoreError, CloudTrainingStore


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


def test_username_sign_up_uses_synthetic_email_and_metadata():
    http = FakeHttp([
        FakeResponse(200, {
            "access_token": "access-u",
            "refresh_token": "refresh-u",
            "expires_in": 3600,
            "user": {
                "id": "user-u",
                "email": f"wang_123@{INTERNAL_EMAIL_DOMAIN}",
                "user_metadata": {"username": "wang_123"},
            },
        })
    ])
    auth = SupabaseAuth("https://project.supabase.co", "anon", http=http)
    result = auth.sign_up_username("  Wang_123  ", "password123")
    session = result.session
    payload = http.calls[0][2]["json"]
    check("用户名统一转为小写", normalize_username("  Wang_123  ") == "wang_123")
    check("用户名映射为内部登录标识", payload["email"] == f"wang_123@{INTERNAL_EMAIL_DOMAIN}", str(payload))
    check("原始用户名保存在用户元数据", payload["data"] == {"username": "wang_123"}, str(payload))
    check("登录会话保留可读用户名", session.username == "wang_123", str(session))
    check("内部标识不会展示给用户", safe_account_label(session) == "wang_123", safe_account_label(session))


def test_username_sign_in_accepts_username_and_legacy_email():
    http = FakeHttp([
        FakeResponse(200, {
            "access_token": "u-token",
            "refresh_token": "u-refresh",
            "user": {
                "id": "u1",
                "email": f"student01@{INTERNAL_EMAIL_DOMAIN}",
                "user_metadata": {"username": "student01"},
            },
        }),
        FakeResponse(200, {
            "access_token": "e-token",
            "refresh_token": "e-refresh",
            "user": {"id": "e1", "email": "legacy@example.com", "user_metadata": {}},
        }),
    ])
    auth = SupabaseAuth("https://project.supabase.co", "anon", http=http)
    session = auth.sign_in_identifier("Student01", "password123")
    legacy = auth.sign_in_identifier("Legacy@Example.com", "password123")
    check("用户名登录映射到内部邮箱", http.calls[0][2]["json"]["email"] == f"student01@{INTERNAL_EMAIL_DOMAIN}")
    check("用户名登录解析元数据名称", session.username == "student01")
    check("已有邮箱账号保持兼容", http.calls[1][2]["json"]["email"] == "legacy@example.com" and legacy.email == "legacy@example.com")
    check("旧邮箱同样可作为登录标识", login_identifier_to_email("legacy@example.com") == "legacy@example.com")


def test_invalid_username_is_rejected_before_network_request():
    http = FakeHttp([])
    auth = SupabaseAuth("https://project.supabase.co", "anon", http=http)
    for bad in ("abc", "中文账号", "bad-name", "a" * 25):
        try:
            auth.sign_up_username(bad, "password123")
        except AuthError as exc:
            check(f"拒绝非法用户名 {bad[:8]}", "用户名" in str(exc), str(exc))
        else:
            raise AssertionError(f"非法用户名应被拒绝: {bad}")
    check("非法用户名不发送网络请求", len(http.calls) == 0)
    try:
        username_to_auth_email("bad-name")
    except AuthError:
        check("用户名映射函数拒绝非法字符", True)
    else:
        raise AssertionError("映射内部邮箱时也必须校验用户名")


def test_synthetic_username_signup_must_return_session():
    http = FakeHttp([FakeResponse(200, {"user": {"id": "u2"}, "session": None})])
    auth = SupabaseAuth("https://project.supabase.co", "anon", http=http)
    try:
        auth.sign_up_username("student02", "password123")
    except AuthError as exc:
        check("虚拟邮箱注册不伪装成等待邮件确认", "关闭邮箱确认" in str(exc), str(exc))
    else:
        raise AssertionError("没有会话时用户名注册应提示配置问题")


def test_expired_token_error_is_recoverable():
    http = FakeHttp([FakeResponse(401, {"msg": "JWT expired"})])
    auth = SupabaseAuth("https://project.supabase.co", "anon", http=http)
    try:
        auth.sign_in("a@example.com", "wrong")
    except AuthError as exc:
        check("认证错误变为可恢复中文提示", "过期" in str(exc) or "不正确" in str(exc), str(exc))
    else:
        raise AssertionError("401 应抛出 AuthError")


def test_username_account_error_wording_does_not_say_email_only():
    bad_login = SupabaseAuth(
        "https://project.supabase.co",
        "anon",
        http=FakeHttp([FakeResponse(400, {"error_description": "Invalid login credentials"})]),
    )
    duplicate = SupabaseAuth(
        "https://project.supabase.co",
        "anon",
        http=FakeHttp([FakeResponse(422, {"msg": "User already registered"})]),
    )
    try:
        bad_login.sign_in_identifier("student01", "wrong-password")
    except AuthError as exc:
        check("登录失败提示兼容用户名", "用户名" in str(exc), str(exc))
    else:
        raise AssertionError("错误密码应失败")
    try:
        duplicate.sign_up_username("student01", "password123")
    except AuthError as exc:
        check("重复注册提示使用账号而不是只写邮箱", "账号" in str(exc), str(exc))
    else:
        raise AssertionError("重复用户名应失败")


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


def test_cloud_list_propagates_auth_error_instead_of_pretending_empty():
    http = FakeHttp([FakeResponse(401, {"message": "JWT expired"})])
    store = CloudTrainingStore("https://project.supabase.co", "anon", "expired", http=http)
    try:
        store.list_records("user-a")
    except CloudStoreError as exc:
        check("云端列表保留错误状态码", exc.status_code == 401, str(exc.status_code))
        check("云端列表错误可供界面提示", "登录已过期" in str(exc), str(exc))
    else:
        raise AssertionError("列表接口失败时不能伪装成空列表")


def test_cloud_can_fetch_recent_full_records_in_one_request():
    r1 = {"session_id": "s1", "scene": "A", "created_at": "2026-12-21", "rounds": []}
    r2 = {"session_id": "s2", "scene": "B", "created_at": "2026-12-22", "rounds": []}
    http = FakeHttp([FakeResponse(200, [{"record": r2}, {"record": r1}])])
    store = CloudTrainingStore("https://project.supabase.co", "anon", "access", http=http)
    records = store.list_full_records("user-a", limit=10)
    check("趋势一次请求取回完整记录", records == [r2, r1], str(records))
    check("趋势查询只请求最近十条", "limit=10" in http.calls[0][1], http.calls[0][1])


def test_account_label_keeps_email_readable():
    check("界面账号标签保持邮箱可读", safe_account_label("a@example.com") == "a@example.com", safe_account_label("a@example.com"))


def main():
    test_password_sign_in()
    test_sign_up_with_confirmation()
    test_username_sign_up_uses_synthetic_email_and_metadata()
    test_username_sign_in_accepts_username_and_legacy_email()
    test_invalid_username_is_rejected_before_network_request()
    test_synthetic_username_signup_must_return_session()
    test_expired_token_error_is_recoverable()
    test_username_account_error_wording_does_not_say_email_only()
    test_cloud_upsert_and_read_back()
    test_cloud_read_back_mismatch()
    test_cloud_list_and_load()
    test_cloud_list_propagates_auth_error_instead_of_pretending_empty()
    test_cloud_can_fetch_recent_full_records_in_one_request()
    test_account_label_keeps_email_readable()
    print("\nACCOUNT/CLOUD TESTS PASSED")


if __name__ == "__main__":
    main()
