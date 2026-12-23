"""试卷批改：考试 CRUD、收卷作业、整场明细 / 分析 / 导出。"""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from .. import models, schemas
from ..db import get_db
from ..services import exporting, files, scorebook
from .deps import current_user, exam_assignment_ids, owned_class, owned_exam

router = APIRouter(prefix="/api/v1/exams", tags=["试卷批改"])

SYNC_FIELDS = ("total_score", "grading_mode", "grading_criteria", "ocr_enabled", "class_id", "subject")


def _intake(db: Session, exam: models.Exam) -> models.Assignment:
    """考试的默认收卷作业：答卷上传与题目配置都挂在这份作业上（懒创建）。"""
    intake = db.query(models.Assignment).filter_by(exam_id=exam.id, teacher_id=exam.teacher_id).order_by(models.Assignment.id).first()
    if intake:
        return intake
    intake = models.Assignment(
        teacher_id=exam.teacher_id, class_id=exam.class_id, exam_id=exam.id, title=exam.title,
        subject=exam.subject, assignment_type="exam", grading_mode=exam.grading_mode,
        total_score=exam.total_score, grading_criteria=exam.grading_criteria, ocr_enabled=exam.ocr_enabled,
    )
    db.add(intake); db.commit(); db.refresh(intake)
    return intake


def _tasks(db: Session, exam_id: int, teacher_id: int) -> list[models.GradingTask]:
    ids = exam_assignment_ids(db, exam_id, teacher_id)
    return db.query(models.GradingTask).filter(
        models.GradingTask.teacher_id == teacher_id,
        models.GradingTask.assignment_id.in_(ids or [-1]),
    ).order_by(models.GradingTask.id).all()


@router.get("")
def list_exams(db: Session = Depends(get_db), user=Depends(current_user)):
    rows = db.query(models.Exam).filter_by(teacher_id=user.id).order_by(models.Exam.id.desc()).all()
    out = []
    for exam in rows:
        assignments = db.query(models.Assignment).filter_by(exam_id=exam.id, teacher_id=user.id).order_by(models.Assignment.id).all()
        tasks = _tasks(db, exam.id, user.id)
        out.append({
            "id": exam.id, "title": exam.title, "subject": exam.subject, "class_id": exam.class_id,
            "exam_date": exam.exam_date, "status": exam.status, "total_score": exam.total_score,
            "grading_mode": exam.grading_mode, "grading_criteria": exam.grading_criteria,
            "ocr_enabled": bool(exam.ocr_enabled), "assignment_count": len(assignments),
            "intake_assignment_id": assignments[0].id if assignments else None,
            "task_count": len(tasks), "confirmed_count": sum(1 for t in tasks if t.confirmed),
            "created_at": exam.created_at.isoformat(),
        })
    return out


@router.post("")
def create_exam(data: schemas.ExamIn, db: Session = Depends(get_db), user=Depends(current_user)):
    if data.class_id is not None:
        owned_class(db, data.class_id, user.id)
    row = models.Exam(teacher_id=user.id, **data.model_dump())
    db.add(row); db.commit(); db.refresh(row)
    intake = _intake(db, row)
    return {"id": row.id, "title": row.title, "status": row.status, "intake_assignment_id": intake.id}


@router.post("/{exam_id}/intake")
def exam_intake(exam_id: int, db: Session = Depends(get_db), user=Depends(current_user)):
    exam = owned_exam(db, exam_id, user.id)
    return {"assignment_id": _intake(db, exam).id}


@router.put("/{exam_id}")
def update_exam(exam_id: int, data: schemas.ExamUpdateIn, db: Session = Depends(get_db), user=Depends(current_user)):
    row = owned_exam(db, exam_id, user.id)
    payload = data.model_dump(exclude_unset=True)
    if payload.get("class_id") is not None:
        owned_class(db, payload["class_id"], user.id)
    for key, value in payload.items():
        setattr(row, key, value)
    intake = db.query(models.Assignment).filter_by(exam_id=row.id, teacher_id=user.id).order_by(models.Assignment.id).first()
    if intake:
        for key in SYNC_FIELDS:
            if key in payload:
                setattr(intake, key, payload[key])
    db.commit()
    return {"id": row.id, "title": row.title, "status": row.status}


@router.delete("/{exam_id}")
def delete_exam(exam_id: int, db: Session = Depends(get_db), user=Depends(current_user)):
    """删除考试：连同收卷作业、答卷文件与批改任务一并清理，不可恢复。"""
    exam = owned_exam(db, exam_id, user.id)
    assignments = db.query(models.Assignment).filter_by(exam_id=exam_id, teacher_id=user.id).all()
    task_total = file_total = 0
    for assignment in assignments:
        task_total += db.query(models.GradingTask).filter_by(assignment_id=assignment.id).delete()
        submission_files = db.query(models.SubmissionFile).filter_by(assignment_id=assignment.id).all()
        file_total += files.delete_from_disk(submission_files)
        db.query(models.SubmissionFile).filter_by(assignment_id=assignment.id).delete()
        db.query(models.AssignmentQuestion).filter_by(assignment_id=assignment.id).delete()
        db.delete(assignment)
    db.delete(exam); db.commit()
    return {"ok": True, "assignments": len(assignments), "files": file_total, "tasks": task_total}


@router.get("/{exam_id}/detail")
def exam_detail(exam_id: int, db: Session = Depends(get_db), user=Depends(current_user)):
    exam = owned_exam(db, exam_id, user.id)
    records = scorebook.task_records(db, _tasks(db, exam_id, user.id))
    question_nos, rows = scorebook.score_rows(records)
    rows.sort(key=lambda r: (r["score"] is None, -(r["score"] or 0)))
    return {
        "exam": {"id": exam.id, "title": exam.title, "subject": exam.subject, "class_id": exam.class_id,
                 "exam_date": exam.exam_date, "status": exam.status, "total_score": exam.total_score,
                 "grading_mode": exam.grading_mode},
        "assignments": [{"id": a.id, "title": a.title, "status": a.status, "total_score": a.total_score}
                        for a in db.query(models.Assignment).filter_by(exam_id=exam_id, teacher_id=user.id)],
        "question_nos": question_nos,
        "students": rows,
        "stats": scorebook.summarize(records),
    }


@router.get("/{exam_id}/analysis")
def exam_analysis(exam_id: int, db: Session = Depends(get_db), user=Depends(current_user)):
    exam = owned_exam(db, exam_id, user.id)
    records = scorebook.task_records(db, _tasks(db, exam_id, user.id))
    defs = scorebook.question_defs(db, exam_assignment_ids(db, exam_id, user.id))
    analysis = scorebook.build_analysis(records, defs, f"考试《{exam.title}》")
    question_nos, rows = scorebook.score_rows(records)
    analysis["exam"] = {"id": exam.id, "title": exam.title, "subject": exam.subject, "exam_date": exam.exam_date,
                        "total_score": exam.total_score, "grading_mode": exam.grading_mode, "class_id": exam.class_id}
    analysis["question_nos"] = question_nos
    analysis["score_rows"] = rows
    analysis["radar"] = scorebook.radar_points(analysis["knowledge"])
    return analysis


@router.get("/{exam_id}/export")
def export_exam_scores(exam_id: int, db: Session = Depends(get_db), user=Depends(current_user)):
    exam = owned_exam(db, exam_id, user.id)
    tasks = _tasks(db, exam_id, user.id)
    if not tasks:
        raise HTTPException(400, "该考试还没有批改数据，无法导出")
    return exporting.scores_csv(exam.title, scorebook.task_records(db, tasks), f"exam-{exam_id}")