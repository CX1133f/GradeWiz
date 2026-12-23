"""班级管理：班级 / 学生档案 CRUD，以及每个学生的成绩与知识点掌握。"""

import re

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from .. import models, schemas
from ..db import get_db
from ..services import files, scorebook
from .deps import current_user, owned_class, tasks_of

router = APIRouter(prefix="/api/v1/classes", tags=["班级管理"])


def _class_row(row: models.ClassRoom) -> dict:
    return {"id": row.id, "name": row.name, "grade": row.grade, "subject": row.subject, "student_count": len(row.students)}


def _student_row(row: models.Student) -> dict:
    return {"id": row.id, "name": row.name, "student_no": row.student_no, "class_id": row.class_id}


@router.get("")
def list_classes(db: Session = Depends(get_db), user=Depends(current_user)):
    rows = db.query(models.ClassRoom).filter_by(teacher_id=user.id).order_by(models.ClassRoom.id.desc()).all()
    return [_class_row(x) for x in rows]


@router.post("")
def create_class(data: schemas.ClassIn, db: Session = Depends(get_db), user=Depends(current_user)):
    row = models.ClassRoom(teacher_id=user.id, **data.model_dump())
    db.add(row); db.commit(); db.refresh(row)
    return _class_row(row)


@router.put("/{class_id}")
def update_class(class_id: int, data: schemas.ClassUpdateIn, db: Session = Depends(get_db), user=Depends(current_user)):
    row = owned_class(db, class_id, user.id)
    for key, value in data.model_dump(exclude_unset=True).items():
        if value is not None:
            setattr(row, key, value)
    db.commit()
    return _class_row(row)


@router.delete("/{class_id}")
def delete_class(class_id: int, db: Session = Depends(get_db), user=Depends(current_user)):
    """删除班级：连同学生档案、该班级的作业、答卷文件与批改任务一并清理，不可恢复。"""
    row = owned_class(db, class_id, user.id)
    student_count = len(row.students)
    assignments = db.query(models.Assignment).filter_by(class_id=class_id, teacher_id=user.id).all()
    file_total = task_total = 0
    for assignment in assignments:
        task_total += db.query(models.GradingTask).filter_by(assignment_id=assignment.id).delete()
        submission_files = db.query(models.SubmissionFile).filter_by(assignment_id=assignment.id).all()
        file_total += files.delete_from_disk(submission_files)
        db.query(models.SubmissionFile).filter_by(assignment_id=assignment.id).delete()
        db.query(models.AssignmentQuestion).filter_by(assignment_id=assignment.id).delete()
        db.delete(assignment)
    db.delete(row)
    db.commit()
    return {"ok": True, "students": student_count, "assignments": len(assignments), "files": file_total, "tasks": task_total}


@router.get("/{class_id}/students")
def list_students(class_id: int, db: Session = Depends(get_db), user=Depends(current_user)):
    owned_class(db, class_id, user.id)
    rows = db.query(models.Student).filter_by(class_id=class_id, teacher_id=user.id).order_by(models.Student.student_no, models.Student.id).all()
    return [_student_row(x) for x in rows]


@router.post("/{class_id}/students")
def create_student(class_id: int, data: schemas.StudentIn, db: Session = Depends(get_db), user=Depends(current_user)):
    owned_class(db, class_id, user.id)
    row = models.Student(teacher_id=user.id, class_id=class_id, **data.model_dump())
    db.add(row); db.commit(); db.refresh(row)
    return _student_row(row)


@router.put("/{class_id}/students/{student_id}")
def update_student(class_id: int, student_id: int, data: schemas.StudentIn, db: Session = Depends(get_db), user=Depends(current_user)):
    owned_class(db, class_id, user.id)
    row = db.query(models.Student).filter_by(id=student_id, class_id=class_id, teacher_id=user.id).first()
    if not row:
        raise HTTPException(404, "学生不存在")
    for key, value in data.model_dump().items():
        setattr(row, key, value)
    db.commit()
    return _student_row(row)


@router.delete("/{class_id}/students/{student_id}")
def delete_student(class_id: int, student_id: int, db: Session = Depends(get_db), user=Depends(current_user)):
    owned_class(db, class_id, user.id)
    row = db.query(models.Student).filter_by(id=student_id, class_id=class_id, teacher_id=user.id).first()
    if not row:
        raise HTTPException(404, "学生不存在")
    db.query(models.GradingTask).filter_by(student_id=student_id, teacher_id=user.id).update({"student_id": None})
    db.delete(row); db.commit()
    return {"ok": True}


@router.post("/{class_id}/students/import")
def import_students(class_id: int, data: schemas.StudentImportIn, db: Session = Depends(get_db), user=Depends(current_user)):
    """批量导入：每行一名学生，支持「姓名 学号」或「姓名,学号」。"""
    owned_class(db, class_id, user.id)
    existing = {(s.name, s.student_no) for s in db.query(models.Student).filter_by(class_id=class_id, teacher_id=user.id)}
    created = skipped = invalid = 0
    for raw in data.text.splitlines():
        line = raw.strip().rstrip(",")
        if not line:
            continue
        parts = re.split(r"[,\t，、]+|\s+", line, maxsplit=1)
        name = parts[0].strip()
        no = parts[1].strip() if len(parts) > 1 else ""
        if not name:
            invalid += 1
            continue
        if (name, no) in existing:
            skipped += 1
            continue
        db.add(models.Student(teacher_id=user.id, class_id=class_id, name=name[:80], student_no=no[:60]))
        existing.add((name, no))
        created += 1
    db.commit()
    message = f"导入 {created} 名学生"
    if skipped:
        message += f"，跳过重复 {skipped} 条"
    if invalid:
        message += f"，无法解析 {invalid} 行"
    return {"created": created, "skipped": skipped, "invalid": invalid, "message": message}


