"""成绩与学情汇总：逐题平均分、知识点掌握、学生画像、分数分布。

所有统计口径：教师确认分优先于 AI 建议分；智能批阅无分数，按判定信用
（正确 1 / 部分正确 0.5 / 错误 0）折算掌握率。
"""

import json
import re
from collections import defaultdict

from sqlalchemy.orm import Session

from .. import models
from ..ai.consensus import VERDICT_CREDIT, VERDICT_LABELS, clean_error_type, question_sort_key, to_float

MASTERED_RATE = 85.0
BASIC_RATE = 60.0
UNTAGGED = "未标注知识点"


def level_of(rate: float | None) -> str:
    if rate is None:
        return "待评估"
    return "掌握" if rate >= MASTERED_RATE else ("基本掌握" if rate >= BASIC_RATE else "待巩固")


def parse_result(task: models.GradingTask) -> dict:
    try:
        value = json.loads(task.result_json or "{}")
    except (TypeError, ValueError):
        return {}
    return value if isinstance(value, dict) else {}


def item_score(item: dict) -> float | None:
    score = to_float(item.get("teacher_score"))
    return score if score is not None else to_float(item.get("suggested_score"))


def item_verdict(item: dict) -> str:
    verdict = item.get("teacher_verdict") or item.get("verdict")
    if verdict in VERDICT_CREDIT:
        return verdict
    from ..ai.consensus import verdict_from_score

    derived = verdict_from_score(item_score(item), to_float(item.get("max_score")) or 0.0, str(item.get("correctness") or ""))
    return derived if derived in VERDICT_CREDIT else "unclear"


def item_rate(item: dict) -> float | None:
    """单题掌握率：有分值按得分率，否则按判定信用。"""
    full = to_float(item.get("max_score")) or 0.0
    score = item_score(item)
    if full > 0 and score is not None:
        return max(0.0, min(1.0, score / full))
    return VERDICT_CREDIT.get(item_verdict(item))


def item_pending_manual(item: dict) -> bool:
    """异常题且教师尚未处理。needs_manual 是历史标记，复核后仍保留，不能直接用于待办统计。"""
    return bool(item.get("needs_manual")) and not item.get("teacher_reviewed")


def item_weight(item: dict) -> float:
    return to_float(item.get("max_score")) or 1.0


def _student_label(task: models.GradingTask, result: dict, student: models.Student | None, filename: str) -> tuple[str, str]:
    if student:
        return student.name, student.student_no or result.get("student_no") or ""
    name = (result.get("student_name") or "").strip()
    no = (result.get("student_no") or "").strip()
    if not name and filename:
        name = re.sub(r"\.[^.]+$", "", filename)
    return name or f"任务 #{task.id}", no


def task_records(db: Session, tasks: list[models.GradingTask], *,
                 files: dict[int, str] | None = None,
                 students: dict[int, models.Student] | None = None) -> list[dict]:
    """把任务整理为统一记录，供逐题统计、知识点汇总与导出复用。"""
    if files is None:
        file_ids = [t.file_id for t in tasks if t.file_id]
        files = {f.id: f.original_name for f in db.query(models.SubmissionFile).filter(models.SubmissionFile.id.in_(file_ids or [-1]))}
    if students is None:
        student_ids = [t.student_id for t in tasks if t.student_id]
        students = {s.id: s for s in db.query(models.Student).filter(models.Student.id.in_(student_ids or [-1]))}
    records = []
    for task in tasks:
        result = parse_result(task)
        items = [i for i in (result.get("items") or []) if isinstance(i, dict)]
        student = students.get(task.student_id) if task.student_id else None
        filename = files.get(task.file_id or 0, "")
        name, no = _student_label(task, result, student, filename)
        scored = [i for i in items if (to_float(i.get("max_score")) or 0) > 0 and item_score(i) is not None]
        earned = sum(item_score(i) for i in scored)
        full = sum(to_float(i.get("max_score")) or 0 for i in scored)
        rates = [r for r in (item_rate(i) for i in items) if r is not None]
        verdicts = {v: 0 for v in VERDICT_CREDIT}
        for i in items:
            verdicts[item_verdict(i)] += 1
        judged = verdicts["correct"] + verdicts["partial"] + verdicts["wrong"]
        total = task.score if (task.confirmed and task.score is not None) else (round(earned, 2) if scored else None)
        records.append({
            "task_id": task.id,
            "assignment_id": task.assignment_id,
            "student_id": task.student_id,
            "student_name": name,
            "student_no": no,
            "file_id": task.file_id,
            "file_name": filename,
            "status": task.status,
            "confirmed": bool(task.confirmed),
            "grading_mode": result.get("grading_mode") or "whole",
            "score": round(total, 2) if total is not None else None,
            "max_score": task.max_score,
            "score_rate": round(total / task.max_score * 100, 1) if total is not None and task.max_score else None,
            "mastery": round(sum(rates) / len(rates) * 100, 1) if rates else None,
            "accuracy": round(verdicts["correct"] / judged * 100, 1) if judged else None,
            "verdicts": verdicts,
            "anomaly": sum(1 for i in items if item_pending_manual(i)),
            "low_confidence": sum(1 for i in items if i.get("confidence") == "low"),
            "items": items,
            "result": result,
            "created_at": task.created_at.isoformat() if task.created_at else "",
            "teacher_comment": task.teacher_comment or "",
        })
    return records


