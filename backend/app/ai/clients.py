"""统一 LLM 客户端：优先使用各厂商官方 SDK，SDK 缺失时回退到厂商兼容 HTTP 接口。

支持厂商（provider）：
- qwen      阿里通义千问（百炼），官方 dashscope SDK，回退 OpenAI 兼容端点
- glm       智谱 GLM，官方 zhipuai SDK，回退 OpenAI 兼容端点
- deepseek  DeepSeek，官方推荐 openai SDK
- mimo      小米 MiMo，官方推荐 openai SDK（OpenAI 兼容协议）
- anthropic Anthropic Claude，官方 anthropic SDK，回退 Anthropic Messages HTTP
- openai    自定义 OpenAI 兼容端点（openai SDK，回退 httpx）

消息统一采用 OpenAI 风格 content parts（text / image_url data URI），
由本模块内部转换为各 SDK 所需格式；返回值一律为助手消息的纯文本。
"""

from typing import Any, Iterator
import json
import re

import httpx

ANTHROPIC_VERSION = "2023-06-01"

LLM_PROVIDERS: dict[str, dict[str, Any]] = {
    "qwen": {
        "label": "阿里通义千问（百炼）",
        "base_url": "https://dashscope.aliyuncs.com/compatible-mode/v1",
        "model_hint": "qwen-vl-max",
        "ocr_hint": "qwen-vl-ocr",
        "console_url": "https://bailian.console.aliyun.com/",
        "vision": True,
        "ocr": True,
        "sdk": "dashscope",
    },
    "glm": {
        "label": "智谱 GLM",
        "base_url": "https://open.bigmodel.cn/api/paas/v4",
        "model_hint": "glm-4.5v",
        "ocr_hint": "glm-ocr",
        "console_url": "https://open.bigmodel.cn/",
        "vision": True,
        "ocr": True,
        "sdk": "zhipuai",
    },
    "deepseek": {
        "label": "DeepSeek",
        "base_url": "https://api.deepseek.com",
        "model_hint": "deepseek-flash",
        "console_url": "https://platform.deepseek.com/",
        "vision": True,
        "ocr": True,
        "ocr_mode": "tool",
        "sdk": "openai",
    },
    "mimo": {
        "label": "小米 MiMo",
        "base_url": "https://api.xiaomimimo.com/v1",
        "model_hint": "mimo-v2.6-flash",
        "console_url": "https://mimo.mi.com/",
        "vision": True,
        "ocr": True,
        "sdk": "openai",
    },
    "anthropic": {
        "label": "Anthropic Claude",
        "base_url": "https://api.anthropic.com",
        "model_hint": "claude-sonnet-4-5",
        "console_url": "https://console.anthropic.com/",
        "vision": True,
        "ocr": True,
        "sdk": "anthropic",
    },
    "openai": {
        "label": "自定义 OpenAI 兼容",
        "base_url": "",
        "model_hint": "gpt-4o",
        "console_url": "",
        "vision": True,
        "ocr": True,
        "sdk": "openai",
    },
}


class LLMError(RuntimeError):
    """模型调用失败；message 中包含厂商返回的状态码与错误摘要。"""

    def __init__(self, message: str, status_code: int | None = None):
        super().__init__(message)
        self.status_code = status_code


def provider_options() -> list[dict[str, Any]]:
    return [{"value": k, **v} for k, v in LLM_PROVIDERS.items()]


def _iter_parts(content: Any) -> Iterator[dict[str, Any]]:
    if isinstance(content, str):
        yield {"type": "text", "text": content}
        return
    for part in content or []:
        if isinstance(part, dict):
            yield part


def _parts_text(parts: Iterator[dict[str, Any]] | list[dict[str, Any]]) -> str:
    return "".join(p.get("text", "") for p in parts if p.get("type") == "text")


def _has_images(messages: list[dict[str, Any]]) -> bool:
    return any(
        part.get("type") == "image_url"
        for m in messages
        for part in _iter_parts(m.get("content"))
    )


def _content_to_text(content: Any) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return "".join(
            str(p.get("text", "")) for p in content if isinstance(p, dict) and p.get("type") in (None, "text")
        )
    return str(content or "")


def _split_data_uri(url: str) -> tuple[str, str]:
    """data:image/png;base64,XXX -> (media_type, base64)"""
    if not url.startswith("data:"):
        return ("image/png", url)
    header, _, data = url.partition(",")
    media_type = header[5:].split(";", 1)[0] or "image/png"
    return (media_type, data)


