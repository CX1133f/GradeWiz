"""本地桩模型服务（OpenAI 兼容），用于零额度验证三模型共识链路。

按提示词类型返回确定性 JSON，并用模型名区分行为：
  stub-a 初评基准；stub-b 制造分歧；stub-c 仲裁（部分题与 a 一致、部分题三方不一致）。

用法：python scripts/stub_model_server.py  （默认端口 8899）
"""

import json
import re
import sys
import asyncio
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from fastapi import FastAPI, Request  # noqa: E402
from fastapi.responses import JSONResponse, StreamingResponse  # noqa: E402

app = FastAPI(title="stub-model")

QUESTIONS = [
    {"no": "1", "stem": "口算：24 × 3 =", "type": "objective", "max": 5, "kp": "两位数乘法", "right": "72", "answer": "72"},
    {"no": "2", "stem": "计算：3/4 + 1/4 =", "type": "objective", "max": 5, "kp": "同分母分数加法", "right": "1", "answer": "4/8"},
    {"no": "3", "stem": "选择：下列哪个数是质数？A. 4  B. 6  C. 7  D. 9", "type": "objective", "max": 5, "kp": "质数与合数", "right": "C", "answer": "C"},
    {"no": "4", "stem": "解方程：2x + 1 = 7", "type": "subjective", "max": 10, "kp": "一元一次方程", "right": "2x = 6，x = 3", "answer": "x=3"},
    {"no": "5", "stem": "应用题：小明有 24 元，买 3 本笔记本，每本 5 元，还剩多少元？", "type": "subjective", "max": 15, "kp": "两步应用题", "right": "24 - 3 × 5 = 9（元）", "answer": "24-3×5=9（元）"},
    {"no": "6", "stem": "简答：为什么 0 不能作除数？", "type": "subjective", "max": 10, "kp": "除法的意义", "right": "任何数乘 0 都得 0，商不存在。", "answer": "0 作除数没有意义"},
]

# 题目在样卷上的大致位置（与 demo_sheets 版式一致）
BOXES = {
    "1": [72, 125, 928, 175], "2": [72, 190, 928, 240], "3": [72, 255, 928, 320],
    "4": [72, 335, 928, 400], "5": [72, 415, 928, 500], "6": [72, 515, 928, 600],
}


def _reply(payload: dict) -> dict:
    return {"id": "stub", "object": "chat.completion", "model": payload.get("model", "stub"),
            "choices": [{"index": 0, "message": {"role": "assistant", "content": json.dumps(payload, ensure_ascii=False)},
                         "finish_reason": "stop"}],
            "usage": {"prompt_tokens": 1, "completion_tokens": 1, "total_tokens": 2}}


def _texts(body: dict) -> tuple[str, str]:
    system, user = "", ""
    for message in body.get("messages") or []:
        content = message.get("content")
        text = content if isinstance(content, str) else " ".join(
            p.get("text", "") for p in content or [] if isinstance(p, dict) and p.get("type") == "text")
        if message.get("role") == "system":
            system += text
        else:
            user += text
    return system, user


def _focus(user: str) -> list[str] | None:
    match = re.search(r"仅复核以下题号：([0-9、()（）.]+)", user)
    if not match:
        return None
    return [n for n in re.findall(r"\d+", match.group(1))]


def _scored(model: str, user: str) -> dict:
    focus = _focus(user)
    single = re.search(r"本题题号为 (\S+?)，满分", user)
    items = []
    for q in QUESTIONS:
        if single and q["no"] != single.group(1):
            continue
        if focus and q["no"] not in focus:
            continue
        score = float(q["max"])
        verdict, error = "正确", ""
        if q["no"] == "2":
            score, verdict, error = 0.0, "错误", "概念错误"
        elif q["no"] == "4":
            score, verdict, error = (6.0 if model.endswith("b") else 10.0), "部分正确" if model.endswith("b") else "正确", "表达不完整"
        elif q["no"] == "6":
            # a/b/c 三方互不一致 → 异常转人工
            score = {"a": 10.0, "b": 4.0, "c": 0.0}.get(model[-1], 10.0)
            verdict = "部分正确"
            error = "表达不完整"
        items.append({
            "question_no": q["no"], "question": q["stem"], "question_type": q["type"],
            "student_answer": q["answer"], "reference_answer": q["right"],
            "suggested_score": score, "max_score": q["max"], "correctness": verdict,
            "reason": f"桩模型 {model} 的评分依据", "error_type": error, "knowledge_point": q["kp"],
            "confidence": "high", "page": 1, "bbox": BOXES[q["no"]],
        })
    return {"student_name": "李小明", "student_no": "20250101", "recognized_text": "（桩模型识别文本）",
            "items": items, "suggested_total_score": sum(i["suggested_score"] for i in items),
            "summary": "桩模型批改摘要", "strengths": ["计算准确"], "improvements": ["分数加法需巩固"]}


