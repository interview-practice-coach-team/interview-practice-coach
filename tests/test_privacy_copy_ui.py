"""用户输入个人 API 与摄像头前，界面必须如实说明数据如何流转。"""

from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from streamlit.testing.v1 import AppTest


def run_local_app() -> AppTest:
    tmp = tempfile.TemporaryDirectory()
    config = Path(tmp.name) / "config.ini"
    config.write_text(
        f"[llm]\nprovider=mock\n[app]\ndata_dir={(Path(tmp.name) / 'data').as_posix()}\n",
        encoding="utf-8",
    )
    old = os.environ.get("INTERVIEW_COACH_CONFIG")
    os.environ["INTERVIEW_COACH_CONFIG"] = str(config)
    at = AppTest.from_file(str(ROOT / "app.py"), default_timeout=60)
    at.run()
    at._old_config_env = old  # type: ignore[attr-defined]
    at._config_tmp = tmp  # type: ignore[attr-defined]
    return at


def click(at: AppTest, label: str):
    for button in at.button:
        if button.label == label:
            button.click().run()
            return
    raise AssertionError(f"找不到按钮: {label}")


def test_personal_api_and_camera_copy_are_truthful():
    at = run_local_app()
    assert not at.exception, at.exception
    setup_text = " ".join(item.value for item in at.caption)
    assert "请求会由本站服务端临时转发给你选择的模型服务商" in setup_text, setup_text
    assert "不会主动保存或写入训练记录、配置文件" in setup_text, setup_text
    assert "建议使用单独且设置限额的密钥" in setup_text, setup_text
    assert "绝对没有风险" not in setup_text

    click(at, "开始训练")
    assert not at.exception, at.exception
    training_text = " ".join(item.value for item in at.caption)
    assert "照片仅用于当前会话内存分析" in training_text, training_text
    assert "应用不将其保存为文件、训练记录或 Supabase" in training_text, training_text
    assert "不启用摄像头也可以正常完成文字训练" in training_text, training_text
    assert "照片只保存在本地" not in training_text
    assert "不写入磁盘" not in training_text
    print("OK 个人 API 与摄像头数据流说明清楚且不夸大")


def main():
    test_personal_api_and_camera_copy_are_truthful()
    print("\nPRIVACY COPY UI TESTS PASSED")


if __name__ == "__main__":
    main()
