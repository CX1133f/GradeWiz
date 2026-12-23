"""作业批改：作业 CRUD、答卷上传与页图、题目清单（含切块坐标）、成绩导出与学情分析。"""

from pathlib import Path

from fastapi import APIRouter, Depends, File, HTTPException, Response, UploadFile
from sqlalchemy.orm import Session

from .. import models, schemas
from ..ai import processor
from ..ai.consensus import question_sort_key
from ..db import get_db
from ..services import exporting, files, scorebook, students
from .deps import current_user, owned_assignment, owned_class, owned_exam, owned_file, require_api_key

router = APIRouter(prefix="/api/v1/assignments", tags=["作业批改"])


def _row(db: Session, assignment: models.Assignment) -> dict:
    tasks = db.query(models.GradingTask).filter_by(assignment_id=assignment.id).all()
    return {
        "id": assignment.id, "title": assignment.title, "subject": assignment.subject,
        "class_id": assignment.class_id, "exam_id": assignment.exam_id, "type": assignment.assignment_type,
        "grading_mode": assignment.grading_mode, "status": assignment.status,
        "total_score": assignment.total_score, "grading_criteria": assignment.grading_criteria,
        "ocr_enabled": bool(assignment.ocr_enabled), "file_count": len(assignment.files),
        "question_count": len(assignment.questions),
        "task_count": len(tasks), "confirmed_count": sum(1 for t in tasks if t.confirmed),
        "created_at": assignment.created_at.isoformat(),
    }


@router.get("")
def list_assignments(exam_id: int | None = None, class_id: int | None = None, homework_only: bool = False,
                     db: Session = Depends(get_db), user=Depends(current_user)):
    query = db.query(models.Assignment).filter_by(teacher_id=user.id)
    if exam_id:
        query = query.filter(models.Assignment.exam_id == exam_id)
    if class_id:
        query = query.filter(models.Assignment.class_id == class_id)
    if homework_only:
        query = query.filter(models.Assignment.exam_id.is_(None))
    return [_row(db, a) for a in query.order_by(models.Assignment.id.desc()).all()]


@router.post("")
def create_assignment(data: schemas.AssignmentIn, db: Session = Depends(get_db), user=Depends(current_user)):
    if data.class_id is not None:
        owned_class(db, data.class_id, user.id)
    if data.exam_id is not None:
        owned_exam(db, data.exam_id, user.id)
    row = models.Assignment(teacher_id=user.id, **data.model_dump())
    db.add(row); db.commit(); db.refresh(row)
    return _row(db, row)


@router.put("/{assignment_id}")
def update_assignment(assignment_id: int, data: schemas.AssignmentUpdateIn, db: Session = Depends(get_db), user=Depends(current_user)):
    row = owned_assignment(db, assignment_id, user.id)
    payload = data.model_dump(exclude_unset=True)
    if payload.get("class_id") is not None:
        owned_class(db, payload["class_id"], user.id)
    if payload.get("exam_id") is not None:
        owned_exam(db, payload["exam_id"], user.id)
    for key, value in payload.items():
        setattr(row, key, value)
    db.commit()
    return _row(db, row)


@router.delete("/{assignment_id}")
def delete_assignment(assignment_id: int, db: Session = Depends(get_db), user=Depends(current_user)):
    row = owned_assignment(db, assignment_id, user.id)
    tasks = db.query(models.GradingTask).filter_by(assignment_id=assignment_id).delete()
    submission_files = db.query(models.SubmissionFile).filter_by(assignment_id=assignment_id).all()
    removed = files.delete_from_disk(submission_files)
    db.query(models.SubmissionFile).filter_by(assignment_id=assignment_id).delete()
    db.query(models.AssignmentQuestion).filter_by(assignment_id=assignment_id).delete()
    db.delete(row); db.commit()
    return {"ok": True, "tasks": tasks, "files": removed}


@router.post("/{assignment_id}/upload")
async def upload_files(assignment_id: int, files_in: list[UploadFile] = File(..., alias="files"),
                       db: Session = Depends(get_db), user=Depends(current_user)):
    assignment = owned_assignment(db, assignment_id, user.id)
    results = []
    for upload in files_in:
        suffix = Path(upload.filename or "").suffix.lower()
        if suffix not in files.ANSWER_SUFFIXES:
            raise HTTPException(400, f"不支持的文件格式：{suffix or '未知'}（支持 JPG / PNG / WEBP / PDF）")
        content = await upload.read()
        if files.too_large(content):
            raise HTTPException(413, f"「{upload.filename}」超过单文件大小限制")
        row = files.save_upload(user.id, assignment_id, upload.filename or "", content, upload.content_type or "")
        db.add(row); db.flush()
        task = models.GradingTask(teacher_id=user.id, assignment_id=assignment_id, file_id=row.id,
                                  status="queued", max_score=assignment.total_score)
        db.add(task); db.flush()
        students.bind_on_upload(db, task, assignment, row.original_name)
        results.append({"file_id": row.id, "task_id": task.id, "filename": row.original_name,
                        "status": task.status, "student_id": task.student_id, "page_count": row.page_count})
    assignment.status = "processing"
    db.commit()
    return {"uploaded": len(results), "items": results, "notice": "答卷已接收，可在「批阅任务」启动批阅。"}


