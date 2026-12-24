"""PPT/答辩稿解析与项目答辩页码证据调度。

原始文件和图片只在解析期间使用，输出仅保留页码、文字、图表数值和 OCR
摘要，不返回文件或图片二进制内容。
"""

from __future__ import annotations

import hashlib
import io
import re
from collections import Counter
from pathlib import Path
from typing import Any


class PresentationParseError(ValueError):
    pass


_FOCUS_DIMENSIONS = (
    "核心主张",
    "方法依据",
    "结果证据",
    "数据可信度",
    "个人贡献",
    "局限与反思",
)

_METHOD_WORDS = (
    "方法", "方案", "算法", "架构", "模型", "实现", "技术", "流程", "设计",
)
_RESULT_WORDS = (
    "结果", "效果", "提升", "降低", "减少", "提高", "通过", "完成", "对比",
    "响应时间", "性能", "准确率", "满意度",
)
_PERSONAL_WORDS = (
    "我负责", "本人", "个人", "分工", "贡献", "承担", "主导", "参与",
)
_LIMIT_WORDS = (
    "局限", "不足", "反思", "改进", "下一步", "未来", "问题", "风险", "假设",
)
_COVER_WORDS = ("封面", "目录", "汇报人", "谢谢", "致谢", "项目名称")
_CORE_WORDS = (
    "背景", "目标", "问题", "方案", "方法", "结果", "结论", "创新",
    "贡献", "设计", "实现", "验证", "实验", "评价",
)


def _ocr_engine_default():
    from rapidocr import RapidOCR

    return RapidOCR()


def _normalize_ocr_result(raw: Any) -> list[str]:
    """兼容 RapidOCR 新旧版本、字典和用于测试的简单字符串列表。"""
    if raw is None:
        return []
    if isinstance(raw, str):
        return [raw.strip()] if raw.strip() else []
    if isinstance(raw, (list, tuple)):
        if len(raw) == 2 and isinstance(raw[0], (list, tuple)) and not isinstance(raw[1], str):
            raw = raw[0]
        texts: list[str] = []
        for item in raw:
            if isinstance(item, str):
                if item.strip():
                    texts.append(item.strip())
                continue
            if isinstance(item, dict):
                value = item.get("text") or item.get("txt")
                if value:
                    texts.append(str(value).strip())
                continue
            if isinstance(item, (list, tuple)) and len(item) >= 2:
                if isinstance(item[1], str) and item[1].strip():
                    texts.append(item[1].strip())
        return texts
    txts = getattr(raw, "txts", None)
    if txts is None and isinstance(raw, dict):
        txts = raw.get("txts") or raw.get("texts")
    if txts:
        return [str(text).strip() for text in txts if str(text).strip()]
    return []


def _run_ocr(engine, image_bytes: bytes) -> list[str]:
    if not image_bytes:
        return []
    try:
        raw = engine(image_bytes)
    except Exception:
        # RapidOCR 的某些版本接受 numpy/ndarray，而不是 bytes。
        import cv2
        import numpy as np

        arr = np.frombuffer(image_bytes, np.uint8)
        image = cv2.imdecode(arr, cv2.IMREAD_COLOR)
        if image is None:
            raise
        raw = engine(image)
    return _normalize_ocr_result(raw)


def _shape_texts(shape) -> list[str]:
    try:
        if hasattr(shape, "shapes"):
            nested: list[str] = []
            for child in shape.shapes:
                nested.extend(_shape_texts(child))
            return nested
    except Exception:
        pass
    texts: list[str] = []
    try:
        if getattr(shape, "has_text_frame", False):
            value = str(shape.text_frame.text or "").strip()
            if value:
                texts.append(value)
    except Exception:
        pass
    return texts


def _iter_shapes(shapes):
    """递归遍历组合形状，返回其中可实际读取文字/表格/图表/图片的叶子形状。"""
    for shape in shapes:
        try:
            children = shape.shapes
        except Exception:
            children = None
        if children is not None:
            yield from _iter_shapes(children)
        else:
            yield shape


