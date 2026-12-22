"""Supabase Auth 的轻量 REST 客户端。

应用只保存 Supabase 返回的短期会话令牌，不接触或存储用户密码哈希。
密码由 Supabase Auth 处理；这里负责注册、登录、刷新、退出与错误信息转换。
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any
from urllib.parse import quote

import requests

INTERNAL_EMAIL_DOMAIN = "student.interview-practice-coach.invalid"
USERNAME_PATTERN = re.compile(r"^[a-z0-9_]{4,24}$")


class AuthError(RuntimeError):
    """可展示给用户的账号错误。"""


@dataclass(frozen=True)
class AuthSession:
    access_token: str
    refresh_token: str
    user_id: str
    email: str
    expires_in: int = 0
    username: str = ""


@dataclass(frozen=True)
class AuthResult:
    session: AuthSession | None
    confirmation_required: bool
    message: str


def _session_from_payload(payload: dict[str, Any]) -> AuthSession | None:
    if not isinstance(payload, dict):
        return None
    raw = payload.get("session") if isinstance(payload.get("session"), dict) else payload
    token = str(raw.get("access_token") or "").strip()
    if not token:
        return None
    user = raw.get("user") if isinstance(raw.get("user"), dict) else payload.get("user", {})
    if not isinstance(user, dict):
        user = {}
    email = str(user.get("email") or "")
    metadata = user.get("user_metadata") if isinstance(user.get("user_metadata"), dict) else {}
    username = str(metadata.get("username") or "").strip().lower()
    if not username and email.lower().endswith(f"@{INTERNAL_EMAIL_DOMAIN}"):
        username = email.split("@", 1)[0].lower()
    return AuthSession(
        access_token=token,
        refresh_token=str(raw.get("refresh_token") or ""),
        user_id=str(user.get("id") or ""),
        email=email,
        expires_in=int(raw.get("expires_in") or 0),
        username=username,
    )


def normalize_username(username: str) -> str:
    value = str(username or "").strip().lower()
    if not USERNAME_PATTERN.fullmatch(value):
        raise AuthError("用户名需为 4—24 位，只能包含英文字母、数字和下划线")
    return value


def username_to_auth_email(username: str) -> str:
    return f"{normalize_username(username)}@{INTERNAL_EMAIL_DOMAIN}"


def login_identifier_to_email(identifier: str) -> str:
    """用户名转为内部邮箱；已有邮箱账号保持原样以兼容历史数据。"""
    value = str(identifier or "").strip()
    if "@" in value:
        return value.lower()
    return username_to_auth_email(value)


class SupabaseAuth:
    def __init__(self, url: str, anon_key: str, http=None, timeout: int = 15):
        self.base_url = str(url or "").rstrip("/")
        self.anon_key = str(anon_key or "").strip()
        self.http = http or requests.Session()
        self.timeout = timeout
        if not self.base_url or not self.anon_key:
            raise ValueError("缺少 Supabase URL 或 anon key")

    def _headers(self, access_token: str = "") -> dict[str, str]:
        headers = {
            "apikey": self.anon_key,
            "Content-Type": "application/json",
        }
        if access_token:
            headers["Authorization"] = f"Bearer {access_token}"
        return headers

    def _request(self, method: str, path: str, access_token: str = "", **kwargs):
        try:
            response = self.http.request(
                method,
                f"{self.base_url}{path}",
                headers=self._headers(access_token),
                timeout=self.timeout,
                **kwargs,
            )
        except requests.RequestException as exc:
            raise AuthError("无法连接账号服务，请检查网络后重试") from exc
        if response.status_code >= 400:
            try:
                payload = response.json()
            except Exception:
                payload = {}
            message = str(payload.get("msg") or payload.get("error_description") or payload.get("error") or "")
            lowered = message.lower()
            if response.status_code == 401 and ("expired" in lowered or "过期" in message):
                raise AuthError("登录已过期，请重新登录")
            if response.status_code == 400 and ("invalid login" in lowered or "credentials" in lowered):
                raise AuthError("用户名/邮箱或密码不正确")
            if response.status_code in (401, 403):
                raise AuthError("登录已过期或凭证无效，请重新登录")
            if response.status_code == 422 and ("registered" in lowered or "已注册" in message):
                raise AuthError("该账号已经注册，请直接登录")
            if response.status_code == 429:
                raise AuthError("操作过于频繁，请稍后再试")
            raise AuthError("账号服务暂时不可用，请稍后重试")
        return response

    def sign_up(self, email: str, password: str) -> AuthResult:
        email = email.strip().lower()
        if "@" not in email or "." not in email.rsplit("@", 1)[-1]:
            raise AuthError("请输入有效的邮箱地址")
        if len(password) < 8:
            raise AuthError("密码至少需要 8 位")
        response = self._request(
            "POST",
            "/auth/v1/signup",
            json={"email": email, "password": password},
        )
        try:
            payload = response.json()
        except Exception:
            payload = {}
        session = _session_from_payload(payload)
        if session is None:
            return AuthResult(
                session=None,
                confirmation_required=True,
                message="注册成功，请先打开邮箱中的确认链接，再回来登录。",
            )
        return AuthResult(session=session, confirmation_required=False, message="注册并登录成功。")

    def sign_up_username(self, username: str, password: str) -> AuthResult:
        canonical = normalize_username(username)
        if len(password) < 8:
            raise AuthError("密码至少需要 8 位")
        response = self._request(
            "POST",
            "/auth/v1/signup",
            json={
                "email": f"{canonical}@{INTERNAL_EMAIL_DOMAIN}",
                "password": password,
                "data": {"username": canonical},
            },
        )
        try:
            session = _session_from_payload(response.json())
        except Exception:
            session = None
        if session is None:
            raise AuthError(
                "注册后未获得登录会话。请在 Supabase 关闭邮箱确认后再试，"
                "用户名账号不需要验证虚拟邮箱。"
            )
        return AuthResult(session=session, confirmation_required=False, message="注册并登录成功。")

    def sign_in(self, email: str, password: str) -> AuthSession:
        response = self._request(
            "POST",
            "/auth/v1/token?grant_type=password",
            json={"email": email.strip().lower(), "password": password},
        )
        try:
            session = _session_from_payload(response.json())
        except Exception:
            session = None
        if session is None or not session.user_id:
            raise AuthError("登录结果无效，请稍后重试")
        return session

    def sign_in_identifier(self, identifier: str, password: str) -> AuthSession:
        """界面统一入口：普通字符串按用户名处理，含 @ 的输入兼容旧邮箱账号。"""
        return self.sign_in(login_identifier_to_email(identifier), password)

    def refresh(self, refresh_token: str) -> AuthSession:
        if not refresh_token:
            raise AuthError("登录已过期，请重新登录")
        response = self._request(
            "POST",
            "/auth/v1/token?grant_type=refresh_token",
            json={"refresh_token": refresh_token},
        )
        try:
            session = _session_from_payload(response.json())
        except Exception:
            session = None
        if session is None:
            raise AuthError("刷新登录失败，请重新登录")
        return session

    def sign_out(self, access_token: str) -> bool:
        try:
            self._request("POST", "/auth/v1/logout", access_token=access_token)
            return True
        except AuthError:
            return False

    def request_password_reset(self, email: str, redirect_to: str = "") -> bool:
        body = {"email": email.strip().lower()}
        if redirect_to:
            body["redirect_to"] = redirect_to
        self._request("POST", "/auth/v1/recover", json=body)
        return True


def safe_account_label(account: str | AuthSession) -> str:
    """返回用于界面的简短账号标签，不暴露令牌。"""
    if isinstance(account, AuthSession) and account.username:
        return account.username
    email = (account.email if isinstance(account, AuthSession) else account) or ""
    email = email.strip().lower()
    suffix = f"@{INTERNAL_EMAIL_DOMAIN}"
    if email.endswith(suffix):
        return email[:-len(suffix)]
    if "@" not in email:
        return quote(email[:24]) or "已登录用户"
    return email
