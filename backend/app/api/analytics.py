"""学情分析：总览、逐题统计、知识点掌握、教学意见。"""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from .. import models, schemas
from ..db import get_db
from ..services import scorebook, teaching
from .deps import current_user, exam_assignment_ids, owned_assignment, owned_class, owned_exam, tasks_of

router = APIRouter(prefix="/api/v1/analytics", tags=["学情分析"])


def _scope(db: Session, user, scope: str, scope_id: int | None):
    """按范围取任务、题目定义与展示名。"""
    if scope == "assignment":
        if not scope_id:
            raise HTTPException(400, "缺少作业 id")
        assignment = owned_assignment(db, scope_id, user.id)
        tasks = tasks_of(db, user.id, assignment_id=scope_id)
        defs = {q.question_no: q.as_dict() for q in assignment.questions}
        return tasks, defs, f"作业《{assignment.title}》"
    if scope == "exam":
        if not scope_id:
            raise HTTPException(400, "缺少考试 id")
        exam = owned_exam(db, scope_id, user.id)
        tasks = tasks_of(db, user.id, exam_id=scope_id)
        defs = scorebook.question_defs(db, exam_assignment_ids(db, scope_id, user.id))
        return tasks, defs, f"考试《{exam.title}》"
    if scope == "class":
        if not scope_id:
            raise HTTPException(400, "缺少班级 id")
        row = owned_class(db, scope_id, user.id)
        tasks = tasks_of(db, user.id, class_id=scope_id)
        ids = [a.id for a in db.query(models.Assignment).filter_by(class_id=scope_id, teacher_id=user.id)]
        defs = scorebook.question_defs(db, ids)
        return tasks, defs, f"班级《{row.name}》"
    tasks = tasks_of(db, user.id)
    ids = [a.id for a in db.query(models.Assignment).filter_by(teacher_id=user.id)]
    return tasks, scorebook.question_defs(db, ids), "全部批改"


@router.get("/overview")
def overview(class_id: int | None = None, assignment_id: int | None = None, exam_id: int | None = None,
             db: Session = Depends(get_db), user=Depends(current_user)):
    tasks = tasks_of(db, user.id, assignment_id=assignment_id, exam_id=exam_id, class_id=class_id)
    records = scorebook.task_records(db, tasks)
    stats = scorebook.summarize(records)
    errors, error_total = scorebook.error_distribution(records)
    titles = {a.id: a.title for a in db.query(models.Assignment).filter_by(teacher_id=user.id)}
    by_assignment: dict[int, list] = {}
    for record in records:
        by_assignment.setdefault(record["assignment_id"], []).append(record)
    assignment_stats = []
    for assignment_id, group in by_assignment.items():
        summary = scorebook.summarize(group)
        assignment_stats.append({
            "assignment_id": assignment_id, "title": titles.get(assignment_id, f"作业 #{assignment_id}"),
            "total": summary["submissions"], "confirmed": summary["confirmed"],
            "average_score": summary["average_score"], "average_rate": summary["average_rate"],
            "mastery": summary["mastery"], "max_score": summary["max_score"],
        })
    assignment_stats.sort(key=lambda e: e["assignment_id"], reverse=True)
    return {
        **stats,
        "total_submissions": stats["submissions"],
        "anomaly_submissions": stats["anomaly_submissions"],
        "decision_counts": scorebook.decision_counts(records),
        "error_counts": errors, "error_total": error_total,
        "score_distribution": scorebook.score_distribution(records),
        "assignment_stats": assignment_stats[:12],
        "note": "统计口径：教师确认分优先于 AI 建议分；智能批阅按对错折算掌握率。",
    }


@router.get("/knowledge")
def knowledge(class_id: int | None = None, assignment_id: int | None = None, exam_id: int | None = None,
              db: Session = Depends(get_db), user=Depends(current_user)):
    tasks = tasks_of(db, user.id, assignment_id=assignment_id, exam_id=exam_id, class_id=class_id)
    records = scorebook.task_records(db, tasks)
    points, students = scorebook.knowledge_stats(records)
    return {
        "knowledge_points": points, "students": students, "task_count": len(records),
        "radar": scorebook.radar_points(points),
        "class_average": round(sum(s["rate"] for s in students if s["rate"] is not None) /
                               len([s for s in students if s["rate"] is not None]), 1)
        if any(s["rate"] is not None for s in students) else None,
    }


@router.get("/questions")
def questions(class_id: int | None = None, assignment_id: int | None = None, exam_id: int | None = None,
              db: Session = Depends(get_db), user=Depends(current_user)):
    """逐题平均分 / 得分率 / 对错分布。"""
    scope = "assignment" if assignment_id else "exam" if exam_id else "class" if class_id else "all"
    tasks, defs, label = _scope(db, user, scope, assignment_id or exam_id or class_id)
    records = scorebook.task_records(db, tasks)
    return {"scope_label": label, "questions": scorebook.question_stats(records, defs),
            "stats": scorebook.summarize(records)}


@router.get("/analysis")
def analysis(scope: str = "all", id: int | None = None, db: Session = Depends(get_db), user=Depends(current_user)):
    """按范围返回完整学情分析（逐题 / 知识点 / 学生 / 分布 / 教学意见）。"""
    if scope not in ("all", "assignment", "exam", "class"):
        raise HTTPException(400, "不支持的分析范围")
    tasks, defs, label = _scope(db, user, scope, id)
    records = scorebook.task_records(db, tasks)
    result = scorebook.build_analysis(records, defs, label)
    question_nos, rows = scorebook.score_rows(records)
    result["question_nos"] = question_nos
    result["score_rows"] = rows
    result["radar"] = scorebook.radar_points(result["knowledge"])
    result["scope"] = scope
    result["scope_id"] = id
    return result


@router.post("/advice")
def advice(data: schemas.AdviceIn, db: Session = Depends(get_db), user=Depends(current_user)):
    """教学意见：规则分析始终返回；ai=true 时才调用模型生成 AI 建议。"""
    from .. import app_settings

    tasks, defs, label = _scope(db, user, data.scope, data.id)
    records = scorebook.task_records(db, tasks)
    analysis = scorebook.build_analysis(records, defs, label)
    ai_tip, ai_error = (None, None)
    if data.ai:
        ai_tip, ai_error = teaching.generate_ai_advice(app_settings.get_ai_settings(db), analysis)
    return {"insights": analysis["insights"], "ai_tip": ai_tip, "ai_error": ai_error,
            "scope_label": label, "stats": analysis["stats"], "questions": analysis["questions"],
            "knowledge": analysis["knowledge"], "radar": scorebook.radar_points(analysis["knowledge"])}