def _extract_table(shape) -> list[list[str]]:
    try:
        if not getattr(shape, "has_table", False):
            return []
        rows: list[list[str]] = []
        for row in shape.table.rows:
            rows.append([str(cell.text or "").strip() for cell in row.cells])
        return rows
    except Exception:
        return []


def _extract_chart(shape) -> dict | None:
    try:
        if not getattr(shape, "has_chart", False):
            return None
        chart = shape.chart
        title = ""
        try:
            if chart.has_title and chart.chart_title.has_text_frame:
                title = str(chart.chart_title.text_frame.text or "").strip()
        except Exception:
            title = ""
        categories: list[str] = []
        series_data: list[dict] = []
        chart_type = str(getattr(chart, "chart_type", "") or "").split(".")[-1].split(" ")[0]
        for plot in chart.plots:
            try:
                categories = [str(category.label or "") for category in plot.categories]
            except Exception:
                categories = []
            for series in plot.series:
                try:
                    values = [
                        float(value) if value is not None else None
                        for value in series.values
                    ]
                except Exception:
                    values = []
                series_data.append(
                    {"name": str(getattr(series, "name", "") or ""), "values": values}
                )
        return {
            "title": title,
            "chart_type": chart_type,
            "categories": categories,
            "series": series_data,
        }
    except Exception:
        return None


def _extract_picture_bytes(shape) -> bytes:
    try:
        image = getattr(shape, "image", None)
        if image is not None:
            return bytes(image.blob)
    except Exception:
        return b""
    return b""


def _slide_title(slide, text_blocks: list[str], tables: list[list[list[str]]]) -> str:
    try:
        if slide.shapes.title is not None:
            value = str(slide.shapes.title.text or "").strip()
            if value:
                return value
    except Exception:
        pass
    for block in text_blocks:
        first_line = next((line.strip() for line in block.splitlines() if line.strip()), "")
        if first_line:
            return first_line[:120]
    for table in tables:
        for row in table:
            for cell in row:
                if cell.strip():
                    return cell.strip()[:120]
    return ""


def _notes_text(slide) -> str:
    try:
        if not slide.has_notes_slide:
            return ""
        notes_slide = slide.notes_slide
        frame = getattr(notes_slide, "notes_text_frame", None)
        return str(frame.text or "").strip() if frame is not None else ""
    except Exception:
        return ""


def _chart_searchable_text(chart: dict) -> str:
    pieces = [chart.get("title", ""), chart.get("chart_type", "")]
    pieces.extend(str(category) for category in chart.get("categories", []))
    for series in chart.get("series", []):
        pieces.append(str(series.get("name", "")))
        pieces.extend(str(value) for value in series.get("values", []) if value is not None)
    return " ".join(piece for piece in pieces if piece)


def focus_dimensions_for_slide(slide: dict, is_last: bool = False) -> list[str]:
    text = str(slide.get("searchable_text") or "")
    dimensions = ["核心主张"]
    if any(word in text for word in _METHOD_WORDS):
        dimensions.append("方法依据")
    if any(word in text for word in _RESULT_WORDS):
        dimensions.append("结果证据")
    if slide.get("charts") or slide.get("tables") or re.search(r"\d+(?:\.\d+)?\s*(?:%|％|倍|毫秒|秒|项|人)", text):
        dimensions.append("数据可信度")
    if any(word in text for word in _PERSONAL_WORDS):
        dimensions.append("个人贡献")
    if is_last or any(word in text for word in _LIMIT_WORDS):
        dimensions.append("局限与反思")
    return dimensions


