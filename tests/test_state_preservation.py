"""进行中训练的状态保护回归测试。

这些测试模拟 Streamlit 在侧栏控件交互后的重新运行，检查已完成回答不会因为
界面重跑、查看趋势或加载历史记录而被静默覆盖。
"""

from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from streamlit.testing.v1 import AppTest

from core import repository
from core.accounts import AuthSession, SupabaseAuth
from core.storage import save_record


def click(at: AppTest, label: str) -> None:
    for button in at.button:
        if button.label == label:
            if button.disabled:
                raise AssertionError(f"按钮已禁用，无法点击: {label}")
            button.click().run()
            return
    raise AssertionError(
        f"找不到按钮: {label}; 当前按钮={[button.label for button in at.button]}"
    )


def run_with_temp_config(root: Path) -> AppTest:
    config_path = root / "config.ini"
    config_path.write_text(
        "[llm]\n"
        "provider=mock\n"
        "[app]\n"
        f"data_dir={root.as_posix()}\n",
        encoding="utf-8",
    )
    os.environ["INTERVIEW_COACH_CONFIG"] = str(config_path)
    app = AppTest.from_file(str(ROOT / "app.py"), default_timeout=60)
    app.run()
    assert not app.exception, app.exception
    return app


def seed_history_record(root: Path) -> None:
    saved = {
        "session_id": "history-seed",
        "scene": "学生组织面试",
        "role": "候选人",
        "goal": "验证历史入口",
        "created_at": "2026-12-24 09:00:00",
        "rounds": [
            {
                "question": "请介绍一次组织经历。",
                "answer": "我曾负责班级活动签到。",
                "feedback": {},
                "components": {},
                "checks": {},
            }
        ],
    }
    ok, message = save_record(saved, str(root))
    assert ok, message


def answer_once(app: AppTest, answer: str) -> None:
    field = next(
        (item for item in app.text_area if item.label == "你的回答"),
        None,
    )
    assert field is not None, [item.label for item in app.text_area]
    field.set_value(answer)
    click(app, "提交回答")
    assert not app.exception, app.exception


def test_api_setting_rerun_preserves_completed_rounds() -> None:
    """任何侧栏触发的普通重跑都不能丢失已完成回答。"""
    old = os.environ.get("INTERVIEW_COACH_CONFIG")
    try:
        with tempfile.TemporaryDirectory() as tmp:
            app = run_with_temp_config(Path(tmp))
            click(app, "开始训练")
            first = "第一轮：我负责迎新签到，最终接待了80名同学。"
            second = "第二轮：我协调10名志愿者，现场等待时间降到5分钟。"
            answer_once(app, first)
            click(app, "下一题")
            answer_once(app, second)

            before = [
                turn["answer"] for turn in app.session_state["record"]["rounds"]
            ]
            assert before == [first, second]

            # 模拟点击侧栏控件后 Streamlit 对脚本的普通重新运行。
            app.run()
            assert not app.exception, app.exception
            after = [
                turn["answer"] for turn in app.session_state["record"]["rounds"]
            ]
            assert after == [first, second], after
            assert app.session_state["stage"] == "feedback"
            feedback_heading = " ".join(item.value for item in app.markdown)
            assert "第 2 轮 · 本轮反馈" in feedback_heading
        print("OK 普通重跑保留全部已完成回答")
    finally:
        if old is None:
            os.environ.pop("INTERVIEW_COACH_CONFIG", None)
        else:
            os.environ["INTERVIEW_COACH_CONFIG"] = old


def test_active_training_disables_destructive_navigation() -> None:
    """未保存训练进行中，不应允许侧栏静默切换并覆盖当前记录。"""
    old = os.environ.get("INTERVIEW_COACH_CONFIG")
    try:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            seed_history_record(root)
            app = run_with_temp_config(root)
            click(app, "开始训练")
            answer_once(
                app,
                "我负责组织迎新活动，统筹10名志愿者，最终有80人参加。",
            )

            buttons = {button.key: button for button in app.button if button.key}
            assert "btn_trend" in buttons, buttons
            assert "btn_view" in buttons, buttons
            assert "btn_cont" in buttons, buttons
            assert buttons["btn_trend"].disabled, (
                "训练进行中仍可点击侧栏“查看训练趋势”，会离开未保存训练页"
            )
            assert buttons["btn_view"].disabled, (
                "训练进行中仍可加载历史记录“查看”，会覆盖当前 record"
            )
            assert buttons["btn_cont"].disabled, (
                "训练进行中仍可点击历史“继续此训练”，会覆盖当前 record"
            )
        print("OK 进行中训练禁用会丢失/覆盖状态的侧栏入口")
    finally:
        if old is None:
            os.environ.pop("INTERVIEW_COACH_CONFIG", None)
        else:
            os.environ["INTERVIEW_COACH_CONFIG"] = old


