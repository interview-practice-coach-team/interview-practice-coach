"""限时训练与逐轮文字/口头切换界面测试。"""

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


def test_timer_thinking_mode_switch_and_expired_submit():
    at = run_app()
    assert not at.exception, at.exception
    timed = next(
        field for field in at.checkbox if field.label == "启用思考与回答限时"
    )
    timed.set_value(True)
    next(field for field in at.number_input if field.label == "思考时间（秒）").set_value(60)
    next(field for field in at.number_input if field.label == "回答时间（秒）").set_value(120)
    click(at, "开始训练")
    assert not at.exception, at.exception

    visible_info = " ".join(item.value for item in at.info)
    assert "思考时间" in visible_info, visible_info
    click(at, "提前开始回答")
    assert not at.exception, at.exception

    answer_radio = next(
        field for field in at.radio if field.label == "回答方式（本题内可随时切换）"
    )
    draft = next(field for field in at.text_area if field.label == "你的回答")
    draft.set_value("我已经写好的回答草稿")
    answer_radio.set_value("口头回答").run()
    assert not at.exception, at.exception
    transcript = next(
        field for field in at.text_area if field.label == "转写结果（可编辑）"
    )
    assert transcript.value == "我已经写好的回答草稿"
    profile = next(
        field for field in at.selectbox if field.label == "语音识别模式"
    )
    assert "最准" in " ".join(profile.options), profile.options
    assert "最快" in " ".join(profile.options), profile.options
    assert "最准" in str(profile.value), f"默认识别模式应为 small：{profile.value}"
    captions = " ".join(item.value for item in at.caption)
    assert "录音小贴士" in captions, captions
    assert "用当前模式重新转写" in captions, captions
    source = (ROOT / "app.py").read_text(encoding="utf-8")
    assert "面部表情与仪态参考（可选，需摄像头）" in source

    timer = dict(at.session_state["round_timer"])
    timer["phase"] = "expired"
    timer["deadline"] = 0
    timer["answer_deadline"] = 0
    at.session_state["round_timer"] = timer
    at.run()
    assert not at.exception, at.exception
    expired_field = next(
        field for field in at.text_area if field.label == "转写结果（可编辑）"
    )
    assert expired_field.disabled
    assert any(
        button.label == "确认提交到时前的内容" and not button.disabled
        for button in at.button
    ), [button.label for button in at.button]
    click(at, "确认提交到时前的内容")
    assert not at.exception, at.exception
    assert at.session_state["stage"] == "feedback"
    saved_turn = at.session_state["record"]["rounds"][0]
    assert saved_turn["answer_mode"] == "口头回答"
    assert saved_turn["timing"]["timed_out"] is True
    assert saved_turn["answer"] == "我已经写好的回答草稿"
    print("OK 限时思考、模式切换保留草稿、到时后禁止编辑仍可提交")


def main():
    test_timer_thinking_mode_switch_and_expired_submit()
    print("\nTIMING MODE UI TESTS PASSED")


if __name__ == "__main__":
    main()
