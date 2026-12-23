"""路由共用依赖：归属校验、分页、任务查询。"""

from fastapi import HTTPException
from sqlalchemy.orm import Session

from .. import models
from ..security import current_user  # noqa: F401 - 路由统一从这里取当前教师


def owned_class(db: Session, class_id: int, teacher_id: int) -> models.ClassRoom:
    row = db.query(models.ClassRoom).filter_by(id=class_id, teacher_id=teacher_id).first()
    if not row:
        raise HTTPException(404, "班级不存在")
    return row


def owned_assignment(db: Session, assignment_id: int, teacher_id: int) -> models.Assignment:
    row = db.query(models.Assignment).filter_by(id=assignment_id, teacher_id=teacher_id).first()
    if not row:
        raise HTTPException(404, "作业不存在")
    return row


def owned_exam(db: Session, exam_id: int, teacher_id: int) -> models.Exam:
    row = db.query(models.Exam).filter_by(id=exam_id, teacher_id=teacher_id).first()
    if not row:
        raise HTTPException(404, "考试不存在")
    return row


def owned_task(db: Session, task_id: int, teacher_id: int) -> models.GradingTask:
    row = db.query(models.GradingTask).filter_by(id=task_id, teacher_id=teacher_id).first()
    if not row:
        raise HTTPException(404, "批改任务不存在")
    return row


def owned_file(db: Session, assignment_id: int, file_id: int, teacher_id: int) -> models.SubmissionFile:
    row = db.query(models.SubmissionFile).filter_by(id=file_id, assignment_id=assignment_id, teacher_id=teacher_id).first()
    if not row:
        raise HTTPException(404, "文件不存在")
    return row


def exam_assignment_ids(db: Session, exam_id: int, teacher_id: int) -> list[int]:
    return [a.id for a in db.query(models.Assignment).filter_by(exam_id=exam_id, teacher_id=teacher_id)]


def tasks_of(db: Session, teacher_id: int, *, assignment_id: int | None = None,
             exam_id: int | None = None, class_id: int | None = None) -> list[models.GradingTask]:
    query = db.query(models.GradingTask).filter_by(teacher_id=teacher_id)
    if assignment_id:
        query = query.filter_by(assignment_id=assignment_id)
    elif exam_id:
        query = query.filter(models.GradingTask.assignment_id.in_(exam_assignment_ids(db, exam_id, teacher_id) or [-1]))
    elif class_id:
        ids = [a.id for a in db.query(models.Assignment).filter_by(class_id=class_id, teacher_id=teacher_id)]
        query = query.filter(models.GradingTask.assignment_id.in_(ids or [-1]))
    return query.order_by(models.GradingTask.id).all()


def require_api_key(db: Session, action: str) -> dict:
    from .. import app_settings

    settings = app_settings.get_ai_settings(db)
    base, key = app_settings.model_endpoint(settings, 1)[:2]
    if not key or not base:
        raise HTTPException(400, f"未配置 AI API Key，无法{action}；请在「API 设置」配置后重试。")
    return settings