def question_defs(db: Session, assignment_ids: list[int]) -> dict[str, dict]:
    rows = db.query(models.AssignmentQuestion).filter(
        models.AssignmentQuestion.assignment_id.in_(assignment_ids or [-1])
    ).order_by(models.AssignmentQuestion.sort_order).all()
    defs: dict[str, dict] = {}
    for row in rows:
        defs.setdefault(str(row.question_no), row.as_dict())
    return defs


def question_stats(records: list[dict], defs: dict[str, dict] | None = None) -> list[dict]:
    """逐题统计：平均分、得分率、对错分布、常见错误、异常题数。"""
    defs = defs or {}
    buckets: dict[str, dict] = {}
    for record in records:
        for item in record["items"]:
            no = str(item.get("question_no") or "").strip()
            if not no:
                continue
            entry = buckets.setdefault(no, {
                "question_no": no, "stem": "", "question_type": "objective", "knowledge_point": "",
                "max_score": 0.0, "answered": 0, "scores": [], "rates": [],
                "verdicts": {v: 0 for v in VERDICT_CREDIT}, "errors": defaultdict(int),
                "anomaly": 0, "low_confidence": 0, "students": set(),
            })
            definition = defs.get(no) or {}
            entry["stem"] = entry["stem"] or definition.get("stem") or item.get("question") or ""
            entry["knowledge_point"] = entry["knowledge_point"] or definition.get("knowledge_point") or item.get("knowledge_point") or ""
            entry["question_type"] = definition.get("question_type") or item.get("question_type") or entry["question_type"]
            entry["max_score"] = max(entry["max_score"], to_float(item.get("max_score")) or 0.0, to_float(definition.get("max_score")) or 0.0)
            entry["answered"] += 1
            entry["students"].add(record["student_name"])
            score = item_score(item)
            if score is not None and (to_float(item.get("max_score")) or 0) > 0:
                entry["scores"].append(score)
            rate = item_rate(item)
            if rate is not None:
                entry["rates"].append(rate)
            entry["verdicts"][item_verdict(item)] += 1
            if item_pending_manual(item):
                entry["anomaly"] += 1
            if item.get("confidence") == "low":
                entry["low_confidence"] += 1
            error = clean_error_type(item.get("error_type"))
            if error:
                entry["errors"][error] += 1
            elif item_verdict(item) in ("wrong", "partial"):
                entry["errors"][VERDICT_LABELS[item_verdict(item)]] += 1

    out = []
    for no, entry in buckets.items():
        scores, rates = entry["scores"], entry["rates"]
        verdicts = entry["verdicts"]
        judged = verdicts["correct"] + verdicts["partial"] + verdicts["wrong"]
        avg = round(sum(scores) / len(scores), 2) if scores else None
        score_rate = round(sum(rates) / len(rates) * 100, 1) if rates else None
        errors = sorted(entry["errors"].items(), key=lambda kv: kv[1], reverse=True)
        out.append({
            "question_no": no,
            "stem": entry["stem"],
            "question_type": entry["question_type"],
            "knowledge_point": entry["knowledge_point"] or UNTAGGED,
            "max_score": round(entry["max_score"], 2),
            "answered": entry["answered"],
            "students": len(entry["students"]),
            "average_score": avg,
            "score_rate": score_rate,
            "level": level_of(score_rate),
            "correct": verdicts["correct"], "partial": verdicts["partial"],
            "wrong": verdicts["wrong"], "unclear": verdicts["unclear"],
            "accuracy": round(verdicts["correct"] / judged * 100, 1) if judged else None,
            "anomaly": entry["anomaly"], "low_confidence": entry["low_confidence"],
            "errors": [{"label": k, "count": v} for k, v in errors[:4]],
            "top_error": errors[0][0] if errors else "",
        })
    out.sort(key=lambda q: question_sort_key(q["question_no"]))
    return out


