"""账号入口与趋势页面的 Streamlit AppTest。"""

from __future__ import annotations

import json
import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from streamlit.testing.v1 import AppTest

from core.storage import save_record


def click(at: AppTest, label: str):
    for button in at.button:
        if button.label == label:
            button.click().run()
            return
    raise AssertionError(f"找不到按钮: {label}; 当前={[b.label for b in at.button]}")


def run_with_config(config_text: str) -> AppTest:
    tmp = tempfile.TemporaryDirectory()
    path = Path(tmp.name) / "config.ini"
    path.write_text(config_text, encoding="utf-8")
    old = os.environ.get("INTERVIEW_COACH_CONFIG")
    os.environ["INTERVIEW_COACH_CONFIG"] = str(path)
    at = AppTest.from_file(str(ROOT / "app.py"), default_timeout=60)
    at.run()
    # AppTest 点击按钮会在同一进程内重新执行 app.py，测试期间必须继续指向
    # 当前临时配置；不能第一次 run 完就恢复环境变量。
    at._old_config_env = old  # type: ignore[attr-defined]
    # Keep the temporary directory alive until the test object is discarded.
    at._config_tmp = tmp  # type: ignore[attr-defined]
    return at


def test_cloud_configuration_shows_account_gate_before_training():
    at = run_with_config(
        "[llm]\nprovider=mock\n[app]\ndata_dir=data\n"
        "[supabase]\nurl=https://example.supabase.co\nanon_key=public-key\n"
    )
    assert not at.exception, at.exception
    titles = " ".join(x.value for x in at.title)
    assert "登录面试陪练官" in titles, titles
    labels = [b.label for b in at.button]
    assert "登录" in labels and "注册" in labels, labels
    assert "发送重置邮件" not in labels, "用户名账号没有真实邮箱，不能再显示邮件找回"
    assert not any(t.label == "面试场景" for t in at.selectbox), "未登录不应进入训练表单"
    input_labels = [x.label for x in at.text_input]
    assert "用户名" in input_labels and "密码" in input_labels, input_labels
    assert all("用户名" in label or "密码" in label for label in input_labels), input_labels
    print("OK 云端配置先进入账号入口")


def test_cloud_with_shared_access_code_requires_code_before_account():
    at = run_with_config(
        "[llm]\nprovider=mock\n[app]\naccess_code=classroom-code\n"
        "[supabase]\nurl=https://example.supabase.co\nanon_key=public-key\n"
    )
    assert not at.exception, at.exception
    assert any("请输入访问码" in x.value for x in at.caption), "启用共享访问码时应先阻止公开注册"
    assert not any(x.label == "用户名" for x in at.text_input)
    at.text_input[0].set_value("classroom-code")
    click(at, "进入")
    assert any("登录面试陪练官" in x.value for x in at.title)
    print("OK 云端模式先通过共享访问码再到个人账号")


def test_local_configuration_remains_offline_compatible():
    at = run_with_config("[llm]\nprovider=mock\n[app]\ndata_dir=data\n")
    assert not at.exception, at.exception
    titles = " ".join(x.value for x in at.title)
    assert "开始一次面试训练" in titles, titles
    print("OK 未配置 Supabase 时保持本地离线入口")


def test_trend_page_reads_saved_records_and_shows_rates():
    with tempfile.TemporaryDirectory() as tmp:
        def record(sid, created, rows):
            return {
                "session_id": sid,
                "scene": "学生组织面试",
                "role": "候选人",
                "goal": "练表达",
                "created_at": created,
                "rounds": [{"components": row} for row in rows],
            }

        yes = {"present": True, "by": "program", "evidence": []}
        no = {"present": False, "by": "program", "evidence": []}
        save_record(record("s1", "2026-12-20 10:00:00", [{
            "具体经历": yes, "自己的行动": yes, "结果": no, "数字": yes
        }]), tmp)
        save_record(record("s2", "2026-12-21 10:00:00", [{
            "具体经历": no, "自己的行动": yes, "结果": yes, "数字": yes
        }]), tmp)
        at = run_with_config(
            f"[llm]\nprovider=mock\n[app]\ndata_dir={Path(tmp).as_posix()}\n"
        )
        click(at, "查看训练趋势")
        assert not at.exception, at.exception
        titles = " ".join(x.value for x in at.title)
        assert "跨次训练趋势" in titles, titles
        visible = " ".join(x.value for x in at.markdown)
        assert "训练 2 次" in visible and "具体经历" in visible and "50.0%" in visible, visible
        assert any("至少完成两次" not in x.value for x in at.info)
        print("OK 趋势页展示两次训练及成分出现率")


def test_save_failure_keeps_feedback_and_never_claims_saved():
    with tempfile.TemporaryDirectory() as tmp:
        blocked_path = Path(tmp) / "not-a-directory"
        blocked_path.write_text("blocks directory creation", encoding="utf-8")
        at = run_with_config(
            f"[llm]\nprovider=mock\n[app]\ndata_dir={blocked_path.as_posix()}\n"
        )
        at.selectbox[0].set_value("学生组织面试")
        click(at, "开始训练")
        answer = "我负责组织迎新活动，最终有80人参加，效果不错。"
        for i in range(4):
            at.text_area[0].set_value(answer)
            click(at, "提交回答")
            if i < 3:
                click(at, "下一题")
        click(at, "结束并保存")
        assert not at.exception, at.exception
        errors = " ".join(x.value for x in at.error)
        titles = " ".join(x.value for x in at.title)
        assert "保存失败" in errors, errors
        assert "本次训练已保存" not in titles, titles
        assert not any("记录已落盘" in x.value for x in at.success)
        assert any(b.label == "结束并保存" and not b.disabled for b in at.button)
        print("OK 保存失败时保留进度且不显示假成功")


def main():
    old = os.environ.get("INTERVIEW_COACH_CONFIG")
    try:
        test_cloud_configuration_shows_account_gate_before_training()
        test_cloud_with_shared_access_code_requires_code_before_account()
        test_local_configuration_remains_offline_compatible()
        test_trend_page_reads_saved_records_and_shows_rates()
        test_save_failure_keeps_feedback_and_never_claims_saved()
    finally:
        if old is None:
            os.environ.pop("INTERVIEW_COACH_CONFIG", None)
        else:
            os.environ["INTERVIEW_COACH_CONFIG"] = old
    print("\nACCOUNT UI TESTS PASSED")


if __name__ == "__main__":
    main()
