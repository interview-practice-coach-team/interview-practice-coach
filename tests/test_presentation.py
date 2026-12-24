"""PPT 解析与页码证据调度测试。"""

from __future__ import annotations

import base64
import io
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from docx import Document
from pptx import Presentation
from pptx.chart.data import ChartData
from pptx.enum.chart import XL_CHART_TYPE
from pptx.util import Inches

from core.presentation import (
    parse_presentation,
    parse_script,
    presentation_candidates,
    safe_presentation_question,
)


PNG_1X1 = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAusB9Wl2nYQAAAAASUVORK5CYII="
)


def check(label: str, condition: bool, detail: str = "") -> None:
    if not condition:
        raise AssertionError(f"{label}: {detail}")
    print(f"[PASS] {label}" + (f" -> {detail}" if detail else ""))


def make_pptx() -> bytes:
    prs = Presentation()

    cover = prs.slides.add_slide(prs.slide_layouts[6])
    box = cover.shapes.add_textbox(Inches(0.7), Inches(0.7), Inches(8), Inches(1))
    box.text_frame.text = "图书借阅系统"

    content = prs.slides.add_slide(prs.slide_layouts[6])
    title = content.shapes.add_textbox(Inches(0.5), Inches(0.3), Inches(8), Inches(0.6))
    title.text_frame.text = "接口优化结果"
    body = content.shapes.add_textbox(Inches(0.5), Inches(1.0), Inches(7), Inches(1.0))
    body.text_frame.text = "我负责接口联调，响应时间降低60%，最终通过12项测试。"

    table_shape = content.shapes.add_table(
        2, 2, Inches(0.5), Inches(2.2), Inches(5.2), Inches(1.2)
    )
    table = table_shape.table
    table.cell(0, 0).text = "指标"
    table.cell(0, 1).text = "数值"
    table.cell(1, 0).text = "优化前"
    table.cell(1, 1).text = "100ms"

    chart_data = ChartData()
    chart_data.categories = ["优化前", "优化后"]
    chart_data.add_series("响应时间", (100.0, 40.0))
    content.shapes.add_chart(
        XL_CHART_TYPE.COLUMN_CLUSTERED,
        Inches(0.5),
        Inches(3.6),
        Inches(5.0),
        Inches(2.8),
        chart_data,
    )

    picture_slide = prs.slides.add_slide(prs.slide_layouts[6])
    pic_title = picture_slide.shapes.add_textbox(
        Inches(0.5), Inches(0.3), Inches(8), Inches(0.6)
    )
    pic_title.text_frame.text = "用户反馈截图"
    picture_slide.shapes.add_picture(
        io.BytesIO(PNG_1X1), Inches(0.5), Inches(1.2), Inches(1.0), Inches(1.0)
    )

    buf = io.BytesIO()
    prs.save(buf)
    return buf.getvalue()


class FakeOCR:
    def __init__(self):
        self.calls = 0

    def __call__(self, image_bytes: bytes):
        self.calls += 1
        check("OCR 只收到图片字节且不把原图写入结果", isinstance(image_bytes, bytes))
        return ["用户反馈：页面更清楚", "满意度 92%"]


def test_parse_presentation_extracts_slides_tables_charts_and_ocr():
    print("== PPT 逐页解析 ==")
    fake = FakeOCR()
    parsed = parse_presentation(
        "defense.pptx", make_pptx(), enable_ocr=True, ocr_engine=fake
    )

    check("识别三页 PPT", parsed["slide_count"] == 3, str(parsed["slide_count"]))
    check("文件名和哈希存在", parsed["filename"] == "defense.pptx" and len(parsed["sha256"]) == 64)
    slides = parsed["slides"]
    check("第一页是封面并保留页码", slides[0]["slide_number"] == 1 and "图书借阅系统" in slides[0]["title"])

    second = slides[1]
    check("第二页正文和表格进入可检索文本", "响应时间降低60%" in second["searchable_text"] and "100ms" in second["searchable_text"])
    check("原生图表分类进入文本", "优化前" in second["searchable_text"] and "优化后" in second["searchable_text"])
    check(
        "原生图表数值被结构化读取",
        second["charts"]
        and second["charts"][0]["series"][0]["name"] == "响应时间"
        and second["charts"][0]["series"][0]["values"] == [100.0, 40.0],
        str(second["charts"]),
    )

    third = slides[2]
    check("嵌入图片调用 OCR", fake.calls == 1, str(fake.calls))
    check("OCR 文字进入第三页可检索文本", "满意度 92%" in third["searchable_text"])
    check("第三页保留图片数量而非原图", third["image_count"] == 1)
    serialized = json.dumps(parsed, ensure_ascii=False)
    check("解析结果不包含原图字节或 base64", "image_bytes" not in serialized and "iVBORw0KGgo" not in serialized)


