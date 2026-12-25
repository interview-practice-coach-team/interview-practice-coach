"""读取运行配置。本地密钥只放 config.ini，仓库只保留 config.example.ini。

部署到 Streamlit Community Cloud 等云端时仓库里没有 config.ini，配置改从
Streamlit Secrets 读取（Streamlit Cloud 控制台 → Settings → Secrets）。

优先级（后者覆盖前者）：内置默认值 → Streamlit Secrets → config.ini。
因此本地有 config.ini 时行为与此前完全一致，云端则自动改用 Secrets。
load_config 的签名与返回字段保持不变。
"""

from __future__ import annotations

import configparser
from collections.abc import Mapping
from pathlib import Path

# Secrets 里允许出现的配置段，与 config.ini 的段落一一对应
_SECTIONS = ("llm", "app", "asr", "supabase")


def _as_int(value, default: int) -> int:
    try:
        return int(str(value).strip())
    except (TypeError, ValueError):
        return default


def _text(section: Mapping, key: str, default: str) -> str:
    value = section.get(key, default)
    return default if value is None else str(value).strip()


def _secret_sections() -> tuple[dict, str]:
    """把 st.secrets 取成 ({段名: {键: 值}}, 错误说明)。

    未安装 streamlit、不在 Streamlit 运行时、没有 secrets 文件都视为
    "没有 Secrets"，不影响本地 config.ini 的正常使用。但如果 secrets
    文件存在却解析失败（例如用记事本存成了带 BOM 的 UTF-8），会返回
    错误说明，供界面提示，避免云端悄悄退回样例模式。
    """
    try:
        import streamlit as st
    except ImportError:
        return {}, ""
    try:
        data = st.secrets.to_dict()
    except Exception as exc:  # StreamlitSecretNotFoundError 等
        message = str(exc)
        if "no-secrets-found" in message or "No secrets found" in message:
            return {}, ""
        return {}, f"Secrets 读取失败：{exc}"
    if not isinstance(data, Mapping):
        return {}, ""
    sections = {
        name: dict(value)
        for name in _SECTIONS
        if isinstance(value := data.get(name), Mapping)
    }
    return sections, ""


def _apply(cfg: dict, sections: Mapping) -> None:
    """把某一来源的配置合并进 cfg；缺的键保留 cfg 当前值。"""
    llm = sections.get("llm") or {}
    if llm:
        cfg["provider"] = _text(llm, "provider", cfg["provider"]).lower()
        cfg["api_base"] = _text(llm, "api_base", cfg["api_base"])
        cfg["api_key"] = _text(llm, "api_key", cfg["api_key"])
        cfg["model"] = _text(llm, "model", cfg["model"])
        cfg["timeout"] = _as_int(llm.get("timeout"), cfg["timeout"])
    app = sections.get("app") or {}
    if app:
        cfg["data_dir"] = _text(app, "data_dir", cfg["data_dir"])
        cfg["scene"] = _text(app, "scene", cfg["scene"])
        cfg["min_rounds"] = _as_int(app.get("min_rounds"), cfg["min_rounds"])
        cfg["access_code"] = _text(app, "access_code", cfg["access_code"])
    asr_sec = sections.get("asr") or {}
    if asr_sec:
        cfg["asr_model"] = _text(asr_sec, "model", cfg["asr_model"])
    supabase = sections.get("supabase") or {}
    if supabase:
        cfg["supabase_url"] = _text(supabase, "url", cfg["supabase_url"])
        cfg["supabase_anon_key"] = _text(supabase, "anon_key", cfg["supabase_anon_key"])
        cfg["supabase_records_table"] = _text(
            supabase, "records_table", cfg["supabase_records_table"]
        )


def load_config(path: str | Path = "config.ini") -> dict:
    cfg: dict = {
        "provider": "mock",
        "api_base": "",
        "api_key": "",
        "model": "",
        "timeout": 30,
        "data_dir": "data",
        "scene": "学生组织面试",
        "min_rounds": 4,
        "asr_model": "small",
        "access_code": "",
        "supabase_url": "",
        "supabase_anon_key": "",
        "supabase_records_table": "training_records",
        "config_error": "",
    }
    # 先合并云端 Secrets（本地没有 secrets 时为空），再让本地 config.ini 覆盖
    secret_sections, secret_error = _secret_sections()
    _apply(cfg, secret_sections)
    cfg["config_error"] = secret_error

    path = Path(path)
    if not path.exists():
        return cfg
    parser = configparser.ConfigParser()
    parser.read(path, encoding="utf-8")
    file_sections = {
        name: dict(parser.items(name))
        for name in _SECTIONS
        if parser.has_section(name)
    }
    _apply(cfg, file_sections)
    return cfg