@router.get("/{assignment_id}/files")
def list_files(assignment_id: int, db: Session = Depends(get_db), user=Depends(current_user)):
    owned_assignment(db, assignment_id, user.id)
    tasks = {t.file_id: t for t in db.query(models.GradingTask).filter_by(assignment_id=assignment_id, teacher_id=user.id)}
    rows = db.query(models.SubmissionFile).filter_by(assignment_id=assignment_id, teacher_id=user.id).order_by(models.SubmissionFile.id).all()
    out = []
    for f in rows:
        task = tasks.get(f.id)
        student = db.get(models.Student, task.student_id) if task and task.student_id else None
        out.append({
            "id": f.id, "original_name": f.original_name, "size": f.size, "page_count": f.page_count,
            "created_at": f.created_at.isoformat(),
            "task_id": task.id if task else None, "task_status": task.status if task else None,
            "progress": task.progress if task else 0, "confirmed": bool(task.confirmed) if task else False,
            "student_id": student.id if student else None, "student_name": student.name if student else "",
        })
    return out


@router.delete("/{assignment_id}/files/{file_id}")
def delete_file(assignment_id: int, file_id: int, db: Session = Depends(get_db), user=Depends(current_user)):
    owned_assignment(db, assignment_id, user.id)
    row = owned_file(db, assignment_id, file_id, user.id)
    tasks = db.query(models.GradingTask).filter_by(file_id=file_id, assignment_id=assignment_id).delete()
    files.delete_from_disk([row])
    db.delete(row); db.commit()
    return {"ok": True, "tasks": tasks}


@router.get("/{assignment_id}/files/{file_id}/pages")
def file_pages(assignment_id: int, file_id: int, db: Session = Depends(get_db), user=Depends(current_user)):
    owned_assignment(db, assignment_id, user.id)
    row = owned_file(db, assignment_id, file_id, user.id)
    try:
        pages = files.render_page_list(db, row, assignment_id)
    except FileNotFoundError as exc:
        raise HTTPException(404, str(exc))
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(400, f"页面读取失败：{type(exc).__name__}")
    return {"pages": pages, "original_name": row.original_name}


@router.get("/{assignment_id}/files/{file_id}/pages/{page}")
def file_page_image(assignment_id: int, file_id: int, page: int, db: Session = Depends(get_db), user=Depends(current_user)):
    owned_assignment(db, assignment_id, user.id)
    row = owned_file(db, assignment_id, file_id, user.id)
    try:
        data = files.read_page(db, row, page)
    except FileNotFoundError as exc:
        raise HTTPException(404, str(exc))
    except IndexError as exc:
        raise HTTPException(404, str(exc))
    return Response(content=data, media_type="image/png", headers={"Cache-Control": "private, max-age=3600"})


def _sample(db: Session, assignment_id: int, teacher_id: int, file_id: int | None) -> models.SubmissionFile:
    query = db.query(models.SubmissionFile).filter_by(assignment_id=assignment_id, teacher_id=teacher_id)
    if file_id:
        row = query.filter_by(id=file_id).first()
        if not row:
            raise HTTPException(404, "文件不存在")
        return row
    row = query.order_by(models.SubmissionFile.id).first()
    if not row:
        raise HTTPException(400, "请先上传至少一份答卷作为样卷")
    return row


def _sorted_questions(assignment: models.Assignment) -> list[models.AssignmentQuestion]:
    return sorted(assignment.questions, key=lambda q: (q.sort_order, question_sort_key(q.question_no)))


@router.get("/{assignment_id}/questions")
def get_questions(assignment_id: int, file_id: int | None = None, db: Session = Depends(get_db), user=Depends(current_user)):
    assignment = owned_assignment(db, assignment_id, user.id)
    all_files = db.query(models.SubmissionFile).filter_by(assignment_id=assignment_id, teacher_id=user.id).order_by(models.SubmissionFile.id).all()
    sample = None
    if file_id:
        sample = next((f for f in all_files if f.id == file_id), None)
        if not sample:
            raise HTTPException(404, "文件不存在")
    elif all_files:
        sample = all_files[0]
    return {
        "grading_mode": assignment.grading_mode, "total_score": assignment.total_score,
        "questions": [q.as_dict() for q in _sorted_questions(assignment)],
        "sample": {"file_id": sample.id, "original_name": sample.original_name, "page_count": sample.page_count} if sample else None,
        "file_count": len(all_files),
    }