def _slide_priority(slide: dict, is_first: bool, is_last: bool) -> int:
    title = str(slide.get("title") or "")
    text = str(slide.get("searchable_text") or "")
    combined = title + "\n" + text
    score = 1
    if is_first:
        score = 0
    if any(word in title for word in _COVER_WORDS):
        score -= 4
    if any(word in combined for word in _CORE_WORDS):
        score += 2
    if any(word in combined for word in _RESULT_WORDS):
        score += 2
    if slide.get("charts") or slide.get("tables"):
        score += 2
    if re.search(r"\d+(?:\.\d+)?\s*(?:%|％|倍|毫秒|秒|项|人)", combined):
        score += 1
    if any(word in combined for word in _METHOD_WORDS):
        score += 1
    if any(word in combined for word in _PERSONAL_WORDS):
        score += 1
    if slide.get("image_count") and slide.get("images"):
        score += 1
    if is_last:
        score += 1
    return score


def _compact_quote(text: str, limit: int = 110) -> str:
    clean = " ".join(part.strip() for part in text.splitlines() if part.strip())
    if len(clean) <= limit:
        return clean
    cut = clean[:limit]
    sentence_end = max(cut.rfind("。"), cut.rfind("；"), cut.rfind("！"), cut.rfind("？"))
    return cut[: sentence_end + 1] if sentence_end >= 28 else cut


def _best_slide_quote(slide: dict) -> str:
    title = str(slide.get("title") or "").strip()
    searchable = str(slide.get("searchable_text") or "")
    scored: list[tuple[int, int, str]] = []
    for line in searchable.splitlines():
        candidate = _compact_quote(line)
        if len(candidate) < 4 or candidate not in searchable or candidate == title:
            continue
        score = 0
        if any(word in candidate for word in _RESULT_WORDS):
            score += 4
        if re.search(r"\d+(?:\.\d+)?\s*(?:%|％|倍|毫秒|秒|项|人)", candidate):
            score += 3
        if any(word in candidate for word in _METHOD_WORDS):
            score += 2
        if any(word in candidate for word in _LIMIT_WORDS):
            score += 2
        if any(word in candidate for word in _PERSONAL_WORDS):
            score += 1
        scored.append((score, len(candidate), candidate))
    if scored:
        scored.sort(key=lambda item: (item[0], item[1]), reverse=True)
        if scored[0][0] > 0:
            return scored[0][2]
    if title and title in searchable and not any(word in title for word in _COVER_WORDS):
        return title
    for line in searchable.splitlines():
        candidate = _compact_quote(line)
        if len(candidate) >= 4 and candidate in searchable:
            return candidate
    return _compact_quote(searchable) or title


