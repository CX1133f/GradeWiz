"""三模型共识：评分模式合并分数，智能批阅模式合并对错判定。

三个模型并行发出以缩短耗时，但职责分明：模型 1/2 是初评，一致即采纳；
模型 3 是仲裁者，其分数/判定只在模型 1/2 分歧的题上被咨询——即使整卷结果
已同时返回，一致题也不采纳模型 3 的意见。作答区域 bbox 取各模型坐标的
中位数融合，仅用于定位画框，不属于评分职责。

评分模式（whole / region）：
1. 模型 1、2 分差 <= min(max_diff, 该题满分 * dispute_percent / 100) 取平均。
2. 超阈值由模型 3 仲裁；仲裁与其中之一在阈值内取该对平均，否则标记异常转人工。

智能批阅模式（smart）：模型 1、2 各自先解题再判对错（含知识点），判定一致即采纳；
不一致时模型 3 同样独立解题后比对仲裁，与其一一致才采纳；三模型互不一致
（或仲裁失败）标记异常，交教师人工判定。不产生分数。
"""

import json
import re
from typing import Any, Callable

from ..core.config import (
    AI_MODEL_1, AI_MODEL_2, AI_MODEL_3,
    GRADING_DISPUTE_PERCENT, GRADING_DISPUTE_MAX_DIFF,
)

VERDICTS = ("correct", "partial", "wrong", "unclear")
VERDICT_LABELS = {"correct": "正确", "partial": "部分正确", "wrong": "错误", "unclear": "无法判定"}
VERDICT_CREDIT = {"correct": 1.0, "partial": 0.5, "wrong": 0.0, "unclear": None}

_VERDICT_ALIASES = {
    "correct": "correct", "right": "correct", "true": "correct", "对": "correct", "正确": "correct",
    "完全正确": "correct", "√": "correct", "✓": "correct", "ok": "correct",
    "partial": "partial", "partially_correct": "partial", "partly": "partial", "部分正确": "partial",
    "不完整": "partial", "部分": "partial", "半对": "partial", "基本正确": "partial",
    "wrong": "wrong", "incorrect": "wrong", "false": "wrong", "错": "wrong", "错误": "wrong",
    "×": "wrong", "✗": "wrong", "不正确": "wrong",
    "unclear": "unclear", "unknown": "unclear", "uncertain": "unclear", "无法辨认": "unclear",
    "无法判定": "unclear", "待判断": "unclear", "待判定": "unclear", "未作答": "unclear",
}

EMPTY_ERROR_TYPES = {"", "其他", "其他/", "/", "无", "none", "null"}


def to_float(value: Any) -> float | None:
    try:
        if value is None or str(value).strip() == "":
            return None
        return float(value)
    except (TypeError, ValueError):
        return None


def extract_json(text: str) -> dict[str, Any]:
    text = str(text).strip()
    text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text, flags=re.I)
    try:
        value = json.loads(text)
    except json.JSONDecodeError:
        match = re.search(r"\{.*\}", text, flags=re.S)
        if not match:
            raise ValueError("视觉模型未返回有效 JSON，请重试或检查图片清晰度")
        value = json.loads(match.group(0))
    if not isinstance(value, dict):
        raise ValueError("模型结果格式不正确")
    return value


def normalize_verdict(value: Any) -> str | None:
    text = str(value or "").strip().lower()
    if not text:
        return None
    if text in _VERDICT_ALIASES:
        return _VERDICT_ALIASES[text]
    for alias, verdict in _VERDICT_ALIASES.items():
        if alias in text:
            return verdict
    return None


def parse_bbox(raw: Any, page: Any = None) -> dict | None:
    """模型给出的作答区域 → 归一化 {page,x,y,w,h}；兼容 0-1000 与 0-1、x1y1x2y2 与 xywh。"""
    if not isinstance(raw, (list, tuple)) or len(raw) != 4:
        return None
    try:
        vals = [float(v) for v in raw]
    except (TypeError, ValueError):
        return None
    if any(v != v for v in vals):  # NaN
        return None
    if max(vals) > 1.5:
        vals = [v / 1000.0 for v in vals]
    a, b, c, d = vals
    if c > a and d > b:
        x, y, w, h = a, b, c - a, d - b
    else:
        x, y, w, h = a, b, c, d
    if w <= 0.005 or h <= 0.005:
        return None
    x, y = max(0.0, min(1.0, x)), max(0.0, min(1.0, y))
    w, h = min(w, 1.0 - x), min(h, 1.0 - y)
    if w <= 0 or h <= 0:
        return None
    try:
        page_no = int(page or 1)
    except (TypeError, ValueError):
        page_no = 1
    return {"page": max(1, page_no), "x": round(x, 4), "y": round(y, 4), "w": round(w, 4), "h": round(h, 4)}