@router.put("/{assignment_id}/questions")
def save_questions(assignment_id: int, data: schemas.QuestionsIn, db: Session = Depends(get_db), user=Depends(current_user)):
    assignment = owned_assignment(db, assignment_id, user.id)
    seen: set[str] = set()
    for q in data.questions:
        no = q.question_no.strip()
        if no in seen:
            raise HTTPException(400, f"题号「{no}」重复，请改为不同题号（小问可写 12(1)、12(2)）")
        seen.add(no)
    mode = data.grading_mode or assignment.grading_mode
    if mode == "region":
        missing = [q.question_no for q in data.questions if not (q.page_index >= 1 and q.w > 0 and q.h > 0)]
        if missing:
            raise HTTPException(400, f"切块批改需要每题坐标，以下题目未框定：{'、'.join(missing)}")
        if not any(q.max_score > 0 for q in data.questions):
            raise HTTPException(400, "切块批改请至少为一道题设置分值")
    db.query(models.AssignmentQuestion).filter_by(assignment_id=assignment_id).delete()
    for order, q in enumerate(data.questions):
        db.add(models.AssignmentQuestion(teacher_id=user.id, assignment_id=assignment_id, sort_order=order,
                                         **q.model_dump()))
    assignment.grading_mode = mode
    if mode == "region":
        defined = sum(q.max_score for q in data.questions)
        if defined > 0 and abs(defined - assignment.total_score) > 0.01:
            assignment.total_score = round(defined, 2)
    db.commit()
    return {"ok": True, "count": len(data.questions), "grading_mode": mode, "total_score": assignment.total_score,
            "message": f"已保存 {len(data.questions)} 道题目"}


@router.delete("/{assignment_id}/questions")
def clear_questions(assignment_id: int, db: Session = Depends(get_db), user=Depends(current_user)):
    assignment = owned_assignment(db, assignment_id, user.id)
    db.query(models.AssignmentQuestion).filter_by(assignment_id=assignment_id).delete()
    if assignment.grading_mode == "region":
        assignment.grading_mode = "whole"
    db.commit()
    return {"ok": True, "grading_mode": assignment.grading_mode, "message": "题目清单已清空"}


@router.post("/{assignment_id}/questions/extract")
def extract_questions(assignment_id: int, data: dict, db: Session = Depends(get_db), user=Depends(current_user)):
    """AI 从样卷提取题目（题干/题型/分值/知识点/坐标），返回建议清单供教师核对后保存。"""
    assignment = owned_assignment(db, assignment_id, user.id)
    settings = require_api_key(db, "提取题目")
    sample = _sample(db, assignment_id, user.id, (data or {}).get("file_id"))
    path = files.file_path(sample.stored_name)
    if not path.is_file():
        raise HTTPException(404, "服务器上找不到样卷文件")
    try:
        questions = processor.extract_questions(path, assignment.subject, settings=settings)
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(502, f"AI 提取题目失败：{type(exc).__name__}: {str(exc)[:200]}")
    if not questions:
        raise HTTPException(502, "AI 未能识别出题目，请改用手动添加或换一张更清晰的样卷")
    message = f"AI 提取出 {len(questions)} 道题目，请核对后保存"
    if assignment.grading_mode != "smart":
        if any(q["max_score"] > 0 for q in questions):
            share = round(assignment.total_score / len(questions), 1)
            for q in questions:
                q["max_score"] = q["max_score"] or share
        else:
            # 卷面没有印刷分值：不编造分值，改走智能批阅（只判对/部分/错，不打分）
            assignment.grading_mode = "smart"
            if assignment.exam_id:
                exam = db.get(models.Exam, assignment.exam_id)
                if exam:
                    exam.grading_mode = "smart"
            db.commit()
            message += "；未在卷面识别到分值，已自动切换为智能批阅（按对/部分/错判定，不打分）"
    return {"questions": questions, "file_id": sample.id, "grading_mode": assignment.grading_mode, "message": message}


@router.get("/{assignment_id}/export")
def export_scores(assignment_id: int, db: Session = Depends(get_db), user=Depends(current_user)):
    assignment = owned_assignment(db, assignment_id, user.id)
    tasks = db.query(models.GradingTask).filter_by(assignment_id=assignment_id, teacher_id=user.id).order_by(models.GradingTask.id).all()
    if not tasks:
        raise HTTPException(400, "该作业还没有批改数据，无法导出")
    records = scorebook.task_records(db, tasks)
    return exporting.scores_csv(assignment.title, records, f"assignment-{assignment_id}")


@router.get("/{assignment_id}/analysis")
def assignment_analysis(assignment_id: int, db: Session = Depends(get_db), user=Depends(current_user)):
    """单份作业的多维分析：逐题平均分、知识点掌握、学生画像与教学意见。"""
    assignment = owned_assignment(db, assignment_id, user.id)
    tasks = db.query(models.GradingTask).filter_by(assignment_id=assignment_id, teacher_id=user.id).order_by(models.GradingTask.id).all()
    records = scorebook.task_records(db, tasks)
    defs = {q.question_no: q.as_dict() for q in _sorted_questions(assignment)}
    analysis = scorebook.build_analysis(records, defs, f"作业《{assignment.title}》")
    question_nos, rows = scorebook.score_rows(records)
    analysis["assignment"] = _row(db, assignment)
    analysis["question_nos"] = question_nos
    analysis["score_rows"] = rows
    analysis["radar"] = scorebook.radar_points(analysis["knowledge"])
    return analysis