def chat(
    *,
    provider: str,
    base_url: str,
    api_key: str,
    model: str,
    messages: list[dict[str, Any]],
    timeout: int,
    temperature: float | None = None,
    json_mode: bool = False,
    max_tokens: int | None = None,
) -> str:
    """调用一个对话模型，返回助手文本。provider 见 LLM_PROVIDERS。"""
    provider = (provider or "openai").strip().lower()
    if provider not in LLM_PROVIDERS:
        provider = "openai"
    base_url = (base_url or LLM_PROVIDERS[provider]["base_url"]).strip()
    if not api_key:
        raise LLMError("未配置 API Key")
    if not base_url and provider != "openai":
        raise LLMError("未配置 Base URL")
    if provider == "anthropic" or "/anthropic" in base_url:
        return _anthropic_chat(base_url, api_key, model, messages, timeout, temperature, max_tokens)
    if provider == "glm" and ("bigmodel.cn" in base_url or "zhipu" in base_url):
        return _zhipu_chat(base_url, api_key, model, messages, timeout, temperature, json_mode)
    if provider == "qwen" and ("dashscope" in base_url or "aliyuncs" in base_url):
        return _dashscope_chat(base_url, api_key, model, messages, timeout, temperature, json_mode, max_tokens)
    return _openai_chat(provider, base_url, api_key, model, messages, timeout, temperature, json_mode)


class StreamUnsupported(RuntimeError):
    """该端点/厂商暂不支持流式，调用方应回退到一次性 chat()。"""


def chat_stream(
    *,
    provider: str,
    base_url: str,
    api_key: str,
    model: str,
    messages: list[dict[str, Any]],
    timeout: int,
    temperature: float | None = None,
    json_mode: bool = False,
    max_tokens: int | None = None,
) -> Iterator[str]:
    """流式调用 OpenAI 兼容端点，逐段 yield 助手文本增量（delta.content）。

    覆盖 qwen / glm / deepseek / mimo / openai 等兼容-mode；anthropic 抛 StreamUnsupported 由调用方回退。
    在开始产出前若连接失败或端点不支持，同样抛异常，交由调用方安全回退。"""
    provider = (provider or "openai").strip().lower()
    if provider not in LLM_PROVIDERS:
        provider = "openai"
    base_url = (base_url or LLM_PROVIDERS[provider]["base_url"]).strip()
    if not api_key:
        raise LLMError("未配置 API Key")
    if provider == "anthropic" or "/anthropic" in base_url:
        raise StreamUnsupported("anthropic 端点不支持 OpenAI 兼容流式")
    if not base_url:
        raise LLMError("未配置 Base URL")
    url = base_url.rstrip("/") + "/chat/completions"
    kwargs: dict[str, Any] = {"model": model, "messages": messages, "stream": True}
    if temperature is not None:
        kwargs["temperature"] = temperature
    if json_mode:
        kwargs["response_format"] = {"type": "json_object"}
    if max_tokens:
        kwargs["max_tokens"] = max_tokens
    with httpx.Client(timeout=timeout) as client:
        with client.stream("POST", url,
                           headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
                           json=kwargs) as resp:
            if resp.status_code >= 400:
                detail = resp.read().decode("utf-8", "ignore")[:200]
                raise LLMError(f"HTTP {resp.status_code}：{detail}", resp.status_code)
            ctype = resp.headers.get("content-type", "")
            if "text/event-stream" not in ctype and "json" in ctype:
                # 端点忽略 stream=true，直接返回整体 JSON：视为不支持流式，回退
                raise StreamUnsupported("端点未返回 event-stream")
            for line in resp.iter_lines():
                if not line:
                    continue
                if isinstance(line, bytes):
                    line = line.decode("utf-8", "ignore")
                line = line.strip()
                if not line.startswith("data:"):
                    continue
                data = line[5:].strip()
                if data == "[DONE]":
                    return
                try:
                    obj = json.loads(data)
                except ValueError:
                    continue
                for choice in obj.get("choices") or []:
                    delta = (choice.get("delta") or {}).get("content")
                    if delta:
                        yield delta


# ---------- OpenAI 兼容（openai SDK，回退 httpx） ----------

def _openai_chat(provider, base_url, api_key, model, messages, timeout, temperature, json_mode) -> str:
    kwargs: dict[str, Any] = {"model": model, "messages": messages}
    if temperature is not None:
        kwargs["temperature"] = temperature
    if json_mode:
        kwargs["response_format"] = {"type": "json_object"}
    try:
        from openai import OpenAI
    except ImportError:
        return _openai_http_chat(base_url, api_key, kwargs, timeout)
    try:
        client = OpenAI(api_key=api_key, base_url=base_url or None, timeout=timeout)
        try:
            resp = client.chat.completions.create(**kwargs)
        except TypeError:  # 旧版 SDK 不认识 response_format 等参数时降级
            kwargs.pop("response_format", None)
            resp = client.chat.completions.create(**kwargs)
        return _content_to_text(resp.choices[0].message.content)
    except LLMError:
        raise
    except Exception as exc:  # openai.APIStatusError 等
        raise _sdk_error("openai", exc)