def _qdef_located(qdef: dict) -> bool:
    """题块是否已定位：兼容不带 located 键的题块字典（如 extract_questions 的即时结果）。"""
    if qdef.get("located"):
        return True
    try:
        return int(qdef.get("page_index") or 0) >= 1 and float(qdef.get("w") or 0) > 0 and float(qdef.get("h") or 0) > 0
    except (TypeError, ValueError):
        return False


def merge_marks(marks: list[Any]) -> dict | None:
    """多模型对同一题给出的作答区域融合：页码取多数，坐标取该页各框角点的中位数。

    中位数可抵消单模型的系统性偏移；仅用于定位画框，不参与评分职责。"""
    valid = [m for m in marks if isinstance(m, dict) and float(m.get("w") or 0) > 0 and float(m.get("h") or 0) > 0]
    if not valid:
        return None
    if len(valid) == 1:
        return valid[0]
    pages: dict[int, list[dict]] = {}
    for m in valid:
        try:
            p = int(m.get("page") or 1)
        except (TypeError, ValueError):
            p = 1
        pages.setdefault(max(1, p), []).append(m)
    page_no = max(pages, key=lambda p: (len(pages[p]), -p))
    group = pages[page_no]
    if len(group) == 1:
        return group[0]

    def median(vals: list[float]) -> float:
        vals = sorted(vals)
        n = len(vals)
        return vals[n // 2] if n % 2 else (vals[n // 2 - 1] + vals[n // 2]) / 2

    x = median([float(m["x"]) for m in group])
    y = median([float(m["y"]) for m in group])
    x2 = median([float(m["x"]) + float(m["w"]) for m in group])
    y2 = median([float(m["y"]) + float(m["h"]) for m in group])
    x, y = min(max(x, 0.0), 1.0), min(max(y, 0.0), 1.0)
    x2, y2 = min(max(x2, x), 1.0), min(max(y2, y), 1.0)
    if x2 - x <= 0.005 or y2 - y <= 0.005:
        return group[0]
    return {"page": page_no, "x": round(x, 4), "y": round(y, 4), "w": round(x2 - x, 4), "h": round(y2 - y, 4)}


def item_key(raw: dict[str, Any] | None, index: int) -> str:
    """题号归一化：保留小问层级（12(1) → 12.1），避免同大题的小问互相覆盖。"""
    text = str((raw or {}).get("question_no") or "").strip()
    nums = re.findall(r"\d+", text)
    return ".".join(nums) if nums else str(index)


def sort_key(key: str) -> tuple[int, Any]:
    nums = re.findall(r"\d+", str(key))
    if nums:
        return (0, tuple(int(n) for n in nums))
    return (1, str(key))


def items_by_key(result: dict[str, Any] | None) -> dict[str, dict[str, Any]]:
    if not result:
        return {}
    return {
        item_key(raw, index): raw
        for index, raw in enumerate(result.get("items") or [], 1)
        if isinstance(raw, dict)
    }


def question_sort_key(no: str) -> tuple[int, Any]:
    return sort_key(no)


def clamp(value: float | None, full: float) -> float | None:
    if value is None:
        return None
    return round(max(0.0, min(full, value)), 2)


def disagreement_threshold(full_score: float, percent: float, cap: float) -> float:
    """分差阈值：min(max_diff 分, 该题满分 * percent%)。"""
    return round(min(cap, max(0.0, full_score) * max(0.0, percent) / 100.0), 4)


def verdict_from_score(score: float | None, full: float, correctness: str = "") -> str:
    """评分模式的对错由共识得分率推导；无分数时才回退模型给出的正确性标签。"""
    if score is not None and full:
        ratio = score / full
        if ratio >= 0.999:
            return "correct"
        return "partial" if ratio > 0 else "wrong"
    return normalize_verdict(correctness) or "unclear"


def _normalize_items(data: dict[str, Any], mode: str, max_score: float) -> list[dict[str, Any]]:
    raw_items = data.get("items") if isinstance(data.get("items"), list) else []
    items: list[dict[str, Any]] = []
    for index, raw in enumerate(raw_items, 1):
        if not isinstance(raw, dict):
            continue
        full = max(0.0, to_float(raw.get("max_score")) or 0.0)
        item = {
            "question_no": str(raw.get("question_no") or index),
            "question": str(raw.get("question") or raw.get("stem") or ""),
            "question_type": "subjective" if str(raw.get("question_type") or "").strip() == "subjective" else "objective",
            "student_answer": str(raw.get("student_answer") or ""),
            "reference_answer": str(raw.get("reference_answer") or ""),
            "ai_answer": str(raw.get("ai_answer") or ""),
            "reason": str(raw.get("reason") or ""),
            "error_type": str(raw.get("error_type") or ""),
            "knowledge_point": str(raw.get("knowledge_point") or "").strip(),
            "confidence": str(raw.get("confidence") or "medium").lower(),
            "completeness": str(raw.get("completeness") or "").lower(),
            "mark": parse_bbox(raw.get("bbox"), raw.get("page")),
        }
        if mode == "smart":
            item["verdict"] = normalize_verdict(raw.get("verdict") or raw.get("correctness")) or "unclear"
            item["max_score"] = round(full, 2)
            item["suggested_score"] = None
        else:
            raw_score = raw.get("suggested_score") if "suggested_score" in raw else raw.get("score")
            value = to_float(raw_score)
            score = clamp(value, full) if full > 0 else (None if value is None else 0.0)
            item["max_score"] = round(full, 2)
            item["suggested_score"] = round(score, 2) if score is not None else None
            item["correctness"] = str(raw.get("correctness") or "")
            item["verdict"] = (verdict_from_score(item["suggested_score"], full, item["correctness"])
                               if item["suggested_score"] is not None else
                               (normalize_verdict(item["correctness"]) or "unclear"))
        items.append(item)
    return items


def normalize_model_output(data: dict[str, Any], *, mode: str, max_score: float, subject: str, model_name: str) -> dict[str, Any]:
    """把一个模型的原始 JSON 输出规范化为统一结构。"""
    items = _normalize_items(data, mode, max_score)
    total = None
    if mode != "smart":
        scored = [i["suggested_score"] for i in items if i["max_score"] > 0]
        summed = sum(scored) if scored and all(s is not None for s in scored) else None
        reported = to_float(data.get("suggested_total_score"))
        total = reported if reported is not None and reported >= 0 else summed
        if total is not None:
            total = round(min(float(max_score), max(0.0, total)), 2)
    return {
        "model": model_name,
        "mode": mode,
        "subject": subject,
        "score": total,
        "max_score": float(max_score),
        "student_name": str(data.get("student_name") or "").strip(),
        "student_no": str(data.get("student_no") or "").strip(),
        "recognized_text": str(data.get("recognized_text") or ""),
        "items": items,
        "summary": str(data.get("summary") or ""),
        "strengths": data.get("strengths") if isinstance(data.get("strengths"), list) else [],
        "improvements": data.get("improvements") if isinstance(data.get("improvements"), list) else [],
    }


def normalize_single_item(raw_obj: dict[str, Any], *, mode: str, max_score: float) -> dict[str, Any] | None:
    """把流式解析出的单个题目对象规范化成与整卷一致的结构（供实时预览复用）。"""
    items = _normalize_items({"items": [raw_obj]}, mode, max_score)
    return items[0] if items else None


_ITEMS_ARRAY_RE = re.compile(r'"items"\s*:\s*\[')


def iter_stream_items(text: str, state: dict[str, Any]) -> list[dict[str, Any]]:
    """从流式累积文本中增量提取 items 数组里已完整闭合的对象。

    state 需在多次调用间复用（记录数组起始位置与已消费游标）；返回本次新增的完整对象。
    仅按大括号配平切分，字符串内的括号与数组方括号不影响边界。"""
    out: list[dict[str, Any]] = []
    if not state.get("started"):
        m = _ITEMS_ARRAY_RE.search(text)
        if not m:
            return out
        state["started"] = True
        state["pos"] = m.end()
    i = int(state.get("pos", 0))
    n = len(text)
    depth = 0
    start = -1
    in_str = False
    esc = False
    while i < n:
        ch = text[i]
        if in_str:
            if esc:
                esc = False
            elif ch == "\\":
                esc = True
            elif ch == '"':
                in_str = False
        else:
            if ch == '"':
                in_str = True
            elif ch == "{":
                if depth == 0:
                    start = i
                depth += 1
            elif ch == "}":
                if depth > 0:
                    depth -= 1
                    if depth == 0 and start >= 0:
                        try:
                            obj = json.loads(text[start:i + 1])
                            if isinstance(obj, dict):
                                out.append(obj)
                        except ValueError:
                            pass
                        start = -1
        i += 1
    # 末尾若有未闭合对象，游标回退到其起点，下次再解析
    state["pos"] = start if (depth > 0 and start >= 0) else i
    return out


def disputed_keys(first: dict, second: dict, *, mode: str = "score",
                  percent: float = GRADING_DISPUTE_PERCENT, cap: float = GRADING_DISPUTE_MAX_DIFF) -> list[str]:
    """模型 1、2 不一致的题号：评分模式看分差，智能批阅看判定。"""
    a, b = items_by_key(first), items_by_key(second)
    disputed = []
    for key in sorted(set(a) | set(b), key=sort_key):
        ia, ib = a.get(key), b.get(key)
        if mode == "smart":
            va, vb = (ia or {}).get("verdict"), (ib or {}).get("verdict")
            if va is None or vb is None or va != vb:
                disputed.append(key)
            continue
        full = max(to_float((ia or {}).get("max_score")) or 0.0, to_float((ib or {}).get("max_score")) or 0.0)
        full = full or float(first.get("max_score") or 0)
        s1, s2 = clamp(to_float((ia or {}).get("suggested_score")), full), clamp(to_float((ib or {}).get("suggested_score")), full)
        if s1 is None or s2 is None or abs(s1 - s2) > disagreement_threshold(full, percent, cap) + 1e-9:
            disputed.append(key)
    return disputed


def _decide_score(s1, s2, s3, threshold: float) -> tuple[str, float | None, list[str], str]:
    if s1 is None or s2 is None:
        return "anomaly", None, [], "模型 1 或模型 2 未给出该题分数，无法形成双模型共识，需教师手动评分。"
    diff = abs(s1 - s2)
    if diff <= threshold + 1e-9:
        return ("agreement", round((s1 + s2) / 2, 2), ["model1", "model2"],
                f"模型 1 与模型 2 分差 {diff:.2f} ≤ 阈值 {threshold:.2f}，取两者平均值。")
    if s3 is None:
        return ("anomaly", None, [],
                f"模型 1 与模型 2 分差 {diff:.2f} 超过阈值 {threshold:.2f}，且第三模型未成功评分，需教师手动评分。")
    d31, d32 = abs(s3 - s1), abs(s3 - s2)
    ok1, ok2 = d31 <= threshold + 1e-9, d32 <= threshold + 1e-9
    if ok1 or ok2:
        if ok1 and (not ok2 or d31 <= d32):
            peer, peer_score, peer_diff, sources = "模型 1", s1, d31, ["model3", "model1"]
        else:
            peer, peer_score, peer_diff, sources = "模型 2", s2, d32, ["model3", "model2"]
        return ("arbitrated", round((s3 + peer_score) / 2, 2), sources,
                f"模型 1 与模型 2 分差 {diff:.2f} 超过阈值 {threshold:.2f}；模型 3 与{peer}分差 {peer_diff:.2f} ≤ 阈值，取两者平均值。")
    return ("anomaly", None, [],
            f"三模型评分互不一致（模型 3 与模型 1/2 分差 {d31:.2f}/{d32:.2f} 均超过阈值 {threshold:.2f}），设定为异常，交给教师手动评分。")


def _decide_verdict(v1, v2, v3) -> tuple[str, str | None, list[str], str]:
    label = lambda v: VERDICT_LABELS.get(v, "未判定")  # noqa: E731
    if v1 is None or v2 is None:
        return "anomaly", None, [], "模型 1 或模型 2 未给出该题判定，需教师人工判定。"
    if v1 == v2:
        return "agreement", v1, ["model1", "model2"], f"模型 1 与模型 2 均判定为「{label(v1)}」，采纳该判定。"
    if v3 is None:
        return ("anomaly", None, [],
                f"模型 1 判「{label(v1)}」、模型 2 判「{label(v2)}」，第三模型未成功判定，需教师人工判定。")
    if v3 in (v1, v2):
        peer = "模型 1" if v3 == v1 else "模型 2"
        return ("arbitrated", v3, ["model3", "model1" if v3 == v1 else "model2"],
                f"模型 1 判「{label(v1)}」、模型 2 判「{label(v2)}」；模型 3 判「{label(v3)}」与{peer}一致，采纳「{label(v3)}」。")
    return ("anomaly", None, [],
            f"三模型判定互不一致（{label(v1)} / {label(v2)} / {label(v3)}），设定为异常，交给教师人工判定。")


def reconcile(
    first: dict[str, Any],
    second: dict[str, Any],
    third: dict[str, Any] | None = None,
    *,
    mode: str = "score",
    percent: float = GRADING_DISPUTE_PERCENT,
    cap: float = GRADING_DISPUTE_MAX_DIFF,
    model_names: tuple[str, str, str] = (AI_MODEL_1, AI_MODEL_2, AI_MODEL_3),
    errors: list[str] | None = None,
    questions: dict[str, dict] | None = None,
    max_score: float | None = None,
    provider: str = "three-model-consensus",
    extra: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """按三模型共识规则合并结果。third 为模型 3 的并行整卷结果（可为 None）；
    其分数/判定仅在模型 1/2 分歧的题上被采纳，一致题显示为未参与。bbox 参与融合。"""
    a, b, c = items_by_key(first), items_by_key(second), items_by_key(third)
    questions = questions or {}
    keys = sorted(set(a) | set(b) | set(c) | set(questions), key=sort_key)
    fallback_full = float(max_score if max_score is not None else (first.get("max_score") or 0))
    counts = {"agreement": 0, "arbitrated": 0, "anomaly": 0}
    verdict_counts = {v: 0 for v in VERDICTS}
    items: list[dict[str, Any]] = []

    for key in keys:
        i1, i2, i3 = a.get(key), b.get(key), c.get(key)
        base = i1 or i2 or i3 or {}
        qdef = questions.get(key) or {}
        full_candidates = [to_float((i or {}).get("max_score")) for i in (i1, i2, i3)]
        full = max([v for v in full_candidates if v is not None], default=0.0)
        full = max(full, to_float(qdef.get("max_score")) or 0.0)
        if not full and mode != "smart":
            full = fallback_full
        threshold = disagreement_threshold(full, percent, cap)

        if mode == "smart":
            v1, v2, v3 = ((i or {}).get("verdict") for i in (i1, i2, i3))
            decision, verdict, sources, reason = _decide_verdict(v1, v2, v3)
            verdict = verdict or "unclear"
            suggestion, scores = None, {}
            if decision == "agreement":
                v3 = None  # 模型 3 只仲裁分歧题，一致题不采纳其判定
            verdicts = {"model1": v1, "model2": v2, "model3": v3}
            needs_manual = decision == "anomaly" or verdict == "unclear"
        else:
            s1, s2, s3 = (clamp(to_float((i or {}).get("suggested_score")), full) for i in (i1, i2, i3))
            decision, suggestion, sources, reason = _decide_score(s1, s2, s3, threshold)
            if decision == "agreement":
                s3 = None  # 模型 3 只仲裁分歧题，一致题不采纳其分数
            scores = {"model1": s1, "model2": s2, "model3": s3}
            verdict = verdict_from_score(suggestion, full, str(base.get("correctness") or "")) if decision != "anomaly" else "unclear"
            verdicts = {}
            needs_manual = decision == "anomaly"

        counts[decision] += 1
        verdict_counts[verdict if verdict in verdict_counts else "unclear"] += 1
        base_reason = str(base.get("reason") or "").strip()
        full_reason = reason + (f" 评分依据：{base_reason}" if base_reason else "")
        knowledge = next(
            (str(i.get("knowledge_point")).strip() for i in (i1, i2, i3)
             if isinstance(i, dict) and str(i.get("knowledge_point") or "").strip()),
            str(qdef.get("knowledge_point") or ""),
        )
        mark = None
        if _qdef_located(qdef):
            mark = {"page": int(qdef.get("page_index") or 1), "x": qdef["x"], "y": qdef["y"], "w": qdef["w"], "h": qdef["h"]}
        else:
            mark = merge_marks([i.get("mark") for i in (i1, i2, i3) if isinstance(i, dict)])
        model_q = str(base.get("question") or "").strip()
        if mode == "smart" and model_q:
            # 智能批阅展示批阅模型实际判定所依据的题干，避免与判定脱节
            display_q = model_q
        else:
            display_q = str(qdef.get("stem") or model_q or "")
        items.append({
            "question_no": str(qdef.get("question_no") or base.get("question_no") or key),
            "question": display_q,
            "question_type": str(qdef.get("question_type") or base.get("question_type") or "objective"),
            "student_answer": str(base.get("student_answer") or ""),
            "reference_answer": str(qdef.get("reference_answer") or base.get("reference_answer") or ""),
            "ai_answer": next((str(i.get("ai_answer") or "") for i in (i1, i2, i3)
                               if isinstance(i, dict) and str(i.get("ai_answer") or "").strip()), ""),
            "completeness": str(base.get("completeness") or ""),
            "max_score": round(full, 2),
            "scores": scores,
            "suggested_score": suggestion,
            "score_sources": sources,
            "verdict": verdict,
            "verdicts": verdicts,
            "decision": decision,
            "decision_reason": full_reason,
            "reason": full_reason,
            "threshold": round(threshold, 2),
            "correctness": VERDICT_LABELS.get(verdict, "待判断"),
            "error_type": str(base.get("error_type") or ""),
            "knowledge_point": knowledge,
            "confidence": "low" if needs_manual else str(base.get("confidence") or "medium"),
            "needs_manual": needs_manual,
            "needs_review": True,
            "mark": mark,
        })

    resolved = [i["suggested_score"] for i in items if i["suggested_score"] is not None]
    score = round(sum(resolved), 2) if resolved and mode != "smart" else None
    judged = [i for i in items if i["verdict"] in ("correct", "partial", "wrong")]
    accuracy = round(sum(1 for i in judged if i["verdict"] == "correct") / len(judged) * 100, 1) if judged else None
    mastery = round(sum(VERDICT_CREDIT[i["verdict"]] for i in judged) / len(judged) * 100, 1) if judged else None
    result = {
        "provider": provider,
        "grading_mode": "smart" if mode == "smart" else (extra or {}).get("grading_mode", "whole"),
        "model": " + ".join(model_names),
        "models": [{"role": role, "model": name} for role, name in zip(("model1", "model2", "model3"), model_names)],
        "rules": {"percent": percent, "max_diff": cap, "formula": "min(max_diff, full_score * percent / 100)"},
        "consensus": counts,
        "verdict_counts": verdict_counts,
        "needs_manual": counts["anomaly"] > 0 or any(i["needs_manual"] for i in items),
        "errors": errors or [],
        "is_demo": False,
        "subject": str(first.get("subject") or ""),
        "score": score,
        "max_score": fallback_full,
        "accuracy": accuracy,
        "mastery": mastery,
        "student_name": str(first.get("student_name") or second.get("student_name") or ""),
        "student_no": str(first.get("student_no") or second.get("student_no") or ""),
        "recognized_text": str(first.get("recognized_text") or ""),
        "items": items,
        "summary": str(first.get("summary") or ""),
        "strengths": first.get("strengths") if isinstance(first.get("strengths"), list) else [],
        "improvements": first.get("improvements") if isinstance(first.get("improvements"), list) else [],
        "needs_review": True,
        "provisional": True,
        "review_reason": (
            "AI 判定仅为建议，必须由教师逐题核对后确认；异常题必须人工判定。"
            if mode == "smart" else
            "AI 评分仅为建议，必须由教师逐题核对后确认；异常题必须手动评分。"
        ),
    }
    if extra:
        result.update(extra)
    return result


def anomaly_item(question_no: str, max_score: float, reason: str, *, mode: str = "score", mark: dict | None = None) -> dict[str, Any]:
    """模型调用失败时的兜底题目项：标记异常，转人工。"""
    return {
        "question_no": str(question_no), "question": "", "question_type": "objective",
        "student_answer": "", "reference_answer": "", "ai_answer": "", "completeness": "",
        "max_score": round(float(max_score), 2),
        "scores": {"model1": None, "model2": None, "model3": None} if mode != "smart" else {},
        "suggested_score": None, "score_sources": [],
        "verdict": "unclear", "verdicts": {"model1": None, "model2": None, "model3": None} if mode == "smart" else {},
        "decision": "anomaly", "decision_reason": reason, "reason": reason, "threshold": 0,
        "correctness": "无法判定", "error_type": "", "knowledge_point": "",
        "confidence": "low", "needs_manual": True, "needs_review": True, "mark": mark,
    }


def failed_result(question_no: str, max_score: float, errors: list[str], *, mode: str = "score",
                  model_names: tuple[str, str, str] = (AI_MODEL_1, AI_MODEL_2, AI_MODEL_3),
                  subject: str = "", mark: dict | None = None, extra: dict | None = None) -> dict[str, Any]:
    item = anomaly_item(question_no, max_score, f"该题模型评分失败（{errors[-1][:160]}），需教师人工处理。", mode=mode, mark=mark)
    result = {
        "provider": "three-model-consensus", "grading_mode": "smart" if mode == "smart" else "whole",
        "model": " + ".join(model_names),
        "models": [{"role": role, "model": name} for role, name in zip(("model1", "model2", "model3"), model_names)],
        "rules": {"percent": GRADING_DISPUTE_PERCENT, "max_diff": GRADING_DISPUTE_MAX_DIFF,
                  "formula": "min(max_diff, full_score * percent / 100)"},
        "consensus": {"agreement": 0, "arbitrated": 0, "anomaly": 1},
        "verdict_counts": {"correct": 0, "partial": 0, "wrong": 0, "unclear": 1},
        "needs_manual": True, "errors": errors, "is_demo": False, "subject": subject,
        "score": None, "max_score": float(max_score), "accuracy": None, "mastery": None,
        "student_name": "", "student_no": "", "recognized_text": "",
        "items": [item], "summary": "", "strengths": [], "improvements": [],
        "needs_review": True, "provisional": True,
        "review_reason": "该题模型处理失败，必须由教师人工评分/判定。",
    }
    if extra:
        result.update(extra)
    return result


def clean_error_type(value: Any) -> str:
    text = str(value or "").strip()
    return "" if text.lower() in EMPTY_ERROR_TYPES else text


def summarize_items(items: list[dict]) -> dict[str, Any]:
    """题目级汇总：得分率 / 正确率 / 错误分布，供分析与教学意见复用。"""
    scored = [i for i in items if to_float(i.get("max_score"))]
    earned = full = 0.0
    for i in scored:
        score = to_float(i.get("teacher_score"))
        if score is None:
            score = to_float(i.get("suggested_score"))
        if score is None:
            continue
        earned += score
        full += float(i["max_score"])
    verdicts = {v: 0 for v in VERDICTS}
    for i in items:
        v = i.get("teacher_verdict") or i.get("verdict") or "unclear"
        verdicts[v if v in verdicts else "unclear"] += 1
    judged = verdicts["correct"] + verdicts["partial"] + verdicts["wrong"]
    return {
        "earned": round(earned, 2), "full": round(full, 2),
        "score_rate": round(earned / full * 100, 1) if full else None,
        "verdicts": verdicts,
        "accuracy": round(verdicts["correct"] / judged * 100, 1) if judged else None,
        "mastery": round((verdicts["correct"] + 0.5 * verdicts["partial"]) / judged * 100, 1) if judged else None,
    }


ProgressFn = Callable[[int], None]