def parse_presentation(
    filename: str,
    data: bytes,
    enable_ocr: bool = True,
    ocr_engine=None,
) -> dict:
    """解析 `.pptx` 为逐页可检索证据；不返回原文件或图片字节。"""
    if not data:
        raise PresentationParseError("PPT 文件为空")
    try:
        from pptx import Presentation
    except ImportError as exc:
        raise PresentationParseError("未安装 python-pptx，无法读取 PPT") from exc
    try:
        prs = Presentation(io.BytesIO(data))
    except Exception as exc:
        raise PresentationParseError(f"PPT 无法解析：{exc}") from exc

    warnings: list[str] = []
    engine = ocr_engine
    ocr_available = engine is not None
    if enable_ocr and engine is None:
        try:
            engine = _ocr_engine_default()
            ocr_available = True
        except Exception as exc:
            warnings.append(f"图片 OCR 不可用，已只解析文字和原生图表：{exc}")
            engine = None
    elif not enable_ocr:
        warnings.append("本次未启用图片 OCR，截图中的文字没有读取")

    slides_out: list[dict] = []
    images_processed = 0
    max_images = 16
    for slide_index, slide in enumerate(prs.slides, 1):
        text_blocks: list[str] = []
        tables: list[list[list[str]]] = []
        charts: list[dict] = []
        images: list[dict] = []
        image_count = 0

        for shape in _iter_shapes(slide.shapes):
            text_blocks.extend(_shape_texts(shape))
            table = _extract_table(shape)
            if table:
                tables.append(table)
            chart = _extract_chart(shape)
            if chart:
                charts.append(chart)
            image_bytes = _extract_picture_bytes(shape)
            if image_bytes:
                image_count += 1
                if engine is not None and images_processed < max_images:
                    try:
                        ocr_lines = _run_ocr(engine, image_bytes)
                        ocr_text = "\n".join(ocr_lines)
                        images.append(
                            {
                                "index": image_count,
                                "ocr_text": ocr_text,
                                "ocr_engine": "injected" if ocr_engine is not None else "rapidocr",
                            }
                        )
                    except Exception as exc:
                        images.append(
                            {
                                "index": image_count,
                                "ocr_text": "",
                                "ocr_engine": "error",
                                "error": str(exc),
                            }
                        )
                    images_processed += 1
                elif engine is not None and images_processed >= max_images:
                    warnings.append(f"图片超过 {max_images} 张，后续图片未做 OCR")

        title = _slide_title(slide, text_blocks, tables)
        notes = _notes_text(slide)
        table_text = "\n".join(
            " | ".join(cell for cell in row)
            for table in tables
            for row in table
        )
        chart_text = "\n".join(_chart_searchable_text(chart) for chart in charts)
        ocr_text = "\n".join(image.get("ocr_text", "") for image in images)
        searchable_parts = [
            title,
            "\n".join(text_blocks),
            table_text,
            chart_text,
            ocr_text,
            notes,
        ]
        searchable_text = "\n".join(
            part.strip() for part in searchable_parts if part and part.strip()
        )
        slide_out = {
            "slide_number": slide_index,
            "title": title,
            "text": "\n".join(text_blocks),
            "tables": tables,
            "charts": charts,
            "images": images,
            "image_count": image_count,
            "notes": notes,
            "searchable_text": searchable_text,
        }
        slide_out["focus_dimensions"] = focus_dimensions_for_slide(
            slide_out, is_last=slide_index == len(prs.slides)
        )
        slide_out["priority"] = _slide_priority(
            slide_out, is_first=slide_index == 1, is_last=slide_index == len(prs.slides)
        )
        slides_out.append(slide_out)

    if not slides_out:
        raise PresentationParseError("PPT 中没有可读取的页面")
    if any(not slide["searchable_text"] for slide in slides_out):
        warnings.append("部分页面没有可检索文字，可能需要检查图片或 OCR")

    return {
        "filename": str(filename or "presentation.pptx"),
        "sha256": hashlib.sha256(data).hexdigest(),
        "slide_count": len(slides_out),
        "slides": slides_out,
        "warnings": list(dict.fromkeys(warnings)),
        "ocr_available": ocr_available,
        "image_count": sum(slide["image_count"] for slide in slides_out),
    }


def parse_script(filename: str, data: bytes) -> str:
    """解析可选的 TXT、Markdown 或 DOCX 答辩稿。"""
    suffix = Path(filename).suffix.lower()
    if suffix in (".txt", ".md", ".markdown"):
        for encoding in ("utf-8-sig", "utf-8", "gb18030"):
            try:
                return data.decode(encoding).strip()
            except UnicodeDecodeError:
                continue
        raise PresentationParseError("答辩稿编码无法识别，请保存为 UTF-8")
    if suffix == ".docx":
        try:
            from docx import Document

            doc = Document(io.BytesIO(data))
            paragraphs = [p.text.strip() for p in doc.paragraphs if p.text.strip()]
            for table in doc.tables:
                for row in table.rows:
                    paragraphs.append(" | ".join(cell.text.strip() for cell in row.cells))
            return "\n".join(paragraphs).strip()
        except Exception as exc:
            raise PresentationParseError(f"DOCX 答辩稿无法解析：{exc}") from exc
    raise PresentationParseError("答辩稿仅支持 TXT、Markdown 或 DOCX")


def _asked_focus_counts(record: dict) -> Counter:
    counts: Counter = Counter()
    for turn in record.get("rounds", []):
        if not isinstance(turn, dict):
            continue
        focus_id = str(turn.get("presentation_focus_id") or "").strip()
        if not focus_id and turn.get("slide_number") and turn.get("focus_dimension"):
            focus_id = f"slide-{int(turn['slide_number'])}:{turn['focus_dimension']}"
        if focus_id:
            counts[focus_id] += 1
    return counts


