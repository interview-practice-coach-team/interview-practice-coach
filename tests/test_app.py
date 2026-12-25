"""界面流程自测：用 Streamlit AppTest 无浏览器跑通完整路径。

    python tests/test_app.py
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from streamlit.testing.v1 import AppTest

from core.config import load_config
from core.llm import OpenAICompatInterviewer


def click(at: AppTest, label: str):
    for btn in at.button:
        if btn.label == label:
            btn.click().run()
            return
    raise AssertionError(f"找不到按钮: {label}")


def main():
    source = (ROOT / "app.py").read_text(encoding="utf-8")
    assert 'initial_sidebar_state="auto"' in source, "宽屏展开侧栏、窄屏收起侧栏"
    assert "--coach-accent" not in source, "应只保留共享主题，不能继续叠加旧蓝绿色内联 CSS"
    assert "expanded=cfg.get(\"provider\") == \"mock\"" not in source, "API 设置不应默认展开挤占导航"
    assert "当前未保存训练只保留在本次页面会话" in source, "训练页应明确提示刷新会丢失未保存进度"

    cfg = load_config(str(ROOT / "config.ini"))
    access_code = (cfg.get("access_code") or "").strip()

    at = AppTest.from_file(str(ROOT / "app.py"), default_timeout=60)
    at.run()
    assert not at.exception, f"启动异常: {at.exception}"

    # 若 config.ini 设置了访问码，启动会停在密码页，先通过它再进设置页。
    if access_code:
        at.text_input[0].set_value(access_code)
        click(at, "进入")
        print("OK 通过访问码")
    print("OK 启动进入设置页")

    assert any(field.label == "API 密钥" for field in at.text_input), "侧边栏应提供 API 密钥入口"
    assert any(field.label == "API 服务商" for field in at.selectbox), "侧边栏应提供服务商选择"
    original_test_connection = OpenAICompatInterviewer.test_connection
    OpenAICompatInterviewer.test_connection = lambda self: None
    try:
        next(field for field in at.text_input if field.label == "API 密钥").set_value(
            "test-key"
        )
        click(at, "测试并启用")
        assert not at.exception, f"API 设置异常: {at.exception}"
        assert any(
            "真实调用 · deepseek-chat" in item.value for item in at.markdown
        ), "API 测试成功后应切换到真实模型模式"
        click(at, "清除个人 API 密钥")
        assert not at.exception, f"清除 API 设置异常: {at.exception}"
        assert any(
            "样例模式（离线，无真实 AI）" in item.value for item in at.markdown
        ), "清除个人密钥后应恢复应用默认模式"
    finally:
        OpenAICompatInterviewer.test_connection = original_test_connection
    print("OK 页面内 API 设置可启用并清除")

    next(field for field in at.selectbox if field.label == "面试场景").set_value(
        "学生组织面试"
    )
    next(field for field in at.text_input if field.label == "你的角色").set_value("候选人")
    next(field for field in at.text_input if field.label == "这次想练什么").set_value(
        "练习结构化表达"
    )
    assert at.number_input[0].label == "训练轮数", at.number_input[0].label
    assert at.number_input[0].proto.min == 2, "界面应允许设置两轮"
    at.number_input[0].set_value(4)
    assert not any(field.label == "招聘描述 / JD（可选）" for field in at.text_area)
    click(at, "开始训练")
    assert not at.exception, f"设置提交异常: {at.exception}"
    print("OK 设置完成，生成首题")

    for i in range(4):
        answer = (
            "是啥"
            if i == 0
            else "我负责组织了上学期的迎新活动，最终有80多人参加，效果不错。"
        )
        at.text_area[0].set_value(answer)
        click(at, "提交回答")
        assert not at.exception, f"第{i+1}轮提交异常: {at.exception}"
        joined = " ".join(m.value for m in at.markdown)
        ui_text = (
            joined
            + " ".join(m.value for m in at.warning)
            + " ".join(m.value for m in at.info)
        )
        if i == 0:
            assert "回答证据判断 · 证据不足" in joined
            assert "样例模式规则判断（非 AI）" in " ".join(
                caption.value for caption in at.caption
            )
            assert "AI 判断 ·" not in joined
            assert "本轮只改一件事" in joined, "反馈页顶部应只给一个练习重点"
            assert "先把一件事讲完整" in joined, "太短回答应先练把一件事讲完整"
            assert "本轮面部与仪态观察" not in joined, "未开启摄像头时不应显示面部占位卡片"
            assert "本轮未采样面部/仪态数据" not in ui_text, "未采样时不再显示占位提示"
            assert "第 1 轮 · 本轮反馈" in joined, "反馈页应标明刚完成的轮次"
        else:
            assert "切题" in joined and "理由" in joined and "表达" in joined
            if i == 1:
                assert "样例模式" in ui_text, "离线规则反馈必须明确标注为样例"
                assert "本轮只改一件事" in joined, "反馈页顶部应给出一个练习重点"
                fill_button = next(
                    (b for b in at.button if b.label == "把补全模板填入重答框"),
                    None,
                )
                assert fill_button is not None, "缺失成分应提供可填入的补全模板"
                fill_button.click().run()
                assert not at.exception, f"填入补全模板异常: {at.exception}"
                reanswer_field = next(
                    field for field in at.text_area if field.label == "再答一遍"
                )
                assert "涉及" in reanswer_field.value and "真实" in reanswer_field.value, (
                    f"补全模板应填入重答框：{reanswer_field.value!r}"
                )
                reanswer_field.set_value(
                    "有一次我负责组织迎新活动，统筹10名志愿者，最终到场80人。"
                )
                click(at, "提交重答")
                assert not at.exception, f"重答提交异常: {at.exception}"
                comparison = " ".join(item.value for item in at.markdown)
                comparison += " " + " ".join(item.value for item in at.caption)
                assert "第一次回答原文" in comparison, "重答区应显示第一版完整原回答"
                assert answer in comparison, "第一版原回答不能被省略"
                assert "成分变化（程序判定）" in comparison, "重答后应显示成分变化"
                assert "（补上）" in comparison, "补上缺失成分时应明确标注"
        if i < 3:
            click(at, "下一题")
            if i == 0:
                next_page = " ".join(m.value for m in at.markdown)
                assert "第 2 轮 · 面试官提问" in next_page, "下一题应进入下一轮而非继续显示上一轮"
        print(f"OK 第{i+1}轮问答完成")

    click(at, "结束并保存")
    assert not at.exception, f"保存异常: {at.exception}"
    assert any("记录已落盘" in s.value for s in at.success), "未显示保存成功"
    assert any(
        "blessing-card" in item.value for item in at.markdown
    ), "结束页应显示与场景匹配的祝福卡片"
    print("OK 结束并保存成功")

    print("\nAPP FLOW PASSED")


if __name__ == "__main__":
    main()