def _openai_http_chat(base_url, api_key, kwargs, timeout) -> str:
    url = base_url.rstrip("/") + "/chat/completions"
    with httpx.Client(timeout=timeout) as client:
        response = client.post(
            url,
            headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
            json=kwargs,
        )
        if response.status_code >= 400:
            raise LLMError(f"HTTP {response.status_code}：{response.text[:200]}", response.status_code)
    try:
        message = response.json()["choices"][0]["message"]["content"]
    except (KeyError, IndexError, TypeError, ValueError) as exc:
        raise LLMError(f"接口返回结构异常：{exc}")
    return _content_to_text(message)


# ---------- 智谱 GLM（zhipuai SDK，回退 OpenAI 兼容） ----------

def _zhipu_chat(base_url, api_key, model, messages, timeout, temperature, json_mode) -> str:
    try:
        from zhipuai import ZhipuAI
    except ImportError:
        return _openai_chat("glm", base_url, api_key, model, messages, timeout, temperature, json_mode)
    kwargs: dict[str, Any] = {"model": model, "messages": messages}
    if temperature is not None:
        kwargs["temperature"] = temperature
    if json_mode:
        kwargs["response_format"] = {"type": "json_object"}
    try:
        client = ZhipuAI(api_key=api_key, base_url=base_url or None, timeout=timeout)
        try:
            resp = client.chat.completions.create(**kwargs)
        except TypeError:
            kwargs.pop("response_format", None)
            resp = client.chat.completions.create(**kwargs)
        return _content_to_text(resp.choices[0].message.content)
    except LLMError:
        raise
    except Exception as exc:
        raise _sdk_error("zhipuai", exc)


# ---------- 通义千问（dashscope SDK，回退 OpenAI 兼容） ----------

def _dashscope_chat(base_url, api_key, model, messages, timeout, temperature, json_mode, max_tokens) -> str:
    try:
        from dashscope import Generation, MultiModalConversation
    except ImportError:
        compat = "https://dashscope.aliyuncs.com/compatible-mode/v1"
        return _openai_chat("qwen", compat, api_key, model, messages, timeout, temperature, json_mode)

    def convert(msg: dict[str, Any]) -> dict[str, Any]:
        role = msg.get("role", "user")
        if role == "system":
            return {"role": role, "content": _parts_text(_iter_parts(msg.get("content")))}
        parts = []
        for part in _iter_parts(msg.get("content")):
            if part.get("type") == "image_url":
                media_type, data = _split_data_uri((part.get("image_url") or {}).get("url", ""))
                parts.append({"image": f"data:{media_type};base64,{data}"})
            elif part.get("text"):
                parts.append({"text": part["text"]})
        return {"role": role, "content": parts}

    kwargs: dict[str, Any] = {"api_key": api_key, "model": model, "result_format": "message"}
    if temperature is not None:
        kwargs["temperature"] = temperature
    if max_tokens:
        kwargs["max_tokens"] = max_tokens
    if json_mode:
        kwargs["response_format"] = {"type": "json_object"}
    try:
        if _has_images(messages):
            resp = MultiModalConversation.call(messages=[convert(m) for m in messages], **kwargs)
        else:
            resp = Generation.call(
                messages=[{**m, "content": _content_to_text_compat(m.get("content"))} for m in messages], **kwargs
            )
    except LLMError:
        raise
    except Exception as exc:
        raise _sdk_error("dashscope", exc)
    status = getattr(resp, "status_code", 200)
    if status != 200 and json_mode:
        # 部分端点/模型不支持 response_format：去掉后重试一次
        kwargs.pop("response_format", None)
        try:
            if _has_images(messages):
                resp = MultiModalConversation.call(messages=[convert(m) for m in messages], **kwargs)
            else:
                resp = Generation.call(
                    messages=[{**m, "content": _content_to_text_compat(m.get("content"))} for m in messages], **kwargs
                )
            status = getattr(resp, "status_code", 200)
        except Exception as exc:  # noqa: BLE001
            raise _sdk_error("dashscope", exc)
    if status != 200:
        raise LLMError(f"HTTP {status}：{getattr(resp, 'code', '')} {getattr(resp, 'message', '')}"[:300], status)
    try:
        message = resp.output["choices"][0]["message"]["content"]
    except (KeyError, IndexError, TypeError) as exc:
        raise LLMError(f"dashscope 返回结构异常：{exc}")
    return _content_to_text(message)


def _content_to_text_compat(content: Any) -> str:
    return _parts_text(_iter_parts(content)) if not isinstance(content, str) else content


# ---------- Anthropic（anthropic SDK，回退 Messages HTTP） ----------

