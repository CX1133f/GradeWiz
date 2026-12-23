"""文字识别辅助：本地 PaddleOCR 或各厂商 OCR API。失败不阻断视觉评分。"""

import base64
import io
from typing import Any

from PIL import Image

from ..core.config import AI_TIMEOUT_SECONDS
from . import clients
from .prompts import OCR_PROMPT


def paddle_ocr(pages: list[tuple[bytes, str]]) -> list[str]:
    try:
        from paddleocr import PaddleOCR
        import numpy as np
        ocr = PaddleOCR(use_angle_cls=True, lang="ch", show_log=False)
        texts = []
        for data, _ in pages:
            arr = np.array(Image.open(io.BytesIO(data)).convert("RGB"))
            result = ocr.ocr(arr, cls=True)
            lines = [str(line[1][0]) for block in result or [] for line in block or [] if len(line) > 1 and line[1]]
            texts.append("\n".join(lines))
        return texts
    except Exception as exc:  # noqa: BLE001 - OCR 是可选辅助
        return [f"本页本地 OCR 未成功：{type(exc).__name__}" for _ in pages]


def api_ocr(pages: list[tuple[bytes, str]], settings: dict[str, Any], provider: str) -> list[str]:
    from ..app_settings import ocr_endpoint

    base_url, api_key, model, provider = ocr_endpoint({**settings, "ocr_provider": provider})
    timeout = int(settings.get("ai_timeout_seconds") or AI_TIMEOUT_SECONDS)
    label = clients.LLM_PROVIDERS.get(provider, {}).get("label", provider)
    if not api_key:
        return [f"未配置 OCR API Key，已跳过 {label} 文字识别" for _ in pages]
    if clients.LLM_PROVIDERS.get(provider, {}).get("ocr_mode") == "tool":
        try:
            return clients.deepseek_ocr(base_url, api_key, pages, timeout)
        except Exception as exc:  # noqa: BLE001
            return [f"本页 OCR 未成功：{type(exc).__name__}: {exc}" for _ in pages]
    texts: list[str] = []
    for data, mime in pages:
        encoded = base64.b64encode(data).decode("ascii")
        messages = [{
            "role": "user",
            "content": [
                {"type": "image_url", "image_url": {"url": f"data:{mime};base64,{encoded}"}},
                {"type": "text", "text": OCR_PROMPT},
            ],
        }]
        try:
            texts.append(clients.chat(provider=provider, base_url=base_url, api_key=api_key,
                                      model=model, messages=messages, timeout=timeout))
        except Exception as exc:  # noqa: BLE001
            texts.append(f"本页 OCR 未成功：{type(exc).__name__}: {exc}")
    return texts


def fallback_ocr_settings(settings: dict[str, Any], endpoints: list[tuple[str, str, str, str]]) -> dict[str, Any]:
    """OCR 未配置但有模型关闭图片输入时，自动选用一个已开启图片输入的模型端点承担文字识别。"""
    s = dict(settings)
    if (s.get("ocr_provider") or "none") not in ("", "none"):
        return s
    from ..app_settings import model_supports_vision

    ordered = sorted(enumerate(endpoints, 1), key=lambda pair: (not model_supports_vision(settings, pair[0]), pair[0]))
    for _, (model, base, key, provider) in ordered:
        if key and base and provider in clients.LLM_PROVIDERS and clients.LLM_PROVIDERS[provider].get("vision", True):
            s.update({
                "ocr_provider": provider,
                "ocr_base_url": base,
                "ocr_api_key": key,
                "ocr_model": model,
            })
            break
    return s


def run_ocr(pages: list[tuple[bytes, str]], settings: dict[str, Any]) -> list[str]:
    provider = settings.get("ocr_provider") or "none"
    if provider == "paddle":
        return paddle_ocr(pages)
    if provider in clients.LLM_PROVIDERS:
        return api_ocr(pages, settings, provider)
    return []


def ocr_failed(texts: list[str]) -> bool:
    return not texts or any(("未成功" in t or "已跳过" in t or "未配置" in t) for t in texts)