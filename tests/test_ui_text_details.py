"""多行背景与题目依据折叠展示的界面回归测试。"""

from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from streamlit.testing.v1 import AppTest


def click(at: AppTest, label: str):
    for button in at.button:
        if button.label == label:
            button.click().run()
            return
    raise AssertionError(f"找不到按钮: {label}; 当前={[b.label for b in at.button]}")


def run_app() -> AppTest:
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


def test_background_is_auto_height_text_area():
    at = run_app()
    assert not at.exception, at.exception
    assert not any(field.label == "必要背景（可选）" for field in at.text_input)
    background = next(
        field for field in at.text_area if field.label == "必要背景（可选）"
    )
    assert background.value == ""
    source = (ROOT / "app.py").read_text(encoding="utf-8")
    setup_field = source.split('background = st.text_area(', 1)[1].split(")", 1)[0]
    assert 'height="content"' in setup_field


def test_question_basis_is_collapsed_by_default():
    at = run_app()
    click(at, "开始训练")
    assert not at.exception, at.exception

    question = at.session_state["current_question"]
    question.update(
        {
            "fallback_used": True,
            "fallback_reason": "上一轮回答已有充分证据，程序已切换到下一主题。",
            "followup_quote": "我负责组织了活动",
            "check": {"followup_quote_ok": True},
            "focus_dimension": "自己的行动",
        }
    )
    at.session_state["current_question"] = question
    at.run()
    assert not at.exception, at.exception

    details = next(
        item for item in at.expander if item.label == "查看本题依据与承接说明"
    )
    assert details.proto.expanded is False
    assert any(
        "程序已切换到下一主题" in item.value for item in at.info
    ), "程序切换的原因仍应直接告诉用户"


def test_voice_errors_use_plain_language_instead_of_technical_details():
    source = (ROOT / "app.py").read_text(encoding="utf-8")
    assert 'st.warning(a["error"])' not in source
    assert "本次语音识别没有成功。请重新录音，或直接在下方输入文字。" in source
    assert "暂未生成语音节奏数据，不影响在下方继续输入文字。" in source


def main():
    test_background_is_auto_height_text_area()
    test_question_basis_is_collapsed_by_default()
    test_voice_errors_use_plain_language_instead_of_technical_details()
    print("\nUI TEXT DETAILS TESTS PASSED")


if __name__ == "__main__":
    main()
