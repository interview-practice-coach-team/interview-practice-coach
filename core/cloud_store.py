"""通过 Supabase PostgREST 保存和读取当前用户的训练记录。"""

from __future__ import annotations

import re
from urllib.parse import quote

import requests


class CloudStoreError(RuntimeError):
    def __init__(self, message: str, status_code: int | None = None):
        super().__init__(message)
        self.status_code = status_code


class CloudTrainingStore:
    def __init__(
        self,
        url: str,
        anon_key: str,
        access_token: str,
        table: str = "training_records",
        http=None,
        timeout: int = 15,
    ):
        self.base_url = str(url or "").rstrip("/")
        self.anon_key = str(anon_key or "").strip()
        self.access_token = str(access_token or "").strip()
        self.http = http or requests.Session()
        self.timeout = timeout
        if not self.base_url or not self.anon_key or not self.access_token:
            raise ValueError("缺少 Supabase 云端记录配置或登录令牌")
        if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", table):
            raise ValueError("非法的数据表名")
        self.table = table

    def _request(self, method: str, query: str = "", **kwargs):
        headers = {
            "apikey": self.anon_key,
            "Authorization": f"Bearer {self.access_token}",
            "Content-Type": "application/json",
        }
        headers.update(kwargs.pop("headers", {}))
        try:
            response = self.http.request(
                method,
                f"{self.base_url}/rest/v1/{self.table}{query}",
                headers=headers,
                timeout=self.timeout,
                **kwargs,
            )
        except requests.RequestException as exc:
            raise CloudStoreError("无法连接云端记录服务，请检查网络") from exc
        if response.status_code >= 400:
            if response.status_code in (401, 403):
                raise CloudStoreError(
                    "登录已过期或无权访问该记录，请重新登录",
                    status_code=response.status_code,
                )
            raise CloudStoreError(
                f"云端记录服务返回错误（{response.status_code}）",
                status_code=response.status_code,
            )
        return response

    @staticmethod
    def _rows(response) -> list[dict]:
        try:
            payload = response.json()
        except Exception as exc:
            raise CloudStoreError("云端返回内容无法解析") from exc
        if not isinstance(payload, list):
            raise CloudStoreError("云端返回格式不正确")
        return [item["record"] for item in payload if isinstance(item, dict) and isinstance(item.get("record"), dict)]

    def save_record(
        self,
        record: dict,
        user_id: str,
        raise_on_error: bool = False,
    ) -> tuple[bool, str]:
        session_id = str(record.get("session_id") or "").strip()
        if not session_id or not user_id:
            return False, "缺少训练编号或用户编号，拒绝保存"
        payload = {
            "user_id": user_id,
            "session_id": session_id,
            "scene": str(record.get("scene") or ""),
            "created_at": str(record.get("created_at") or ""),
            "record": record,
        }
        try:
            self._request(
                "POST",
                "?on_conflict=session_id",
                json=payload,
                headers={"Prefer": "resolution=merge-duplicates,return=minimal"},
            )
            response = self._request(
                "GET",
                f"?user_id=eq.{quote(user_id)}&session_id=eq.{quote(session_id)}&select=record",
            )
            rows = self._rows(response)
        except CloudStoreError as exc:
            if raise_on_error:
                raise
            return False, str(exc)
        if not rows or rows[0] != record:
            return False, "云端读回校验不一致，记录尚未确认保存"
        return True, "ok"

    def list_full_records(self, user_id: str, limit: int = 100) -> list[dict]:
        if not user_id:
            return []
        safe_limit = max(1, min(100, int(limit)))
        response = self._request(
            "GET",
            f"?user_id=eq.{quote(user_id)}&select=record&order=created_at.desc&limit={safe_limit}",
        )
        return self._rows(response)

    def list_records(self, user_id: str, limit: int = 100) -> list[dict]:
        records = self.list_full_records(user_id, limit=limit)
        return [
            {
                "session_id": rec.get("session_id", ""),
                "scene": rec.get("scene", ""),
                "created_at": rec.get("created_at", ""),
                "rounds": len(rec.get("rounds", [])),
                "path": f"cloud:{rec.get('session_id', '')}",
            }
            for rec in records
        ]

    def load_record(
        self,
        session_id: str,
        user_id: str,
        raise_on_error: bool = False,
    ) -> tuple[dict | None, str]:
        if not session_id or not user_id:
            return None, "missing_id"
        try:
            response = self._request(
                "GET",
                f"?user_id=eq.{quote(user_id)}&session_id=eq.{quote(session_id)}&select=record",
            )
            rows = self._rows(response)
        except CloudStoreError as exc:
            if raise_on_error:
                raise
            return None, str(exc)
        if not rows:
            return None, "not_found"
        return rows[0], "ok"