def knowledge_stats(records: list[dict]) -> tuple[list[dict], list[dict]]:
    """知识点掌握：全班掌握率 + 学生 × 知识点矩阵（含雷达图数据）。"""
    per_student: dict[str, dict] = {}
    totals: dict[str, dict] = {}
    for record in records:
        key = str(record["student_id"] or record["student_name"])
        entry = per_student.setdefault(key, {
            "student_id": record["student_id"], "name": record["student_name"],
            "student_no": record["student_no"], "earned": 0.0, "weight": 0.0,
            "knowledge": {}, "tasks": 0, "confirmed": 0,
        })
        entry["tasks"] += 1
        entry["confirmed"] += 1 if record["confirmed"] else 0
        for item in record["items"]:
            rate = item_rate(item)
            if rate is None:
                continue
            weight = item_weight(item)
            kp = (item.get("knowledge_point") or "").strip() or UNTAGGED
            kd = entry["knowledge"].setdefault(kp, {"earned": 0.0, "weight": 0.0, "questions": 0})
            kd["earned"] += rate * weight
            kd["weight"] += weight
            kd["questions"] += 1
            entry["earned"] += rate * weight
            entry["weight"] += weight
            cd = totals.setdefault(kp, {"earned": 0.0, "weight": 0.0, "students": set(), "questions": 0})
            cd["earned"] += rate * weight
            cd["weight"] += weight
            cd["students"].add(key)
            cd["questions"] += 1

    points = []
    for name, cd in totals.items():
        rate = round(cd["earned"] / cd["weight"] * 100, 1) if cd["weight"] else None
        levels = {"掌握": 0, "基本掌握": 0, "待巩固": 0}
        for entry in per_student.values():
            kd = entry["knowledge"].get(name)
            if not kd or not kd["weight"]:
                continue
            levels[level_of(kd["earned"] / kd["weight"] * 100)] += 1
        points.append({
            "name": name, "rate": rate, "level": level_of(rate),
            "students": len(cd["students"]), "questions": cd["questions"],
            "mastered": levels["掌握"], "basic": levels["基本掌握"], "weak": levels["待巩固"],
        })
    points.sort(key=lambda p: (p["rate"] if p["rate"] is not None else 101, p["name"]))

    students = []
    for entry in per_student.values():
        items = []
        for name, kd in entry["knowledge"].items():
            rate = round(kd["earned"] / kd["weight"] * 100, 1) if kd["weight"] else None
            items.append({"name": name, "rate": rate, "level": level_of(rate), "questions": kd["questions"]})
        items.sort(key=lambda x: (x["rate"] if x["rate"] is not None else 101, x["name"]))
        overall = round(entry["earned"] / entry["weight"] * 100, 1) if entry["weight"] else None
        students.append({
            "student_id": entry["student_id"], "name": entry["name"], "student_no": entry["student_no"],
            "rate": overall, "level": level_of(overall), "knowledge": items,
            "weakest": [i["name"] for i in items if i["rate"] is not None and i["rate"] < BASIC_RATE][:3],
            "task_count": entry["tasks"], "confirmed": entry["confirmed"],
        })
    students.sort(key=lambda s: (s["rate"] if s["rate"] is not None else 101, s["name"]))
    return points, students


def score_distribution(records: list[dict]) -> dict:
    buckets = [0, 0, 0, 0, 0]
    labels = ["<60%", "60-70%", "70-80%", "80-90%", "90-100%"]
    counted = 0
    for record in records:
        rate = record["score_rate"] if record["score_rate"] is not None else record["mastery"]
        if rate is None:
            continue
        counted += 1
        idx = 4 if rate >= 90 else 3 if rate >= 80 else 2 if rate >= 70 else 1 if rate >= 60 else 0
        buckets[idx] += 1
    return {"buckets": labels, "counts": buckets, "total": counted}


def error_distribution(records: list[dict], limit: int = 8) -> tuple[list[dict], int]:
    counts: dict[str, int] = defaultdict(int)
    for record in records:
        for item in record["items"]:
            error = clean_error_type(item.get("error_type"))
            if error:
                counts[error] += 1
            elif item_verdict(item) in ("wrong", "partial"):
                counts[VERDICT_LABELS[item_verdict(item)]] += 1
    ordered = sorted(counts.items(), key=lambda kv: kv[1], reverse=True)
    return [{"label": k, "count": v} for k, v in ordered[:limit]], sum(counts.values())