def presentation_candidates(record: dict, presentation: dict) -> list[dict]:
    """返回未问尽的 `(页码, 关注方向)` 候选，按核心度和痛点优先。"""
    slides = presentation.get("slides", []) if isinstance(presentation, dict) else []
    if not slides:
        return []
    counts = _asked_focus_counts(record or {})
    rounds = [
        turn for turn in (record or {}).get("rounds", [])
        if isinstance(turn, dict) and "answer" in turn
    ]
    last = rounds[-1] if rounds else {}
    last_focus = str(last.get("presentation_focus_id") or "").strip()
    last_sufficient = last.get("answer_sufficient")

    candidates: list[dict] = []
    for slide in slides:
        number = int(slide.get("slide_number") or 0)
        title = str(slide.get("title") or "")
        searchable = str(slide.get("searchable_text") or "")
        base = int(slide.get("priority") or 1)
        quote = _best_slide_quote(slide)
        for dimension in slide.get("focus_dimensions") or ["核心主张"]:
            focus_id = f"slide-{number}:{dimension}"
            count = int(counts.get(focus_id, 0))
            if count >= 2:
                continue
            followup = count == 1
            if followup:
                # 只有上一题正是这个关注点且回答证据不足，才允许一次追问。
                if last_focus != focus_id or last_sufficient is True:
                    continue
            weight = {
                "核心主张": 4,
                "方法依据": 4,
                "结果证据": 4,
                "数据可信度": 4,
                "个人贡献": 3,
                "局限与反思": 2,
            }.get(dimension, 1)
            priority = base + weight + (2 if followup else 0)
            candidates.append(
                {
                    "slide_number": number,
                    "slide_title": title,
                    "focus_dimension": dimension,
                    "focus_id": focus_id,
                    "priority": priority,
                    "claim_quote": quote,
                    "slide_excerpt": searchable[:800],
                    "asked_count": count,
                    "is_followup": followup,
                }
            )
    candidates.sort(
        key=lambda item: (
            -int(item["priority"]),
            int(item["slide_number"]),
            _FOCUS_DIMENSIONS.index(item["focus_dimension"])
            if item["focus_dimension"] in _FOCUS_DIMENSIONS
            else 99,
        )
    )
    return candidates


def safe_presentation_question(history: list[dict], target: dict) -> tuple[str, str]:
    """用真实页标题/原句构造不伪造依据的程序兜底题。"""
    slide_number = int(target.get("slide_number") or 0)
    dimension = str(target.get("focus_dimension") or "核心主张")
    quote = str(target.get("claim_quote") or "").strip()
    templates = {
        "核心主张": "请说明这一页要证明的核心结论，以及它和项目目标的关系。",
        "方法依据": "为什么采用这个方案？有没有考虑其他做法，选择依据是什么？",
        "结果证据": "这个结果是如何得到的？与什么基线对比，能否说明它确实由这项工作带来？",
        "数据可信度": "这个数字或图表是怎样统计的？测试条件、样本和可复核证据是什么？",
        "个人贡献": "这部分具体由你完成了什么？请区分团队工作和你的个人贡献。",
        "局限与反思": "这个方案还有哪些局限或尚未验证的假设？条件变化后结论还成立吗？",
    }
    prompt = templates.get(dimension, templates["核心主张"])
    anchor = f"你在第 {slide_number} 页提到“{quote}”。" if quote else f"关于第 {slide_number} 页，"
    if history and target.get("is_followup"):
        last_answer = str(history[-1].get("answer", "") or "").strip()
        answer_anchor = _compact_quote(last_answer, limit=36)
        if answer_anchor:
            anchor = f"你刚才补充了“{answer_anchor}”。"
    question = f"{anchor}围绕“{dimension}”，{prompt}"
    return question, quote