@router.get("/{class_id}/overview")
def class_overview(class_id: int, db: Session = Depends(get_db), user=Depends(current_user)):
    """班级学情：每个学生的得分、掌握率、成绩趋势与薄弱知识点。"""
    row = owned_class(db, class_id, user.id)
    tasks = tasks_of(db, user.id, class_id=class_id)
    records = scorebook.task_records(db, tasks)
    points, matrix = scorebook.knowledge_stats(records)
    by_student = {s["student_id"]: s for s in matrix if s["student_id"]}
    assignments = db.query(models.Assignment).filter_by(class_id=class_id, teacher_id=user.id).order_by(models.Assignment.id.desc()).all()
    titles = {a.id: a.title for a in assignments}

    students = []
    for student in sorted(row.students, key=lambda s: (s.student_no or "", s.name)):
        own = [r for r in records if r["student_id"] == student.id]
        entry = by_student.get(student.id) or {}
        rates = [r["score_rate"] if r["score_rate"] is not None else r["mastery"] for r in own]
        rates = [r for r in rates if r is not None]
        trend = [{
            "task_id": r["task_id"], "label": titles.get(r["assignment_id"], f"作业 #{r['assignment_id']}"),
            "rate": r["score_rate"] if r["score_rate"] is not None else r["mastery"],
            "score": r["score"], "max_score": r["max_score"], "confirmed": r["confirmed"],
            "date": r["created_at"][:10],
        } for r in own]
        students.append({
            "id": student.id, "name": student.name, "student_no": student.student_no,
            "task_count": len(own), "confirmed": sum(1 for r in own if r["confirmed"]),
            "average_rate": round(sum(rates) / len(rates), 1) if rates else None,
            "level": scorebook.level_of(round(sum(rates) / len(rates), 1) if rates else None),
            "latest": trend[-1] if trend else None,
            "trend": trend,
            "knowledge": entry.get("knowledge", []),
            "weakest": entry.get("weakest", []),
            "radar": scorebook.radar_points(entry.get("knowledge", [])),
        })

    unbound = [r for r in records if not r["student_id"]]
    return {
        "class": _class_row(row),
        "stats": scorebook.summarize(records),
        "students": students,
        "knowledge": points,
        "radar": scorebook.radar_points(points),
        "assignments": [{"id": a.id, "title": a.title, "subject": a.subject, "type": a.assignment_type,
                         "grading_mode": a.grading_mode, "total_score": a.total_score, "file_count": len(a.files)} for a in assignments],
        "unbound": [{"task_id": r["task_id"], "student_name": r["student_name"], "file_name": r["file_name"],
                     "assignment_id": r["assignment_id"]} for r in unbound],
        "distribution": scorebook.score_distribution(records),
    }


@router.get("/{class_id}/students/{student_id}/profile")
def student_profile(class_id: int, student_id: int, db: Session = Depends(get_db), user=Depends(current_user)):
    """学生画像：知识点雷达 + 历次成绩 + 逐题明细。"""
    owned_class(db, class_id, user.id)
    student = db.query(models.Student).filter_by(id=student_id, class_id=class_id, teacher_id=user.id).first()
    if not student:
        raise HTTPException(404, "学生不存在")
    tasks = db.query(models.GradingTask).filter_by(student_id=student_id, teacher_id=user.id).order_by(models.GradingTask.id).all()
    records = scorebook.task_records(db, tasks)
    points, matrix = scorebook.knowledge_stats(records)
    entry = next((s for s in matrix if s["student_id"] == student_id), {})
    titles = {a.id: a.title for a in db.query(models.Assignment).filter_by(teacher_id=user.id)}
    history = [{
        "task_id": r["task_id"], "assignment_id": r["assignment_id"],
        "title": titles.get(r["assignment_id"], f"作业 #{r['assignment_id']}"),
        "date": r["created_at"][:10], "score": r["score"], "max_score": r["max_score"],
        "rate": r["score_rate"] if r["score_rate"] is not None else r["mastery"],
        "accuracy": r["accuracy"], "confirmed": r["confirmed"], "grading_mode": r["grading_mode"],
        "questions": [{
            "question_no": i.get("question_no"), "score": scorebook.item_score(i),
            "max_score": i.get("max_score"), "verdict": scorebook.item_verdict(i),
            "knowledge_point": i.get("knowledge_point") or scorebook.UNTAGGED,
            "error_type": i.get("error_type") or "",
        } for i in r["items"]],
    } for r in records]
    rates = [h["rate"] for h in history if h["rate"] is not None]
    return {
        "student": _student_row(student),
        "class_name": student.classroom.name if student.classroom else "",
        "stats": {
            "task_count": len(records), "confirmed": sum(1 for r in records if r["confirmed"]),
            "average_rate": round(sum(rates) / len(rates), 1) if rates else None,
            "level": scorebook.level_of(round(sum(rates) / len(rates), 1) if rates else None),
            "anomaly_items": sum(r["anomaly"] for r in records),
        },
        "knowledge": entry.get("knowledge", []),
        "radar": scorebook.radar_points(entry.get("knowledge", [])),
        "weakest": entry.get("weakest", []),
        "class_knowledge": points,
        "history": history,
    }