def _smart(model: str, user: str) -> dict:
    focus = _focus(user)
    single = re.search(r"只批阅第 (\S+?) 题", user)
    items = []
    for q in QUESTIONS:
        if single and q["no"] != single.group(1):
            continue
        if focus and q["no"] not in focus:
            continue
        verdict = "correct"
        if q["no"] == "2":
            verdict = "correct" if model.endswith(("b", "c")) else "wrong"
        elif q["no"] == "4":
            verdict = "partial"
        elif q["no"] == "6":
            verdict = {"a": "correct", "b": "wrong", "c": "partial"}.get(model[-1], "correct")
        items.append({
            "question_no": q["no"], "question_type": q["type"], "ai_answer": q["right"],
            "student_answer": q["answer"], "verdict": verdict,
            "completeness": "complete" if verdict == "correct" else ("partial" if verdict == "partial" else "missing"),
            "reason": f"桩模型 {model} 先自行解题再比对", "error_type": "" if verdict == "correct" else "概念错误",
            "knowledge_point": q["kp"], "confidence": "high", "page": 1, "bbox": BOXES[q["no"]],
        })
    return {"student_name": "李小明", "student_no": "20250101", "items": items,
            "summary": "桩模型智能批阅摘要", "strengths": [], "improvements": []}


def _extract() -> dict:
    return {"questions": [{
        "question_no": q["no"], "stem": q["stem"], "question_type": q["type"],
        "max_score": q["max"], "knowledge_point": q["kp"], "bbox": BOXES[q["no"]],
    } for q in QUESTIONS]}


def _sse(content: str, model: str):
    """把一段助手文本按小块以 OpenAI SSE 形式吐出，模拟真实流式（含 items 逐块闭合）。"""
    step = 40
    for i in range(0, max(1, len(content)), step):
        chunk = content[i:i + step]
        yield "data: " + json.dumps({"id": "stub", "model": model,
                                     "choices": [{"index": 0, "delta": {"content": chunk}, "finish_reason": None}]},
                                    ensure_ascii=False) + "\n\n"
        yield ""
    yield "data: [DONE]\n\n"


def _dispatch(body: dict) -> str:
    """按提示词类型返回助手“内容字符串”（结构化返回 JSON 文本，OCR/建议返回纯文本）。"""
    model = body.get("model") or "stub-a"
    system, user = _texts(body)
    if "仅识别考生信息" in user:
        return json.dumps({"student_name": "李小明", "student_no": "20250101"}, ensure_ascii=False)
    if "提取页面上的" in user:
        return json.dumps(_extract(), ensure_ascii=False)
    if "识别图片中的全部文字" in user:
        return "（桩模型 OCR 文本）"
    if "没有教师提供的参考答案" in system or "智能批阅" in user:
        return json.dumps(_smart(model, user), ensure_ascii=False)
    if "整理成一份清晰的" in user or "教研员" in user:
        return "1. 先讲评第2题分数加法。\n2. 用错例集体纠错。\n3. 布置分层巩固题。\n4. 下节课前小测复查。"
    return json.dumps(_scored(model, user), ensure_ascii=False)


@app.post("/v1/chat/completions")
async def chat(request: Request):
    import os

    await asyncio.sleep(float(os.environ.get("STUB_DELAY", "0")))
    body = await request.json()
    model = body.get("model") or "stub-a"
    content = _dispatch(body)
    if body.get("stream"):
        return StreamingResponse(_sse(content, model), media_type="text/event-stream")
    return {"id": "stub", "object": "chat.completion", "model": model,
            "choices": [{"index": 0, "message": {"role": "assistant", "content": content}, "finish_reason": "stop"}],
            "usage": {"prompt_tokens": 1, "completion_tokens": 1, "total_tokens": 2}}


@app.get("/health")
def health():
    return {"ok": True}


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="127.0.0.1", port=8899, log_level="warning")