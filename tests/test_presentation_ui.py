"""项目答辩 PPT 上传与页码依据界面测试。"""

from __future__ import annotations

import io
import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from pptx import Presentation
from pptx.util import Inches
from streamlit.testing.v1 import AppTest


def click(at: AppTest, label: str):
    for button in at.button:
        if button.label == label:
            button.click().run()
            return
    raise AssertionError(f"找不到按钮: {label}; 当前={[b.label for b in at.button]}")


def make_pptx() -> bytes:
    prs = Presentation()
    cover = prs.slides.add_slide(prs.slide_layouts[6])
    box = cover.shapes.add_textbox(Inches(0.5), Inches(0.5), Inches(8), Inches(0.8))
    box.text_frame.text = "图书借阅项目答辩"

    content = prs.slides.add_slide(prs.slide_layouts[6])
    title = content.shapes.add_textbox(Inches(0.5), Inches(0.3), Inches(8), Inches(0.7))
    title.text_frame.text = "接口优化结果"
    body = content.shapes.add_textbox(Inches(0.5), Inches(1.2), Inches(8), Inches(1.0))
    body.text_frame.text = "我负责接口联调，响应时间降低60%，最终通过12项测试。"
    buf = io.BytesIO()
    prs.save(buf)
    return buf.getvalue()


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


def test_project_defense_requires_ppt_then_shows_slide_evidence():
    at = run_app()
    next(field for field in at.selectbox if field.label == "面试场景").set_value("项目答辩")
    click(at, "开始训练")
    assert not at.exception, at.exception
    errors = " ".join(item.value for item in at.error)
    assert "必须先上传" in errors and "pptx" in errors, errors

    uploader = next(field for field in at.file_uploader if "项目答辩 PPT" in field.label)
    uploader.upload(
        "defense.pptx",
        make_pptx(),
        "application/vnd.openxmlformats-officedocument.presentationml.presentation",
    )
    click(at, "开始训练")
    assert not at.exception, at.exception
    captions = " ".join(item.value for item in at.caption)
    details = next(
        item for item in at.expander if item.label == "查看本题依据与承接说明"
    )
    assert details.proto.expanded is False
    assert "问题依据：PPT 第 2 页" in captions, captions
    assert "该页原句（已核验）：我负责接口联调，响应时间降低60%" in captions, captions
    assert "项目 PPT：2 页" in captions, captions
    print("OK 项目答辩要求 PPT，并将已核验页码与原句折叠展示")


def main():
    test_project_defense_requires_ppt_then_shows_slide_evidence()
    print("\nPRESENTATION UI TESTS PASSED")


if __name__ == "__main__":
    main()