def test_presentation_candidates_avoid_third_question_on_same_focus():
    print("== PPT 焦点候选与重复约束 ==")
    presentation = parse_presentation(
        "defense.pptx", make_pptx(), enable_ocr=False
    )
    candidates = presentation_candidates({"rounds": []}, presentation)
    check("内容页优先于封面", candidates and candidates[0]["slide_number"] == 2, str(candidates[:2]))
    check(
        "结果型内容包含结果/数据关注方向",
        any(item["focus_dimension"] == "结果证据" for item in candidates)
        and any(item["focus_dimension"] == "数据可信度" for item in candidates),
        str([(x["slide_number"], x["focus_dimension"]) for x in candidates]),
    )

    asked_twice = {
        "rounds": [
            {"presentation_focus_id": "slide-2:结果证据", "focus_dimension": "结果证据"},
            {"presentation_focus_id": "slide-2:结果证据", "focus_dimension": "结果证据"},
        ]
    }
    after = presentation_candidates(asked_twice, presentation)
    check(
        "同一页码与关注方向问满两次后不再成为候选",
        not any(
            item["slide_number"] == 2 and item["focus_dimension"] == "结果证据"
            for item in after
        ),
        str([(x["slide_number"], x["focus_dimension"]) for x in after]),
    )


def test_safe_question_uses_real_slide_quote():
    print("== 页码安全兜底题 ==")
    presentation = parse_presentation(
        "defense.pptx", make_pptx(), enable_ocr=False
    )
    target = presentation_candidates({"rounds": []}, presentation)[0]
    question, quote = safe_presentation_question([], target)
    slide = next(s for s in presentation["slides"] if s["slide_number"] == target["slide_number"])
    check("兜底题引用真实页标题", quote and quote in slide["searchable_text"], quote)
    check("兜底题明确指出页码", f"第 {target['slide_number']} 页" in question, question)
    check("兜底题明确关注方向", target["focus_dimension"] in question, question)


def test_parse_script_txt_markdown_and_docx():
    print("== 可选答辩稿解析 ==")
    check("TXT 答辩稿", parse_script("script.txt", "项目背景\n方案说明".encode("utf-8")) == "项目背景\n方案说明")
    check("Markdown 答辩稿", parse_script("script.md", "# 标题\n正文".encode("utf-8")) == "# 标题\n正文")

    doc = Document()
    doc.add_paragraph("第一段答辩稿")
    doc.add_paragraph("第二段答辩稿")
    buf = io.BytesIO()
    doc.save(buf)
    text = parse_script("script.docx", buf.getvalue())
    check("DOCX 答辩稿", "第一段答辩稿" in text and "第二段答辩稿" in text, text)


def test_grouped_picture_and_text_are_not_silently_skipped():
    prs = Presentation()
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    group = slide.shapes.add_group_shape()
    box = group.shapes.add_textbox(Inches(0.5), Inches(0.5), Inches(6), Inches(0.8))
    box.text_frame.text = "组合形状中的文字"
    group.shapes.add_picture(
        io.BytesIO(PNG_1X1), Inches(0.5), Inches(1.4), Inches(1.0), Inches(1.0)
    )
    buf = io.BytesIO()
    prs.save(buf)

    fake = FakeOCR()
    parsed = parse_presentation(
        "grouped.pptx", buf.getvalue(), enable_ocr=True, ocr_engine=fake
    )
    slide_text = parsed["slides"][0]["searchable_text"]
    check("组合内文字被读取", "组合形状中的文字" in slide_text, slide_text)
    check("组合内图片被 OCR", fake.calls == 1 and "满意度 92%" in slide_text, slide_text)
    check("组合内图片计数正确", parsed["slides"][0]["image_count"] == 1)


def main():
    test_parse_presentation_extracts_slides_tables_charts_and_ocr()
    test_presentation_candidates_avoid_third_question_on_same_focus()
    test_safe_question_uses_real_slide_quote()
    test_parse_script_txt_markdown_and_docx()
    test_grouped_picture_and_text_are_not_silently_skipped()
    print("\nPRESENTATION TESTS PASSED")


if __name__ == "__main__":
    main()