def _to_anthropic(messages: list[dict[str, Any]]) -> tuple[str, list[dict[str, Any]]]:
    system_texts: list[str] = []
    msgs: list[dict[str, Any]] = []
    for m in messages:
        role = m.get("role", "user")
        blocks: list[dict[str, Any]] = []
        for part in _iter_parts(m.get("content")):
            if part.get("type") == "image_url":
                media_type, data = _split_data_uri((part.get("image_url") or {}).get("url", ""))
                if data:
                    blocks.append({"type": "image", "source": {"type": "base64", "media_type": media_type, "data": data}})
            elif part.get("text"):
                blocks.append({"type": "text", "text": part["text"]})
        if role == "system":
            text = "".join(b.get("text", "") for b in blocks if b.get("type") == "text")
            if text:
                system_texts.append(text)
        elif blocks:
            msgs.append({"role": "assistant" if role == "assistant" else "user", "content": blocks})
    return "\n\n".join(system_texts), msgs


def _anthropic_chat(base_url, api_key, model, messages, timeout, temperature, max_tokens) -> str:
    system, msgs = _to_anthropic(messages)
    kwargs: dict[str, Any] = {
        "model": model,
        "messages": msgs or [{"role": "user", "content": [{"type": "text", "text": ""}]}],
        "max_tokens": max_tokens or 8192,
    }
    if system:
        kwargs["system"] = system
    if temperature is not None:
        kwargs["temperature"] = temperature
    try:
        from anthropic import Anthropic
    except ImportError:
        return _anthropic_http_chat(base_url, api_key, kwargs, timeout)
    try:
        client = Anthropic(api_key=api_key, base_url=base_url or None, timeout=timeout)
        resp = client.messages.create(**kwargs)
        return "".join(getattr(b, "text", "") for b in resp.content if getattr(b, "type", "") == "text")
    except LLMError:
        raise
    except Exception as exc:
        raise _sdk_error("anthropic", exc)


def _anthropic_http_chat(base_url, api_key, kwargs, timeout) -> str:
    url = base_url.rstrip("/") + "/v1/messages"
    with httpx.Client(timeout=timeout) as client:
        response = client.post(
            url,
            headers={"x-api-key": api_key, "anthropic-version": ANTHROPIC_VERSION, "Content-Type": "application/json"},
            json=kwargs,
        )
        if response.status_code >= 400:
            raise LLMError(f"HTTP {response.status_code}：{response.text[:200]}", response.status_code)
    blocks = response.json().get("content") or []
    return "".join(str(b.get("text", "")) for b in blocks if isinstance(b, dict) and b.get("type") == "text")


def _sdk_error(sdk: str, exc: Exception) -> LLMError:
    text = str(exc).strip()
    return LLMError(f"{sdk} SDK 调用失败：{type(exc).__name__}: {text[:200]}")


# ---------- DeepSeek 官方 OCR 工具接口（POST /v1/tools/ocr，multipart） ----------

_DS_OCR_BLOCK_RE = re.compile(r"<｜(?:box|ref)｜>.*?<｜/(?:box|ref)｜>", re.S)
_DS_OCR_TAG_RE = re.compile(r"<｜[^>]*｜>")


def deepseek_ocr(base_url: str, api_key: str, images: list[tuple[bytes, str]], timeout: int) -> list[str]:
    """逐页调用 DeepSeek OCR（purpose=text_recognition），返回去除坐标标记后的识别文本。"""
    root = (base_url or LLM_PROVIDERS["deepseek"]["base_url"]).rstrip("/")
    url = root + "/tools/ocr" if root.endswith("/v1") else root + "/v1/tools/ocr"
    texts: list[str] = []
    with httpx.Client(timeout=timeout) as client:
        for idx, (data, mime) in enumerate(images, 1):
            ext = "png" if "png" in mime else "jpg"
            try:
                resp = client.post(
                    url,
                    headers={"Authorization": f"Bearer {api_key}"},
                    data={"purpose": "text_recognition"},
                    files={"file": (f"page{idx}.{ext}", data, mime)},
                )
                if resp.status_code >= 400:
                    raise LLMError(f"HTTP {resp.status_code}：{resp.text[:200]}", resp.status_code)
                body = resp.json()
                if body.get("error"):
                    raise LLMError(f"OCR 失败：{body['error'].get('message', '')}"[:200])
                page_texts = "\n".join(str(p.get("text", "")) for p in body.get("pages") or [])
                texts.append(_DS_OCR_TAG_RE.sub("", _DS_OCR_BLOCK_RE.sub("", page_texts)).strip())
            except LLMError:
                raise
            except Exception as exc:  # noqa: BLE001
                raise _sdk_error("deepseek-ocr", exc)
    return texts