def test_completed_answers_remain_visible_in_active_training() -> None:
    """训练页应提供已完成回答的固定入口，避免用户误以为重跑后回答消失。"""
    old = os.environ.get("INTERVIEW_COACH_CONFIG")
    try:
        with tempfile.TemporaryDirectory() as tmp:
            app = run_with_temp_config(Path(tmp))
            click(app, "开始训练")
            first = "第一轮：我负责迎新签到，最终接待了80名同学。"
            second = "第二轮：我协调10名志愿者，现场等待时间降到5分钟。"
            answer_once(app, first)
            click(app, "下一题")
            answer_once(app, second)
            app.run()

            labels = [item.label for item in app.expander]
            assert any(label.startswith("已完成回答") for label in labels), labels
            assert any("2" in label for label in labels if label.startswith("已完成回答"))
        print("OK 进行中训练可回看全部已完成回答")
    finally:
        if old is None:
            os.environ.pop("INTERVIEW_COACH_CONFIG", None)
        else:
            os.environ["INTERVIEW_COACH_CONFIG"] = old


def test_active_logout_requires_explicit_confirmation() -> None:
    """训练未保存时，一次退出点击只能请求确认，不能立即清空记录。"""
    old_env = os.environ.get("INTERVIEW_COACH_CONFIG")
    original_builder = repository.build_record_store
    original_sign_out = SupabaseAuth.sign_out
    try:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            config_path = root / "config.ini"
            config_path.write_text(
                "[llm]\n"
                "provider=mock\n"
                "[app]\n"
                f"data_dir={(root / 'data').as_posix()}\n"
                "[supabase]\n"
                "url=https://example.supabase.co\n"
                "anon_key=public-key\n",
                encoding="utf-8",
            )
            os.environ["INTERVIEW_COACH_CONFIG"] = str(config_path)
            repository.build_record_store = lambda cfg, session=None, **kwargs: repository.LocalRecordStore(
                str(root / "data")
            )
            SupabaseAuth.sign_out = lambda self, access_token: True

            app = AppTest.from_file(str(ROOT / "app.py"), default_timeout=60)
            app.session_state["account_session"] = AuthSession(
                "access",
                "refresh",
                "user-1",
                "student01@example.invalid",
                "3600",
                "student01",
            )
            app.run()
            click(app, "开始训练")
            answer_once(
                app,
                "我负责课程项目接口联调，最终通过了12项测试。",
            )
            preserved = app.session_state["record"]

            click(app, "退出登录")
            assert app.session_state["account_session"] is not None
            assert app.session_state["record"] is preserved
            assert app.session_state["stage"] == "feedback"
            labels = [button.label for button in app.button]
            assert "确认退出并放弃训练" in labels, labels
            assert "继续当前训练" in labels, labels

            click(app, "继续当前训练")
            assert app.session_state["record"] is preserved
            assert app.session_state["stage"] == "feedback"

            click(app, "退出登录")
            click(app, "确认退出并放弃训练")
            assert app.session_state["account_session"] is None
            assert app.session_state["record"] is None
            assert app.session_state["stage"] == "setup"
        print("OK 未保存训练时退出登录必须二次确认")
    finally:
        repository.build_record_store = original_builder
        SupabaseAuth.sign_out = original_sign_out
        if old_env is None:
            os.environ.pop("INTERVIEW_COACH_CONFIG", None)
        else:
            os.environ["INTERVIEW_COACH_CONFIG"] = old_env


def main() -> None:
    test_api_setting_rerun_preserves_completed_rounds()
    test_active_training_disables_destructive_navigation()
    test_completed_answers_remain_visible_in_active_training()
    test_active_logout_requires_explicit_confirmation()
    print("\nSTATE PRESERVATION TESTS PASSED")


if __name__ == "__main__":
    main()
