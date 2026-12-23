from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from .. import models
from ..db import get_db
from ..services import scorebook
from .deps import current_user

router = APIRouter(prefix="/api/v1", tags=["工作台"])


@router.get("/dashboard")
def dashboard(db: Session = Depends(get_db), user=Depends(current_user)):
    tasks = db.query(models.GradingTask).filter_by(teacher_id=user.id).order_by(models.GradingTask.id.desc()).all()
    records = scorebook.task_records(db, tasks)
    stats = scorebook.summarize(records)
    points, _ = scorebook.knowledge_stats(records)
    weak = [p for p in points if p["rate"] is not None and p["rate"] < scorebook.BASIC_RATE][:3]
    return {
        "classes": db.query(models.ClassRoom).filter_by(teacher_id=user.id).count(),
        "students": db.query(models.Student).filter_by(teacher_id=user.id).count(),
        "assignments": db.query(models.Assignment).filter(models.Assignment.teacher_id == user.id,
                                                          models.Assignment.exam_id.is_(None)).count(),
        "exams": db.query(models.Exam).filter_by(teacher_id=user.id).count(),
        "pending_tasks": stats["queued"],
        "processing_tasks": stats["processing"],
        "completed_tasks": stats["confirmed"],
        "awaiting_review": stats["awaiting_review"],
        "anomaly_tasks": stats["anomaly_submissions"],
        "average_rate": stats["average_rate"],
        "mastery": stats["mastery"],
        "weak_points": weak,
    }