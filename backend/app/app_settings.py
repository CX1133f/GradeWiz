"""AI 评分与 OCR 的可配置设置：存 DB，env 作默认值，保存后立即生效。"""

import base64
import json
from datetime import datetime
from typing import Any

from sqlalchemy.orm import Session

from . import models
from .ai import clients
from .core.config import (
    AI_API_KEY, AI_BASE_URL, AI_PROVIDER, AI_MODEL_1, AI_MODEL_2, AI_MODEL_3,
    GRADING_DISPUTE_PERCENT, GRADING_DISPUTE_MAX_DIFF,
    AI_TIMEOUT_SECONDS, AI_MAX_PAGES, ENABLE_PADDLE_OCR,
)

SETTINGS_KEY = "ai"

TINY_PNG_BASE64 = (
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg=="
)

DEFAULTS: dict[str, Any] = {
    "ai_model_1": AI_MODEL_1,
    "ai_model_2": AI_MODEL_2,
    "ai_model_3": AI_MODEL_3,
    # 三个评分模型各自独立配置厂商 / Base URL / API Key；env 值仅作为初始默认
    "model1_provider": AI_PROVIDER,
    "model2_provider": AI_PROVIDER,
    "model3_provider": AI_PROVIDER,
    "model1_base_url": AI_BASE_URL,
    "model2_base_url": AI_BASE_URL,
    "model3_base_url": AI_BASE_URL,
    "model1_api_key": AI_API_KEY,
    "model2_api_key": AI_API_KEY,
    "model3_api_key": AI_API_KEY,
    # 是否支持图片输入由用户按实际模型自行指定；关闭后该模型只接收 OCR 文本
    "model1_vision": True,
    "model2_vision": True,
    "model3_vision": True,
    "dispute_percent": GRADING_DISPUTE_PERCENT,
    "max_diff": GRADING_DISPUTE_MAX_DIFF,
    "ai_timeout_seconds": AI_TIMEOUT_SECONDS,
    "ai_max_pages": AI_MAX_PAGES,
    "ocr_provider": "paddle" if ENABLE_PADDLE_OCR else "glm",
    "ocr_base_url": clients.LLM_PROVIDERS["glm"]["base_url"],
    "ocr_api_key": AI_API_KEY if not ENABLE_PADDLE_OCR else "",
    "ocr_model": "glm-ocr",
}

LLM_PROVIDER_KEYS = tuple(clients.LLM_PROVIDERS)
OCR_PROVIDERS = ("none", "paddle") + LLM_PROVIDER_KEYS
MODEL_PROVIDER_KEYS = tuple(f"model{n}_provider" for n in (1, 2, 3))
SECRET_KEYS = ("ocr_api_key", "model1_api_key", "model2_api_key", "model3_api_key")
LEGACY_SHARED_KEYS = ("ai_provider", "ai_base_url", "ai_api_key")


def _clean(value: Any) -> str:
    return str(value).strip() if value is not None else ""


_KNOWN_DEFAULT_BASES = {v["base_url"] for v in clients.LLM_PROVIDERS.values() if v["base_url"]}


def _resolve_base(base: str, provider: str) -> str:
    """Base URL 为空或仍是其他厂商官方默认地址时，跟随所选厂商；自定义代理地址保持不变。"""
    vendor_default = clients.LLM_PROVIDERS.get(provider, {}).get("base_url", "")
    if not base:
        return vendor_default
    if vendor_default and base != vendor_default and base in _KNOWN_DEFAULT_BASES:
        return vendor_default
    return base


def model_endpoint(settings: dict[str, Any], n: int) -> tuple[str, str, str, str]:
    """第 n 个评分模型实际使用的 (base_url, api_key, model_name, provider)；各模型独立配置。"""
    provider = _clean(settings.get(f"model{n}_provider")) or "openai"
    base = _resolve_base(_clean(settings.get(f"model{n}_base_url")), provider)
    key = _clean(settings.get(f"model{n}_api_key"))
    model = _clean(settings.get(f"ai_model_{n}"))
    return base, key, model, provider


def model_supports_vision(settings: dict[str, Any], n: int) -> bool:
    """用户手动配置第 n 个模型是否支持图片输入；未配置时默认支持。"""
    value = settings.get(f"model{n}_vision")
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return bool(value)
    if isinstance(value, str) and value.strip().lower() in ("false", "0", "no", "off", "否"):
        return False
    return True


