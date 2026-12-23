"""教学意见：基于逐题统计与知识点掌握的规则分析，可叠加 AI 建议。"""

from typing import Any

from . import scorebook
from ..ai import clients


def build_insights(analysis: dict) -> list[dict]:
    """返回 [{kind, text}]，kind 用于前端配色（warn/danger/info/ok）。"""
    stats = analysis.get("stats") or {}
    questions = analysis.get("questions") or []
    knowledge = analysis.get("knowledge") or []
    students = analysis.get("students") or []
    insights: list[dict] = []

    if not stats.get("submissions"):
        return [{"kind": "info", "text": "还没有批改数据。上传答卷并运行批阅后，这里会给出逐题讲评与教学建议。"}]

    weak_questions = [q for q in questions if (q.get("score_rate") if q.get("score_rate") is not None else q.get("accuracy")) is not None
                    and (q.get("score_rate") if q.get("score_rate") is not None else q.get("accuracy")) < scorebook.BASIC_RATE]
    if weak_questions:
        worst = weak_questions[:3]
        detail = "、".join(
            f"第{q['question_no']}题（{q['knowledge_point']}，{q['score_rate'] if q['score_rate'] is not None else q['accuracy']}%）"
            for q in worst
        )
        insights.append({"kind": "danger", "text": f"优先讲评 {detail}：得分率低于 60%，建议先重讲概念再带练同类题。"})

    partial_heavy = [q for q in questions if q["partial"] >= max(2, q["answered"] // 3) and q["question_type"] == "subjective"]
    if partial_heavy:
        nos = "、".join(f"第{q['question_no']}题" for q in partial_heavy[:3])
        insights.append({"kind": "warn", "text": f"{nos} 多数学生只拿到部分分，问题集中在答题完整性：建议示范「步骤 + 结论」的书写规范。"})

    errors = analysis.get("errors") or []
    if errors:
        top = errors[0]
        insights.append({"kind": "warn", "text": f"最常见的错误是「{top['label']}」（{top['count']} 处），建议用一道典型错例做集体纠错。"})

    weak_points = [k for k in knowledge if k["rate"] is not None and k["rate"] < scorebook.BASIC_RATE]
    if weak_points:
        names = "、".join(k["name"] for k in weak_points[:3])
        insights.append({"kind": "danger", "text": f"薄弱知识点：{names}。建议布置 3-5 道针对性巩固题，下节课前小测复查。"})

    strong_points = [k for k in knowledge if k["rate"] is not None and k["rate"] >= scorebook.MASTERED_RATE]
    if strong_points:
        names = "、".join(k["name"] for k in strong_points[:3])
        insights.append({"kind": "ok", "text": f"{names} 掌握良好（≥85%），可以快速带过，把课时留给薄弱点。"})

    weak_students = [s for s in students if s["rate"] is not None and s["rate"] < scorebook.BASIC_RATE]
    if weak_students:
        names = "、".join(s["name"] for s in weak_students[:5])
        insights.append({"kind": "warn", "text": f"需要个别辅导：{names}（{len(weak_students)} 人整体掌握率低于 60%），建议课后分层任务。"})

    if stats.get("anomaly_items"):
        insights.append({"kind": "danger", "text": f"有 {stats['anomaly_items']} 道题三模型未达成共识，已转人工；请核对原卷后再确认成绩。"})
    if stats.get("low_confidence_items"):
        insights.append({"kind": "warn", "text": f"有 {stats['low_confidence_items']} 道题 AI 置信度低（多为字迹模糊或主观题），建议对照原卷复核。"})

    if stats.get("average_rate") is not None:
        insights.append({"kind": "info", "text": f"本次平均得分率 {stats['average_rate']}%，已确认 {stats['confirmed']} / {stats['submissions']} 份。"})
    elif stats.get("mastery") is not None:
        insights.append({"kind": "info", "text": f"本次平均掌握率 {stats['mastery']}%（智能批阅按对错折算），已确认 {stats['confirmed']} / {stats['submissions']} 份。"})

    if not insights:
        insights.append({"kind": "ok", "text": "本次批改整体表现稳定，没有明显的共性错误，可按原计划推进。"})
    return insights


def _prompt_payload(analysis: dict) -> str:
    stats = analysis.get("stats") or {}
    lines = [f"批改范围：{analysis.get('scope_label') or '本次批改'}", f"答卷 {stats.get('submissions', 0)} 份，已确认 {stats.get('confirmed', 0)} 份"]
    if stats.get("average_rate") is not None:
        lines.append(f"平均得分率 {stats['average_rate']}%")
    if stats.get("mastery") is not None:
        lines.append(f"平均掌握率 {stats['mastery']}%")
    for q in (analysis.get("questions") or [])[:12]:
        rate = q["score_rate"] if q["score_rate"] is not None else q["accuracy"]
        lines.append(
            f"- 第{q['question_no']}题（{q['knowledge_point']}，{'主观题' if q['question_type'] == 'subjective' else '客观题'}）："
            f"得分率 {rate}%，正确 {q['correct']} / 部分 {q['partial']} / 错误 {q['wrong']}，常见错误 {q['top_error'] or '无'}"
        )
    for k in (analysis.get("knowledge") or [])[:8]:
        lines.append(f"- 知识点「{k['name']}」：掌握率 {k['rate']}%，待巩固 {k['weak']} 人")
    weak = [s["name"] for s in (analysis.get("students") or []) if s["rate"] is not None and s["rate"] < 60][:8]
    if weak:
        lines.append("需要关注的学生：" + "、".join(weak))
    return "\n".join(lines)


def generate_ai_advice(settings: dict[str, Any], analysis: dict) -> tuple[str | None, str | None]:
    """调用模型 1 生成教学建议；失败时返回 (None, 原因)，规则分析仍然可用。"""
    from .. import app_settings

    base, key, model, provider = app_settings.model_endpoint(settings, 1)
    if not key or not base:
        return None, "未配置 AI API Key，无法生成 AI 教学建议；可在「API 设置」配置后重试。"
    if not (analysis.get("stats") or {}).get("submissions"):
        return None, "暂无批改数据，无法生成教学建议。"
    prompt = (
        "你是资深教研员。根据以下批改统计，给出 4-6 条可直接执行的教学建议，"
        "每条不超过 60 字，按「讲评顺序 → 共性纠错 → 分层练习 → 复查安排」组织，"
        "聚焦具体题目与知识点，不要空话，不要输出 Markdown 围栏。\n\n" + _prompt_payload(analysis)
    )
    try:
        content = clients.chat(provider=provider, base_url=base, api_key=key, model=model,
                               messages=[{"role": "user", "content": prompt}], timeout=90)
        text = str(content).strip()[:2000]
        return (text, None) if text else (None, "AI 未返回内容，请稍后重试。")
    except Exception as exc:  # noqa: BLE001 - AI 失败降级为规则分析
        return None, f"AI 建议生成失败（{type(exc).__name__}），已展示本地规则分析。"