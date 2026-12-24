"""界面行为：用户设置的计划轮数到达后停止生成下一题并开放保存。"""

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


def submit_round(at: AppTest, answer: str, expect_next: bool):
    at.text_area[0].set_value(answer)
    click(at, "提交回答")
    assert not at.exception, at.exception
    if expect_next:
        assert any(button.label == "下一题" for button in at.button)
        click(at, "下一题")
        assert not at.exception, at.exception


def test_two_round_session_stops_after_round_two():
    at = run_local_app()
    assert not at.exception, at.exception
    number = at.number_input[0]
    assert number.label == "训练轮数", number.label
    assert number.proto.min == 2, number.proto.min
    assert not any(
        field.label == "招聘描述 / JD（可选）" for field in at.text_area
    ), "当前场景列表不再提供求职 JD 界面"
    number.set_value(2)
    click(at, "开始训练")

    submit_round(
        at,
        "我在课程项目中负责接口联调，最终通过了12项测试。",
        expect_next=True,
    )
    submit_round(
        at,
        "我负责整理答辩材料，记录了12项测试结果并向老师汇报。",
        expect_next=False,
    )

    progress_text = " ".join(item.text for item in at.progress)
    assert "已完成 2/2 轮" in progress_text, progress_text
    assert not any(button.label == "下一题" for button in at.button), [
        button.label for button in at.button
    ]
    assert any(
        "已达到计划轮数" in item.value
        and "结束并保存" in item.value
        for item in list(at.info) + list(at.success)
    ), (
        [item.value for item in at.info],
        [item.value for item in at.success],
    )
    assert any(
        button.label == "结束并保存" and not button.disabled
        for button in at.button
    )
    print("OK 两轮训练在第二轮反馈后停止生成下一题")


def main():
    test_two_round_session_stops_after_round_two()
    print("\nROUND LIMIT UI TESTS PASSED")


if __name__ == "__main__":
    main()