def ocr_endpoint(settings: dict[str, Any]) -> tuple[str, str, str, str]:
    """OCR 实际使用的 (base_url, api_key, model_name, provider)；provider 为 none/paddle 时无意义。"""
    provider = _clean(settings.get("ocr_provider")) or "none"
    base = _resolve_base(_clean(settings.get("ocr_base_url")), provider)
    key = _clean(settings.get("ocr_api_key"))
    meta = clients.LLM_PROVIDERS.get(provider, {})
    model = _clean(settings.get("ocr_model")) or meta.get("ocr_hint") or meta.get("model_hint", "")
    return base, key, model, provider


def _load_stored(db: Session) -> dict[str, Any]:
    row = db.query(models.AppSetting).filter_by(key=SETTINGS_KEY).first()
    if not row:
        return {}
    try:
        stored = json.loads(row.value_json or "{}")
    except (TypeError, ValueError):
        stored = {}
    return stored if isinstance(stored, dict) else {}


def get_ai_settings(db: Session) -> dict[str, Any]:
    """合并 env 默认值与数据库覆盖项（空字符串视为未设置）；旧版共用配置自动迁移到各模型。"""
    stored = _load_stored(db)
    legacy_base = _clean(stored.get("ai_base_url"))
    legacy_key = _clean(stored.get("ai_api_key"))
    legacy_provider = _clean(stored.get("ai_provider"))
    if legacy_base or legacy_key or legacy_provider:
        for n in (1, 2, 3):
            if not _clean(stored.get(f"model{n}_base_url")) and legacy_base:
                stored[f"model{n}_base_url"] = legacy_base
            if not _clean(stored.get(f"model{n}_api_key")) and legacy_key:
                stored[f"model{n}_api_key"] = legacy_key
            if not _clean(stored.get(f"model{n}_provider")) and legacy_provider:
                stored[f"model{n}_provider"] = legacy_provider
        if not _clean(stored.get("ocr_api_key")) and legacy_key and stored.get("ocr_provider") in LLM_PROVIDER_KEYS:
            stored["ocr_api_key"] = legacy_key
    merged = dict(DEFAULTS)
    for key, value in stored.items():
        if key in LEGACY_SHARED_KEYS:
            continue
        if value is None or (isinstance(value, str) and value.strip() == "" and key not in ("ocr_api_key",)):
            continue
        merged[key] = value
    return merged


def mask_key(key: str | None) -> str:
    if not key:
        return ""
    if len(key) <= 10:
        return "****"
    return f"{key[:6]}****{key[-4:]}"


def public_settings(db: Session) -> dict[str, Any]:
    """返回设置快照，密钥只给脱敏形式，并给出每个模型的实际生效端点。"""
    merged = get_ai_settings(db)
    public = {k: v for k, v in merged.items() if k not in SECRET_KEYS}
    for key in SECRET_KEYS:
        public[f"{key}_set"] = bool(merged.get(key))
        public[f"{key}_masked"] = mask_key(merged.get(key))
    for n in (1, 2, 3):
        base, key, model, provider = model_endpoint(merged, n)
        public[f"model{n}_effective"] = {
            "base_url": base,
            "model": model,
            "provider": provider,
            "provider_label": clients.LLM_PROVIDERS.get(provider, {}).get("label", provider),
            "api_key_masked": mask_key(key),
            "vision": model_supports_vision(merged, n),
        }
        public[f"model{n}_vision"] = model_supports_vision(merged, n)
    ocr_base, ocr_key, ocr_model, ocr_provider = ocr_endpoint(merged)
    public["ocr_effective"] = {
        "base_url": ocr_base,
        "model": ocr_model,
        "provider": ocr_provider,
        "provider_label": clients.LLM_PROVIDERS.get(ocr_provider, {}).get("label", ocr_provider),
        "api_key_masked": mask_key(ocr_key),
    }
    public.update({
        "ocr_provider_options": [
            {"value": "none", "label": "不使用 OCR（直接视觉识别）"},
            {"value": "paddle", "label": "本地 PaddleOCR"},
            *[{"value": k, "label": f"{v['label']}（API）"} for k, v in clients.LLM_PROVIDERS.items() if v.get("ocr")],
        ],
        "llm_provider_options": clients.provider_options(),
    })
    return public


