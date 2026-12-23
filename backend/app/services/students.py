"""批改任务与学生档案的匹配：AI 识别信息 / 文件名 → 班级学生。"""

import re

from sqlalchemy.orm import Session

from .. import models


def _norm(value: str | None) -> str:
    return re.sub(r"\s+", "", str(value or "")).strip().lower()


def roster(db: Session, teacher_id: int, class_id: int | None) -> list[models.Student]:
    query = db.query(models.Student).filter_by(teacher_id=teacher_id)
    if class_id:
        query = query.filter_by(class_id=class_id)
    return query.all()


def match_student(db: Session, teacher_id: int, class_id: int | None, *,
                  name: str = "", student_no: str = "", filename: str = "") -> models.Student | None:
    """按学号 → 姓名 → 文件名匹配；命中多人时不猜，返回 None 交教师手动绑定。"""
    students = roster(db, teacher_id, class_id)
    if not students:
        return None
    no, nm = _norm(student_no), _norm(name)
    if no:
        hits = [s for s in students if _norm(s.student_no) == no]
        if len(hits) == 1:
            return hits[0]
    if nm:
        hits = [s for s in students if _norm(s.name) == nm]
        if len(hits) == 1:
            return hits[0]
    stem = _norm(re.sub(r"\.[^.]+$", "", filename or ""))
    if stem:
        hits = [s for s in students if (_norm(s.student_no) and _norm(s.student_no) in stem) or (_norm(s.name) and _norm(s.name) in stem)]
        if len(hits) == 1:
            return hits[0]
    return None


def bind_from_result(db: Session, task: models.GradingTask, result: dict, filename: str = "") -> models.Student | None:
    """批改完成后尝试绑定学生；已手动绑定的不覆盖。"""
    if task.student_id:
        return db.get(models.Student, task.student_id)
    assignment = db.get(models.Assignment, task.assignment_id)
    student = match_student(
        db, task.teacher_id, assignment.class_id if assignment else None,
        name=result.get("student_name") or "", student_no=result.get("student_no") or "", filename=filename,
    )
    if student:
        task.student_id = student.id
    return student


def bind_on_upload(db: Session, task: models.GradingTask, assignment: models.Assignment, filename: str) -> None:
    student = match_student(db, task.teacher_id, assignment.class_id, filename=filename)
    if student:
        task.student_id = student.id