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

    timer_html = " ".join(item.value for item in at.markdown)
    assert "思考时间" in timer_html, timer_html[-1200:]
    assert 'class="timer-hud timer-thinking"' in timer_html, timer_html[-1200:]
    assert "timer-sound-thinking" in timer_html, "开始思考时应有一次轻提示音"
    click(at, "提前开始回答")
    assert not at.exception, at.exception
    timer_html = " ".join(item.value for item in at.markdown)
    assert 'class="timer-hud timer-answering"' in timer_html, timer_html[-1200:]
    assert "timer-sound-answering" in timer_html, "开始作答时应有一次轻提示音"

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
    assert not at.code, "语音转写应直接呈现为纯文字输入，不应显示代码块"
    profile = next(
        field for field in at.selectbox if field.label == "语音识别模式"
    )
    assert "最准" in " ".join(profile.options), profile.options
    assert "最快" in " ".join(profile.options), profile.options

    timer = dict(at.session_state["round_timer"])
    timer["phase"] = "expired"
    timer["deadline"] = 0
    timer["answer_deadline"] = 0
    at.session_state["round_timer"] = timer
    at.run()
    assert not at.exception, at.exception
    timer_html = " ".join(item.value for item in at.markdown)
    assert 'class="timer-hud timer-expired"' in timer_html, timer_html[-1200:]
    assert "timer-sound-timeup" in timer_html, "到时应有结束提示音"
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


def test_timer_sound_can_be_muted():
    at = run_app()
    sound = next(
        field for field in at.checkbox if str(field.label).startswith("开启限时提示音")
    )
    sound.set_value(False)
    next(
        field for field in at.checkbox if field.label == "启用思考与回答限时"
    ).set_value(True)
    click(at, "开始训练")
    assert not at.exception, at.exception
    timer_html = " ".join(item.value for item in at.markdown)
    assert "提示音已关闭" in timer_html, timer_html[-1200:]
    assert "<audio" not in timer_html, "关闭提示音后不应再输出音频标签"
    print("OK 提示音可关闭，关闭后只保留视觉倒计时")


def main():
    test_timer_thinking_mode_switch_and_expired_submit()
    test_timer_sound_can_be_muted()
    print("\nTIMING MODE UI TESTS PASSED")


if __name__ == "__main__":
    main()