def save_ai_settings(db: Session, data: dict[str, Any]) -> dict[str, Any]:
    """保存设置；密钥传空字符串表示保持原值不变。"""
    if data.get("ocr_provider") is not None and data.get("ocr_provider") not in OCR_PROVIDERS:
        raise ValueError(f"不支持的 OCR 方案：{data.get('ocr_provider')}")
    for key in MODEL_PROVIDER_KEYS:
        value = data.get(key)
        if value is not None and _clean(value) and _clean(value) not in LLM_PROVIDER_KEYS:
            raise ValueError(f"不支持的模型厂商：{value}")
    stored = _load_stored(db)
    for key, value in data.items():
        if value is None:
            continue
        if key in LEGACY_SHARED_KEYS or key == "ai_max_pages":
            continue  # 共用配置与 PDF 页数上限已废弃，不再写入
        if key in SECRET_KEYS and str(value).strip() == "":
            continue  # 留空 = 不修改
        stored[key] = value
    for key in (*LEGACY_SHARED_KEYS, "ai_max_pages"):
        stored.pop(key, None)
    row = db.query(models.AppSetting).filter_by(key=SETTINGS_KEY).first()
    payload = json.dumps(stored, ensure_ascii=False)
    if row is None:
        row = models.AppSetting(key=SETTINGS_KEY, value_json=payload)
        db.add(row)
    else:
        row.value_json = payload
        row.updated_at = datetime.utcnow()
    db.commit()
    return get_ai_settings(db)


def _chat_text_probe(provider: str, base_url: str, api_key: str, model: str, prompt: str, timeout: int) -> str:
    messages = [{"role": "user", "content": prompt}]
    reply = clients.chat(
        provider=provider, base_url=base_url, api_key=api_key, model=model,
        messages=messages, timeout=timeout, max_tokens=16,
    )
    return str(reply).strip()[:200]


def _chat_image_probe(provider: str, base_url: str, api_key: str, model: str, prompt: str, timeout: int) -> str:
    data_uri = f"data:image/png;base64,{TINY_PNG_BASE64}"
    if clients.LLM_PROVIDERS.get(provider, {}).get("ocr_mode") == "tool":
        # DeepSeek OCR 走独立工具接口，直接用 1x1 图片试识别一页
        texts = clients.deepseek_ocr(base_url, api_key, [(base64.b64decode(TINY_PNG_BASE64), "image/png")], timeout)
        return (texts[0] if texts else "").strip()[:200] or "(空白页，接口正常)"
    messages = [{
        "role": "user",
        "content": [
            {"type": "image_url", "image_url": {"url": data_uri}},
            {"type": "text", "text": prompt},
        ],
    }]
    reply = clients.chat(
        provider=provider, base_url=base_url, api_key=api_key, model=model,
        messages=messages, timeout=timeout, max_tokens=16,
    )
    return str(reply).strip()[:200]


def probe_connection(settings: dict[str, Any], target: str = "grading") -> tuple[bool, str]:
    """用 1x1 图片做最小连通性测试；target 可为 grading / model1 / model2 / model3 / ocr。"""
    timeout = 30
    if target == "ocr":
        base, key, model, provider = ocr_endpoint(settings)
        name_part = "" if clients.LLM_PROVIDERS.get(provider, {}).get("ocr_mode") == "tool" else f" {model or '未命名'}"
        label = f"OCR（{clients.LLM_PROVIDERS.get(provider, {}).get('label', provider)}{name_part}）"
    else:
        n = "".join(ch for ch in target if ch.isdigit()) or "1"
        base, key, model, provider = model_endpoint(settings, int(n))
        role = {1: "初评", 2: "初评", 3: "仲裁"}.get(int(n), "")
        label = f"模型 {n}（{role} · {clients.LLM_PROVIDERS.get(provider, {}).get('label', provider)} {model or '未命名'}）"
    if provider not in LLM_PROVIDER_KEYS:
        return False, f"{label}所选厂商不支持 API 调用"
    if not key:
        return False, f"{label}未配置 API Key"
    if not base:
        return False, f"{label}未配置 Base URL"
    try:
        if target != "ocr":
            n = int("".join(ch for ch in target if ch.isdigit()) or "1")
            if not model_supports_vision(settings, n):
                reply = _chat_text_probe(provider, base, key, model, "请仅回复两个字母：OK", timeout)
                return True, f"{label}（仅文本 / OCR 模式）连接成功，响应：{reply or '(空)'}"
        reply = _chat_image_probe(provider, base, key, model, "请仅回复两个字母：OK", timeout)
        return True, f"{label} 连接成功，响应：{reply or '(空)'}"
    except Exception as exc:  # noqa: BLE001
        return False, f"{label} 连接失败：{type(exc).__name__}: {exc}"
