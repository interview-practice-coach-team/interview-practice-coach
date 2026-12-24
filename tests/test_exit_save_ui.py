"""训练中途退出并保存的界面回归测试。"""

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
            if button.disabled:
                raise AssertionError(f"按钮被禁用: {label}")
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


def test_feedback_page_allows_early_exit_and_save():
    at = run_app()
    next(field for field in at.number_input if field.label == "训练轮数").set_value(4)
    click(at, "开始训练")
    at.text_area[0].set_value("我负责课程项目接口联调，最终通过了12项测试。")
    click(at, "提交回答")
    assert at.session_state["stage"] == "feedback"

    click(at, "退出训练")
    assert at.session_state["stage"] == "exit_confirm"
    titles = " ".join(item.value for item in at.title)
    assert "退出本次训练" in titles, titles
    info = " ".join(item.value for item in at.info)
    assert "已完成 1/4 轮" in info, info
    assert at.session_state["record"] is not None

    click(at, "继续训练")
    assert at.session_state["stage"] == "feedback"
    assert len(at.session_state["record"]["rounds"]) == 1

    click(at, "退出训练")
    click(at, "保存并退出")
    assert not at.exception, at.exception
    assert at.session_state["stage"] == "done"
    rec = at.session_state["record"]
    assert len(rec["rounds"]) == 1
    assert rec["ended_early"] is True
    assert any("本次训练已保存" in item.value for item in at.title)
    visible = " ".join(item.value for item in at.info)
    assert "提前结束" in visible and "1/4" in visible, visible
    print("OK 反馈页可中途退出并保存已完成轮次")


def test_answering_next_question_can_save_previous_progress():
    at = run_app()
    next(field for field in at.number_input if field.label == "训练轮数").set_value(4)
    click(at, "开始训练")
    at.text_area[0].set_value("第一轮回答已经完成。")
    click(at, "提交回答")
    click(at, "下一题")
    assert at.session_state["stage"] == "answering"
    assert len(at.session_state["record"]["rounds"]) == 1
    click(at, "退出训练")
    assert at.session_state["stage"] == "exit_confirm"
    click(at, "保存并退出")
    assert at.session_state["stage"] == "done"
    assert at.session_state["record"]["ended_early"] is True
    assert len(at.session_state["record"]["rounds"]) == 1
    print("OK 下一题尚未作答时可保存此前进度")


def test_exit_without_saving_discards_current_progress():
    at = run_app()
    click(at, "开始训练")
    at.text_area[0].set_value("这一轮先正常提交。")
    click(at, "提交回答")
    click(at, "退出训练")
    click(at, "不保存退出")
    assert not at.exception, at.exception
    assert at.session_state["stage"] == "setup"
    assert at.session_state["record"] is None
    print("OK 退出确认页可选择不保存并返回开始页")


def test_exit_before_any_answer_disables_save_choice():
    at = run_app()
    click(at, "开始训练")
    click(at, "退出训练")
    assert at.session_state["stage"] == "exit_confirm"
    save_button = next(item for item in at.button if item.label == "保存并退出")
    assert save_button.disabled
    assert any(item.label == "不保存退出" for item in at.button)
    assert any(item.label == "继续训练" for item in at.button)
    print("OK 尚未作答时不可保存但可退出或继续")


def main():
    test_feedback_page_allows_early_exit_and_save()
    test_answering_next_question_can_save_previous_progress()
    test_exit_without_saving_discards_current_progress()
    test_exit_before_any_answer_disables_save_choice()
    print("\nEARLY EXIT SAVE UI TESTS PASSED")


if __name__ == "__main__":
    main()
