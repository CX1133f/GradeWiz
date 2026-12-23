"""参考答案文件解析：图片 / PDF / DOCX / TXT → 结构化评分细则。

识别优先级：
1. PDF 含可提取文本层时直接读取（零误差）；
2. 扫描件 / 图片用已配置的视觉模型逐页高分辨率转录（并行、不限页数）；
3. 视觉模型不可用或失败时回退到 OCR 配置。
最后把识别原文分块交给 AI 整理为「按题参考答案 / 评分细则」。
"""

import base64
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from sqlalchemy.orm import Session

from .. import app_settings
from ..ai import clients, ocr, prompts, processor
from ..ai.images import load_pages, pdf_text
from ..db import get_db
from ..services import files
from .deps import current_user

router = APIRouter(prefix="/api/v1/parse", tags=["素材解析"])

ANSWER_FILE_MAX_MB = 100
_OCR_ERROR_HINTS = ("未成功", "已跳过", "未配置")


def _docx_text(path: Path) -> str:
    """按文档实际顺序提取段落与表格（保留题干 / 答案的先后关系）。"""
    import docx
    from docx.table import Table
    from docx.text.paragraph import Paragraph

    document = docx.Document(str(path))
    lines: list[str] = []
    for child in document.element.body.iterchildren():
        tag = str(child.tag)
        if tag.endswith("}p"):
            text = Paragraph(child, document).text.strip()
            if text:
                lines.append(text)
        elif tag.endswith("}tbl"):
            for row in Table(child, document).rows:
                cells: list[str] = []
                for cell in row.cells:
                    text = cell.text.strip()
                    if text and (not cells or cells[-1] != text):
                        cells.append(text)
                if cells:
                    lines.append("\t".join(cells))
    return "\n".join(lines)


def _meaningful_pdf_text(pages_text: list[str]) -> str:
    """判断 PDF 是否带有可用的文本层；仅有个别页码等噪音时按扫描件处理。"""
    non_empty = [t for t in pages_text if len(t.strip()) >= 10]
    total = sum(len(t.strip()) for t in pages_text)
    if pages_text and len(non_empty) >= max(1, int(len(pages_text) * 0.6)) and total >= 50:
        return "\n\n".join(t.strip() for t in pages_text if t.strip())
    return ""


def _vision_endpoints(settings: dict) -> list[tuple[str, str, str, str]]:
    endpoints: list[tuple[str, str, str, str]] = []
    for n in (1, 2, 3):
        if not app_settings.model_supports_vision(settings, n):
            continue
        base, key, model, provider = app_settings.model_endpoint(settings, n)
        if key and base:
            endpoints.append((model, base, key, provider))
    return endpoints


def _ocr_settings(settings: dict) -> dict:
    try:
        endpoints = processor.resolve_endpoints(settings)
    except Exception:  # noqa: BLE001 - 仅用于自动回退 OCR
        endpoints = []
    return ocr.fallback_ocr_settings(settings, endpoints) if endpoints else settings


def _valid_ocr_texts(texts: list[str]) -> list[str]:
    return [t.strip() for t in texts if t.strip() and not any(hint in t for hint in _OCR_ERROR_HINTS)]


def _transcribe_page(page: tuple[bytes, str], vision: list[tuple[str, str, str, str]],
                     ocr_settings: dict, timeout: int) -> str:
    """单页识别：优先视觉模型逐字转录，失败再回退 OCR。"""
    data, mime = page
    if vision:
        encoded = base64.b64encode(data).decode("ascii")
        messages = [{
            "role": "user",
            "content": [
                {"type": "image_url", "image_url": {"url": f"data:{mime};base64,{encoded}"}},
                {"type": "text", "text": prompts.ANSWER_OCR_PROMPT},
            ],
        }]
        for model, base, key, provider in vision:
            try:
                out = clients.chat(provider=provider, base_url=base, api_key=key, model=model,
                                   messages=messages, timeout=timeout, temperature=0.0)
                out = str(out or "").strip()
                if out:
                    return out
            except Exception:  # noqa: BLE001 - 换下一个视觉模型 / OCR
                continue
    valid = _valid_ocr_texts(ocr.run_ocr([page], ocr_settings))
    return valid[0] if valid else ""


def _extract_pages_text(tmp_path: Path, settings: dict) -> tuple[str, list[str]]:
    """图片 / PDF → 识别原文；返回 (文本, 提醒列表)。"""
    if tmp_path.suffix.lower() == ".pdf":
        digital = _meaningful_pdf_text(pdf_text(tmp_path))
        if digital:
            return digital, []
    # 高分辨率渲染（不限页数），提升小字号 / 公式识别率
    pages = load_pages(tmp_path, None, render_scale=2.4, max_edge=2600, quality=92)
    if not pages:
        raise HTTPException(400, "文件中没有可读取的页面")
    vision = _vision_endpoints(settings)
    ocr_settings = _ocr_settings(settings)
    timeout = min(300, max(60, int(settings.get("ai_timeout_seconds") or 120)))
    workers = min(3, len(pages))
    with ThreadPoolExecutor(max_workers=workers) as pool:
        texts = list(pool.map(lambda p: _transcribe_page(p, vision, ocr_settings, timeout), pages))
    valid = [t.strip() for t in texts if t.strip()]
    warnings: list[str] = []
    if not valid:
        raise HTTPException(400, "文字识别未成功：请在「API 设置」配置 OCR 或开启图片输入的评分模型后重试，或改传 TXT / DOCX。")
    missed = len(pages) - len(valid)
    if missed > 0:
        warnings.append(f"共 {len(pages)} 页，其中 {missed} 页未能识别，可核对后补充")
    return "\n\n".join(valid), warnings


@router.post("/answer-file")
async def parse_answer_file(file: UploadFile = File(...), db: Session = Depends(get_db), user=Depends(current_user)):
    suffix = Path(file.filename or "").suffix.lower()
    if suffix not in files.ANSWER_FILE_SUFFIXES:
        raise HTTPException(400, f"不支持的文件格式：{suffix or '未知'}（支持 JPG / PNG / WEBP / PDF / DOCX / TXT）")
    content = await file.read()
    if not content:
        raise HTTPException(400, "文件为空")
    if len(content) > ANSWER_FILE_MAX_MB * 1024 * 1024:
        raise HTTPException(413, f"文件超过大小限制（{ANSWER_FILE_MAX_MB} MB）")

    settings = app_settings.get_ai_settings(db)
    warnings: list[str] = []
    with tempfile.TemporaryDirectory() as tmp:
        tmp_path = Path(tmp) / f"answer{suffix}"
        tmp_path.write_bytes(content)
        try:
            if suffix in files.ANSWER_SUFFIXES:
                raw_text, warnings = _extract_pages_text(tmp_path, settings)
            elif suffix == ".docx":
                raw_text = _docx_text(tmp_path)
            else:
                try:
                    raw_text = content.decode("utf-8-sig")
                except UnicodeDecodeError:
                    raw_text = content.decode("gbk", errors="replace")
        except HTTPException:
            raise
        except Exception as exc:  # noqa: BLE001
            raise HTTPException(400, f"文件解析失败：{type(exc).__name__}: {str(exc)[:120]}")

    raw_text = raw_text.strip()
    if not raw_text:
        raise HTTPException(400, "未能从文件中识别出文字内容")
    text, structured, notice = processor.organize_answer_text(raw_text, settings)
    notices = [*warnings, *([notice] if notice else [])]
    return {"text": text, "ai_structured": structured, "notice": "；".join(notices) or None, "chars": len(text)}
