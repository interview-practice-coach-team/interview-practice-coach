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


def click(at: AppTest, label: str):
    for btn in at.button:
        if btn.label == label:
            btn.click().run()
            return
    raise AssertionError(f"找不到按钮: {label}")


def main():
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

    at.selectbox[0].set_value("学生组织面试")
    at.text_input[0].set_value("候选人")
    at.text_input[1].set_value("练习结构化表达")
    assert at.number_input[0].proto.min == 4, "界面必须至少完成四轮"
    at.number_input[0].set_value(4)
    assert any(field.label == "招聘描述 / JD（可选）" for field in at.text_area)
    click(at, "开始训练")
    assert not at.exception, f"设置提交异常: {at.exception}"
    print("OK 设置完成，生成首题")

    for i in range(4):
        at.text_area[0].set_value("我负责组织了上学期的迎新活动，最终有80多人参加，效果不错。")
        click(at, "提交回答")
        assert not at.exception, f"第{i+1}轮提交异常: {at.exception}"
        joined = " ".join(m.value for m in at.markdown)
        assert "切题" in joined and "理由" in joined and "表达" in joined
        if i == 0:
            assert "回答原文（可核验证据）" in joined, "反馈应先区分可核验的用户原文"
            assert "AI 判断" in joined, "反馈应标明哪些内容是模型判断"
        if i < 3:
            click(at, "下一题")
        print(f"OK 第{i+1}轮问答完成")

    click(at, "结束并保存")
    assert not at.exception, f"保存异常: {at.exception}"
    assert any("记录已落盘" in s.value for s in at.success), "未显示保存成功"
    print("OK 结束并保存成功")

    print("\nAPP FLOW PASSED")


if __name__ == "__main__":
    main()
