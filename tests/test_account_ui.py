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
    assert "欢迎回到面镜" in titles, titles
    labels = [b.label for b in at.button]
    assert "登录" in labels and "注册" in labels, labels
    assert "发送重置邮件" not in labels, "用户名账号没有真实邮箱，不能再显示邮件找回"
    assert not any(t.label == "面试场景" for t in at.selectbox), "未登录不应进入训练表单"
    input_labels = [x.label for x in at.text_input]
    assert "用户名" in input_labels and "密码" in input_labels, input_labels
    assert all("用户名" in label or "密码" in label for label in input_labels), input_labels
    print("OK 云端配置先进入账号入口")


def test_auth_brand_theme_uses_celadon_tokens():
    auth_css = (ROOT / "assets" / "auth.css").read_text(encoding="utf-8")
    normalized = " ".join(auth_css.lower().split())
    required_tokens = {
        "--bg-page": "#f5f7f2",
        "--bg-surface": "#ffffff",
        "--bg-elevated": "#edf3ee",
        "--text-primary": "#17211c",
        "--text-secondary": "#52645d",
        "--accent": "#245f4e",
        "--accent-hover": "#194b3d",
        "--accent-ink": "#ffffff",
        "--brand-mark-bg": "#cdefe2",
        "--brand-mark-ink": "#113b32",
        "--border-control": "#77867f",
        "--focus-ring": "#0f766e",
        "--color-error": "#b42318",
        "--color-error-surface": "#fdecec",
        "--color-error-text": "#7a271a",
    }
    for name, value in required_tokens.items():
        assert f"{name}: {value};" in normalized, name
    for old_theme in (
        "#0f1614",
        "#18221f",
        "#1e2b27",
        "#8ad8b4",
        "#a9f0d4",
        "#c8f56a",
        "#c8f46b",
    ):
        assert old_theme not in normalized, old_theme
    assert "border-color: var(--focus-ring)" in normalized
    assert "outline: 3px solid var(--focus-ring)" in normalized
    assert "max-width: 420px !important;" in normalized
    assert "background: var(--accent-hover)" in normalized
    assert "background: var(--brand-mark-bg)" in normalized
    assert normalized.count("min-height: 48px;") >= 2
    assert normalized.count("font-size: 1rem;") >= 3

    source = (ROOT / "app.py").read_text(encoding="utf-8")
    assert 'page_title="面镜 · AI 面试陪练与复盘"' in source
    assert 'st.title("欢迎回到面镜")' in source
    assert 'st.sidebar.title("面镜")' in source
    assert 'st.sidebar.caption("AI 面试陪练与复盘")' in source
    print("OK 登录页使用语义化青瓷镜面绿品牌变量")


def test_access_gate_uses_mianjing_brand():
    at = run_with_config(
        "[llm]\nprovider=mock\n"
        "[app]\ndata_dir=data\naccess_code=1234\n"
    )
    assert not at.exception, at.exception
    titles = " ".join(item.value for item in at.title)
    captions = " ".join(item.value for item in at.caption)
    assert "面镜" in titles, titles
    assert "AI 面试陪练与复盘" in captions, captions
    assert "请输入访问码" in captions, captions
    print("OK 访问码页使用面镜品牌与用途说明")


def test_registration_validation_reports_all_problems_together():
    at = run_with_config(
        "[llm]\nprovider=mock\n[app]\ndata_dir=data\n"
        "[supabase]\nurl=https://example.supabase.co\nanon_key=public-key\n"
    )
    next(field for field in at.text_input if "用户名（" in field.label).set_value("")
    next(field for field in at.text_input if field.label == "设置密码（至少 8 位）").set_value("123")
    next(field for field in at.text_input if field.label == "确认密码").set_value("456")
    click(at, "注册")
    assert not at.exception, at.exception
    errors = " ".join(item.value for item in at.error)
    assert "4—24 位" in errors, errors
    assert "密码至少需要 8 位" in errors, errors
    assert "两次输入的密码不一致" in errors, errors
    assert "请修改以下内容后重试" in errors, errors
    print("OK 注册表单一次提示全部校验问题")


def test_auth_forms_use_expected_autocomplete_and_support_show_password():
    at = run_with_config(
        "[llm]\nprovider=mock\n[app]\ndata_dir=data\n"
        "[supabase]\nurl=https://example.supabase.co\nanon_key=public-key\n"
    )
    fields = {field.label: field for field in at.text_input}
    assert fields["用户名"].proto.autocomplete == "username"
    assert fields["密码"].proto.autocomplete == "current-password"
    assert fields["用户名（4—24 位字母、数字或下划线）"].proto.autocomplete == "username"
    assert fields["设置密码（至少 8 位）"].proto.autocomplete == "new-password"
    assert fields["确认密码"].proto.autocomplete == "new-password"

    assert fields["密码"].proto.type == 1
    assert fields["设置密码（至少 8 位）"].proto.type == 1
    assert fields["确认密码"].proto.type == 1
    assert not any(item.label == "显示密码" for item in at.toggle), (
        "应使用密码框字段内的原生显示切换，不能增加会重跑并清空表单的全局开关"
    )
    print("OK 登录注册使用正确自动填充语义并保留字段内密码显示切换")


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
        assert not any("当前只有一次训练" in x.value for x in at.info)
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
        test_auth_brand_theme_uses_celadon_tokens()
        test_access_gate_uses_mianjing_brand()
        test_registration_validation_reports_all_problems_together()
        test_auth_forms_use_expected_autocomplete_and_support_show_password()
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