def decision_counts(records: list[dict]) -> dict:
    counts = {"agreement": 0, "arbitrated": 0, "anomaly": 0}
    for record in records:
        for item in record["items"]:
            decision = item.get("decision")
            if decision in counts:
                counts[decision] += 1
    return counts


def score_rows(records: list[dict]) -> tuple[list[str], list[dict]]:
    """成绩表：题号列 + 每个学生逐题得分，供 CSV 导出与考试明细复用。"""
    question_nos = sorted({str(i.get("question_no")) for r in records for i in r["items"] if i.get("question_no")},
                          key=question_sort_key)
    rows = []
    for record in records:
        items = {str(i.get("question_no")): i for i in record["items"]}
        scores, errors = {}, []
        for no in question_nos:
            item = items.get(no)
            if not item:
                scores[no] = ""
                continue
            score = item_score(item)
            if score is not None:
                scores[no] = score
            elif record["grading_mode"] == "smart":
                scores[no] = VERDICT_LABELS.get(item_verdict(item), "未判定")
            else:
                scores[no] = "未评"
            error = clean_error_type(item.get("error_type"))
            if error:
                errors.append(f"第{no}题{error}")
            elif item_pending_manual(item):
                errors.append(f"第{no}题异常待人工")
        rows.append({
            "task_id": record["task_id"], "student_id": record["student_id"],
            "student_name": record["student_name"], "student_no": record["student_no"],
            "file_name": record["file_name"], "score": record["score"], "max_score": record["max_score"],
            "score_rate": record["score_rate"], "accuracy": record["accuracy"], "mastery": record["mastery"],
            "confirmed": record["confirmed"], "grading_mode": record["grading_mode"],
            "question_scores": [scores[no] for no in question_nos],
            "errors": "；".join(errors),
        })
    return question_nos, rows


def summarize(records: list[dict]) -> dict:
    confirmed = [r for r in records if r["confirmed"]]
    scored = [r for r in records if r["score"] is not None]
    rates = [r["score_rate"] for r in records if r["score_rate"] is not None]
    masteries = [r["mastery"] for r in records if r["mastery"] is not None]
    accuracies = [r["accuracy"] for r in records if r["accuracy"] is not None]
    return {
        "submissions": len(records),
        "graded": sum(1 for r in records if r["items"]),
        "confirmed": len(confirmed),
        "awaiting_review": sum(1 for r in records if not r["confirmed"] and r["items"]),
        "queued": sum(1 for r in records if r["status"] in ("queued", "failed")),
        "processing": sum(1 for r in records if r["status"] == "processing"),
        "anomaly_submissions": sum(1 for r in records if r["anomaly"]),
        "anomaly_items": sum(r["anomaly"] for r in records),
        "low_confidence_items": sum(r["low_confidence"] for r in records),
        "average_score": round(sum(r["score"] for r in scored) / len(scored), 2) if scored else None,
        "confirmed_average": round(sum(r["score"] for r in confirmed if r["score"] is not None) / len([r for r in confirmed if r["score"] is not None]), 2)
        if [r for r in confirmed if r["score"] is not None] else None,
        "average_rate": round(sum(rates) / len(rates), 1) if rates else None,
        "mastery": round(sum(masteries) / len(masteries), 1) if masteries else None,
        "accuracy": round(sum(accuracies) / len(accuracies), 1) if accuracies else None,
        "confirm_rate": round(len(confirmed) / len(records) * 100) if records else 0,
        "max_score": max((r["max_score"] for r in records), default=100),
    }


def radar_points(knowledge: list[dict], limit: int = 8) -> list[dict]:
    """雷达图顶点：按题量优先取主要知识点，保证图形稳定可读。"""
    ordered = sorted(knowledge, key=lambda k: (-k.get("questions", 0), k["name"]))[:limit]
    return [{"name": k["name"], "rate": k["rate"] if k["rate"] is not None else 0, "level": k["level"]} for k in ordered]


def build_analysis(records: list[dict], defs: dict[str, dict] | None = None, scope_label: str = "") -> dict:
    """一份完整学情分析：总览 + 逐题 + 知识点 + 学生 + 分布 + 教学意见。"""
    from . import teaching

    points, students = knowledge_stats(records)
    errors, error_total = error_distribution(records)
    analysis = {
        "scope_label": scope_label,
        "stats": summarize(records),
        "questions": question_stats(records, defs),
        "knowledge": points,
        "students": students,
        "distribution": score_distribution(records),
        "errors": errors,
        "error_total": error_total,
        "decisions": decision_counts(records),
    }
    analysis["insights"] = teaching.build_insights(analysis)
    return analysis