"""答卷文件存储与页图缓存。"""

import uuid
from pathlib import Path

from sqlalchemy.orm import Session

from .. import models
from ..core.config import UPLOAD_DIR, MAX_UPLOAD_MB, AI_MAX_PAGES
from ..ai.images import load_pages, page_count

ANSWER_SUFFIXES = {".png", ".jpg", ".jpeg", ".webp", ".pdf"}
ANSWER_FILE_SUFFIXES = ANSWER_SUFFIXES | {".txt", ".md", ".docx"}
PAGE_CACHE_DIR = UPLOAD_DIR.parent / "page_cache" if UPLOAD_DIR.name == "uploads" else UPLOAD_DIR / "page_cache"


def ensure_dirs() -> None:
    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    PAGE_CACHE_DIR.mkdir(parents=True, exist_ok=True)


def file_path(stored_name: str) -> Path:
    return UPLOAD_DIR / stored_name


def save_upload(teacher_id: int, assignment_id: int, filename: str, content: bytes, content_type: str = "") -> models.SubmissionFile:
    suffix = Path(filename or "").suffix.lower()
    stored = f"{uuid.uuid4().hex}{suffix}"
    file_path(stored).write_bytes(content)
    try:
        pages = page_count(UPLOAD_DIR / stored)
    except Exception:  # noqa: BLE001 - 页数只用于展示，读取失败按 1 页处理
        pages = 1
    return models.SubmissionFile(
        teacher_id=teacher_id, assignment_id=assignment_id,
        original_name=filename or stored, stored_name=stored,
        content_type=content_type, size=len(content), page_count=max(1, pages),
    )


def too_large(content: bytes) -> bool:
    return len(content) > MAX_UPLOAD_MB * 1024 * 1024


def delete_from_disk(files) -> int:
    removed = 0
    for f in files:
        try:
            file_path(f.stored_name).unlink(missing_ok=True)
            removed += 1
        except OSError:
            pass
        cache = PAGE_CACHE_DIR / str(f.id)
        if cache.is_dir():
            for page in cache.glob("*.png"):
                page.unlink(missing_ok=True)
            try:
                cache.rmdir()
            except OSError:
                pass
    return removed


def max_pages(db: Session) -> int:
    from .. import app_settings

    return int(app_settings.get_ai_settings(db).get("ai_max_pages") or AI_MAX_PAGES)


def render_page_list(db: Session, submission: models.SubmissionFile, assignment_id: int) -> list[dict]:
    """渲染并缓存页图，返回页码与取图地址。"""
    path = file_path(submission.stored_name)
    if not path.is_file():
        raise FileNotFoundError("服务器上找不到该文件")
    cache = PAGE_CACHE_DIR / str(submission.id)
    cache.mkdir(parents=True, exist_ok=True)
    pages = load_pages(path, None)
    out = []
    for i, (data, _) in enumerate(pages, 1):
        page_file = cache / f"{i}.png"
        if not page_file.is_file():
            page_file.write_bytes(data)
        out.append({"page": i, "url": f"/api/v1/assignments/{assignment_id}/files/{submission.id}/pages/{i}"})
    return out


def read_page(db: Session, submission: models.SubmissionFile, page: int) -> bytes:
    page_file = PAGE_CACHE_DIR / str(submission.id) / f"{page}.png"
    if page_file.is_file():
        return page_file.read_bytes()
    path = file_path(submission.stored_name)
    if not path.is_file():
        raise FileNotFoundError("服务器上找不到该文件")
    pages = load_pages(path, None)
    if page < 1 or page > len(pages):
        raise IndexError("页码超出范围")
    page_file.parent.mkdir(parents=True, exist_ok=True)
    page_file.write_bytes(pages[page - 1][0])
    return pages[page - 1][0]