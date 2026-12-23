"""答卷图像处理：PDF 渲染、图片压缩、题目区域裁剪。"""

import io
from pathlib import Path

import fitz
from PIL import Image, ImageOps

from ..core.config import AI_MAX_PAGES

MAX_IMAGE_EDGE = 2200
MAX_IMAGE_BYTES = 8 * 1024 * 1024
PDF_RENDER_SCALE = 1.8


def prepare_image(raw: bytes, *, max_edge: int = MAX_IMAGE_EDGE, quality: int = 88) -> tuple[bytes, str]:
    image = Image.open(io.BytesIO(raw))
    image = ImageOps.exif_transpose(image).convert("RGB")
    image.thumbnail((max_edge, max_edge))
    out = io.BytesIO()
    image.save(out, format="JPEG", quality=quality, optimize=True)
    data = out.getvalue()
    if len(data) > MAX_IMAGE_BYTES:
        out = io.BytesIO()
        image.save(out, format="JPEG", quality=72, optimize=True)
        data = out.getvalue()
    return data, "image/jpeg"


def load_pages(path: str | Path, max_pages: int | None = AI_MAX_PAGES, *,
               render_scale: float = PDF_RENDER_SCALE, max_edge: int = MAX_IMAGE_EDGE,
               quality: int = 88) -> list[tuple[bytes, str]]:
    """加载页面图；max_pages=None 时不限制页数（读取 PDF 全部页面）。"""
    path = Path(path)
    if path.suffix.lower() != ".pdf":
        return [prepare_image(path.read_bytes(), max_edge=max_edge, quality=quality)]
    pages: list[tuple[bytes, str]] = []
    with fitz.open(path) as doc:
        if doc.page_count == 0:
            raise ValueError("PDF 文件没有可读取页面")
        selected = doc if max_pages is None else doc[:max(0, int(max_pages))]
        for page in selected:
            pix = page.get_pixmap(matrix=fitz.Matrix(render_scale, render_scale), alpha=False)
            pages.append(prepare_image(pix.tobytes("png"), max_edge=max_edge, quality=quality))
    return pages


def pdf_text(path: str | Path) -> list[str]:
    """逐页提取 PDF 内嵌文本层（扫描件返回空字符串）。"""
    path = Path(path)
    if path.suffix.lower() != ".pdf":
        return []
    out: list[str] = []
    with fitz.open(path) as doc:
        for page in doc:
            try:
                out.append(page.get_text("text") or "")
            except Exception:  # noqa: BLE001 - 单页文本层损坏不影响其他页
                out.append("")
    return out


def page_count(path: str | Path) -> int:
    path = Path(path)
    if path.suffix.lower() != ".pdf":
        return 1
    with fitz.open(path) as doc:
        return doc.page_count


def to_png_bytes(image: Image.Image) -> bytes:
    out = io.BytesIO()
    image.save(out, format="PNG")
    return out.getvalue()


def crop_region(pages: list[tuple[bytes, str]], page_index: int, x: float, y: float, w: float, h: float) -> tuple[bytes, str]:
    """按归一化坐标从指定页裁剪区域，返回可送模型的图片字节。"""
    if page_index < 1 or page_index > len(pages):
        raise ValueError(f"裁剪页码超出范围：{page_index}/{len(pages)}")
    data, _ = pages[page_index - 1]
    image = Image.open(io.BytesIO(data))
    width, height = image.size
    left = max(0, min(width - 1, int(x * width)))
    top = max(0, min(height - 1, int(y * height)))
    right = max(left + 1, min(width, int((x + w) * width)))
    bottom = max(top + 1, min(height, int((y + h) * height)))
    return prepare_image(to_png_bytes(image.crop((left, top, right, bottom))))


def image_parts(pages: list[tuple[bytes, str]], label_pages: bool = True) -> list[dict]:
    """把页面字节转成 OpenAI 风格 content parts。"""
    import base64

    parts: list[dict] = []
    for idx, (data, mime) in enumerate(pages, 1):
        if label_pages:
            parts.append({"type": "text", "text": f"第 {idx} 页"})
        encoded = base64.b64encode(data).decode("ascii")
        parts.append({"type": "image_url", "image_url": {"url": f"data:{mime};base64,{encoded}"}})
    return parts