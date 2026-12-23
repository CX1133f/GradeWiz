"""批阅任务：列表 / 详情 / 实时进度 / 运行 / 取消 / 复核确认 / 批量。"""

import json

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from .. import app_settings, models, schemas
from ..ai.consensus import VERDICT_CREDIT, VERDICT_LABELS
from ..db import get_db
from ..services import files, grading_runner, scorebook
from .deps import current_user, owned_assignment, owned_task, require_api_key

router = APIRouter(prefix="/api/v1/grading", tags=["批阅任务"])


def _task_brief(task: models.GradingTask, assignments: dict[int, models.Assignment],
                students: dict[int, models.Student], submissions: dict[int, models.SubmissionFile]) -> dict:
    result = scorebook.parse_result(task)
    items = [i for i in (result.get("items") or []) if isinstance(i, dict)]
    assignment = assignments.get(task.assignment_id)
    student = students.get(task.student_id) if task.student_id else None
    submission = submissions.get(task.file_id) if task.file_id else None
    verdicts = {v: 0 for v in VERDICT_CREDIT}
    for item in items:
        verdicts[scorebook.item_verdict(item)] += 1
    judged = verdicts["correct"] + verdicts["partial"] + verdicts["wrong"]
    rates = [r for r in (scorebook.item_rate(i) for i in items) if r is not None]
    return {
        "id": task.id, "assignment_id": task.assignment_id, "file_id": task.file_id,
        "assignment_title": assignment.title if assignment else f"作业 #{task.assignment_id}",
        "grading_mode": (assignment.grading_mode if assignment else result.get("grading_mode")) or "whole",
        "subject": assignment.subject if assignment else result.get("subject", ""),
        "class_id": assignment.class_id if assignment else None,
        "exam_id": assignment.exam_id if assignment else None,
        "student_id": task.student_id, "student_name": student.name if student else (result.get("student_name") or ""),
        "student_no": student.student_no if student else (result.get("student_no") or ""),
        "file_name": submission.original_name if submission else "",
        "page_count": submission.page_count if submission else 1,
        "status": task.status, "progress": task.progress, "stage": task.stage,
        "score": task.score, "max_score": task.max_score,
        "ai_score": result.get("score"),
        "accuracy": result.get("accuracy") if result.get("accuracy") is not None else (round(verdicts["correct"] / judged * 100, 1) if judged else None),
        "mastery": round(sum(rates) / len(rates) * 100, 1) if rates else None,
        "verdicts": verdicts, "item_count": len(items),
        "consensus": result.get("consensus") or {},
        "needs_manual": bool(result.get("needs_manual")),
        "anomaly_count": sum(1 for i in items if scorebook.item_pending_manual(i)),
        "low_confidence": sum(1 for i in items if i.get("confidence") == "low"),
        "confirmed": bool(task.confirmed), "teacher_comment": task.teacher_comment,
        "error": task.error or result.get("error") or "",
        "created_at": task.created_at.isoformat() if task.created_at else "",
        "finished_at": task.finished_at.isoformat() if task.finished_at else None,
    }


def _maps(db: Session, tasks: list[models.GradingTask], teacher_id: int) -> tuple[dict, dict, dict]:
    assignments = {a.id: a for a in db.query(models.Assignment).filter_by(teacher_id=teacher_id)}
    student_ids = [t.student_id for t in tasks if t.student_id]
    file_ids = [t.file_id for t in tasks if t.file_id]
    students = {s.id: s for s in db.query(models.Student).filter(models.Student.id.in_(student_ids or [-1]))}
    submissions = {f.id: f for f in db.query(models.SubmissionFile).filter(models.SubmissionFile.id.in_(file_ids or [-1]))}
    return assignments, students, submissions


@router.get("/config")
def grading_config(db: Session = Depends(get_db), user=Depends(current_user)):
    s = app_settings.get_ai_settings(db)
    models_out = []
    for n, role in ((1, "初评"), (2, "初评"), (3, "仲裁")):
        base, key, model, provider = app_settings.model_endpoint(s, n)
        models_out.append({"role": f"model{n}", "label": role, "model": model, "base_url": base,
                           "provider": provider, "configured": bool(key and base),
                           "vision": app_settings.model_supports_vision(s, n)})
    return {
        "models": models_out,
        "dispute_percent": s["dispute_percent"], "max_diff": s["max_diff"],
        "ocr_provider": s["ocr_provider"], "ocr_model": s.get("ocr_model"),
        "rule": "模型1、2 并行初评；分差 > min(max_diff, 该题满分 × dispute_percent%) 时由模型3仲裁；仍不一致则标记异常并转人工。",
        "smart_rule": "智能批阅：模型1、2 各自独立解题并给出判定与知识点；判定一致即采纳，不一致由模型3同样独立解题后比对仲裁；三模型互不一致标记异常，交教师人工判定。",
    }


@router.get("/tasks")
def list_tasks(assignment_id: int | None = None, exam_id: int | None = None, class_id: int | None = None,
               status: str | None = None, limit: int = 200,
               db: Session = Depends(get_db), user=Depends(current_user)):
    from .deps import tasks_of

    tasks = tasks_of(db, user.id, assignment_id=assignment_id, exam_id=exam_id, class_id=class_id)
    tasks = list(reversed(tasks))[:max(1, min(500, limit))]
    assignments, students, submissions = _maps(db, tasks, user.id)
    rows = [_task_brief(t, assignments, students, submissions) for t in tasks]
    if status == "pending":
        rows = [r for r in rows if not r["confirmed"] and r["item_count"]]
    elif status == "anomaly":
        rows = [r for r in rows if r["anomaly_count"] and not r["confirmed"]]
    elif status == "confirmed":
        rows = [r for r in rows if r["confirmed"]]
    elif status == "queued":
        rows = [r for r in rows if r["status"] in ("queued", "failed")]
    elif status == "processing":
        rows = [r for r in rows if r["status"] == "processing"]
    return rows


@router.get("/tasks/{task_id}")
def task_detail(task_id: int, db: Session = Depends(get_db), user=Depends(current_user)):
    task = owned_task(db, task_id, user.id)
    assignment = owned_assignment(db, task.assignment_id, user.id)
    brief = _task_brief(task, {assignment.id: assignment}, *_maps(db, [task], user.id)[1:])
    result = scorebook.parse_result(task)
    submission = db.get(models.SubmissionFile, task.file_id) if task.file_id else None
    pages = []
    if submission:
        try:
            pages = files.render_page_list(db, submission, assignment.id)
        except Exception:  # noqa: BLE001 - 页图失败不影响复核
            pages = []
    return {
        **brief,
        "result": result,
        "assignment": {"id": assignment.id, "title": assignment.title, "subject": assignment.subject,
                       "grading_mode": assignment.grading_mode, "total_score": assignment.total_score,
                       "class_id": assignment.class_id, "exam_id": assignment.exam_id},
        "questions": [q.as_dict() for q in sorted(assignment.questions, key=lambda q: q.sort_order)],
        "pages": pages,
        "progress_detail": _progress_detail(task),
        "roster": [{"id": s.id, "name": s.name, "student_no": s.student_no}
                   for s in db.query(models.Student).filter_by(class_id=assignment.class_id, teacher_id=user.id).order_by(models.Student.student_no)]
        if assignment.class_id else [],
    }


def _progress_detail(task: models.GradingTask) -> dict:
    try:
        detail = json.loads(task.stages_json or "{}")
    except (TypeError, ValueError):
        detail = {}
    if not isinstance(detail, dict):
        detail = {}
    return {"percent": task.progress, "stage": task.stage, **detail}


@router.get("/tasks/{task_id}/progress")
def task_progress(task_id: int, db: Session = Depends(get_db), user=Depends(current_user)):
    task = owned_task(db, task_id, user.id)
    return {"id": task.id, "status": task.status, "confirmed": bool(task.confirmed),
            "error": task.error, **_progress_detail(task)}


@router.post("/tasks/{task_id}/run")
def run_task(task_id: int, db: Session = Depends(get_db), user=Depends(current_user)):
    """启动单份批阅（后台执行，进度通过 /progress 轮询）。"""
    task = owned_task(db, task_id, user.id)
    assignment = owned_assignment(db, task.assignment_id, user.id)
    require_api_key(db, "运行批阅")
    if task.status == "processing" or grading_runner.is_running(task_id):
        raise HTTPException(409, "该任务正在批阅中，请稍候" if task.status == "processing" else "上一次批阅正在收尾，请稍候再启动")
    if grading_runner.batch_running(user.id):
        raise HTTPException(409, "批量批阅正在进行，请等待完成或先停止批量")
    if not task.file_id:
        raise HTTPException(400, "该任务没有关联答卷文件，请重新上传")
    submission = db.get(models.SubmissionFile, task.file_id)
    if not submission or not files.file_path(submission.stored_name).is_file():
        raise HTTPException(404, "服务器上找不到答卷文件")
    questions = list(assignment.questions)
    if assignment.grading_mode == "region" and not any(q.located for q in questions):
        raise HTTPException(400, "切块批改需要先框定题目坐标，请在「切块配置」中完成后再运行")
    try:
        task.status = "processing"; task.progress = 3; task.stage = "pages"; task.error = ""
        db.commit()
        grading_runner.start_task(task_id, user.id)
    except RuntimeError as exc:
        raise HTTPException(409, str(exc))
    return {"id": task.id, "status": task.status, "message": "批阅已启动，可实时查看三模型评分进度"}


@router.post("/tasks/{task_id}/cancel")
def cancel_task(task_id: int, db: Session = Depends(get_db), user=Depends(current_user)):
    task = owned_task(db, task_id, user.id)
    if task.status != "processing":
        raise HTTPException(400, "该任务当前不在批阅中")
    if grading_runner.cancel_task(task_id):
        return {"ok": True, "message": "已取消，任务将在 1 秒内停止"}
    task.status = "queued"; task.progress = 0; task.stage = ""; task.stages_json = "[]"
    db.commit()
    return {"ok": True, "message": "任务已重置为待批阅"}


@router.delete("/tasks/{task_id}")
def delete_task(task_id: int, db: Session = Depends(get_db), user=Depends(current_user)):
    task = owned_task(db, task_id, user.id)
    if task.status == "processing":
        raise HTTPException(409, "任务正在批阅中，请先取消后再删除")
    db.delete(task); db.commit()
    return {"ok": True}


@router.put("/tasks/{task_id}/student")
def bind_student(task_id: int, data: schemas.TaskStudentIn, db: Session = Depends(get_db), user=Depends(current_user)):
    """把批阅结果绑定到学生档案（自动匹配失败时教师手动指定）。"""
    task = owned_task(db, task_id, user.id)
    if data.student_id is None:
        task.student_id = None
        db.commit()
        return {"ok": True, "student_id": None}
    student = db.query(models.Student).filter_by(id=data.student_id, teacher_id=user.id).first()
    if not student:
        raise HTTPException(404, "学生不存在")
    task.student_id = student.id
    db.commit()
    return {"ok": True, "student_id": student.id, "student_name": student.name}


@router.post("/tasks/{task_id}/review")
def review_task(task_id: int, data: schemas.ReviewIn, db: Session = Depends(get_db), user=Depends(current_user)):
    """教师逐题复核：写入教师分 / 教师判定，确认后成绩生效。"""
    task = owned_task(db, task_id, user.id)
    assignment = owned_assignment(db, task.assignment_id, user.id)
    smart = assignment.grading_mode == "smart"
    result = scorebook.parse_result(task)
    items = [i for i in (result.get("items") or []) if isinstance(i, dict)]
    by_no = {str(i.get("question_no")): i for i in items}

    for reviewed in data.items:
        item = by_no.get(str(reviewed.question_no))
        if item is None:
            raise HTTPException(400, f"题目 {reviewed.question_no} 不存在")
        if reviewed.verdict is not None:
            item["teacher_verdict"] = reviewed.verdict
            item["correctness"] = VERDICT_LABELS[reviewed.verdict]
        if reviewed.score is not None and not smart:
            item_max = float(item.get("max_score") or 0)
            if reviewed.score > item_max + 1e-9:
                raise HTTPException(400, f"第 {reviewed.question_no} 题得分不能超过 {item_max:g}")
            item["teacher_score"] = round(reviewed.score, 2)
        item["teacher_reviewed"] = True

    if data.confirm:
        unresolved = []
        for item in items:
            if not item.get("needs_manual"):
                continue
            resolved = item.get("teacher_verdict") is not None if smart else scorebook.item_score(item) is not None
            if not resolved:
                unresolved.append(str(item.get("question_no")))
        if unresolved:
            verb = "判定" if smart else "评分"
            raise HTTPException(400, f"以下异常题必须由教师手动{verb}后才能确认：{'、'.join(unresolved)}")

    total = None
    if not smart:
        scored = [scorebook.item_score(i) for i in items]
        scored = [s for s in scored if s is not None]
        if scored:
            total = round(sum(scored), 2)
        elif data.score is not None:
            total = round(data.score, 2)
        if total is not None and total > task.max_score + 1e-9:
            raise HTTPException(400, f"得分不能超过满分 {task.max_score:g}")
        result["score"] = total

    verdicts = {v: 0 for v in VERDICT_CREDIT}
    for item in items:
        verdicts[scorebook.item_verdict(item)] += 1
    judged = verdicts["correct"] + verdicts["partial"] + verdicts["wrong"]
    result["verdict_counts"] = verdicts
    result["accuracy"] = round(verdicts["correct"] / judged * 100, 1) if judged else None
    result["mastery"] = round((verdicts["correct"] + 0.5 * verdicts["partial"]) / judged * 100, 1) if judged else None
    result["items"] = items
    result["teacher_reviewed"] = True
    result["needs_manual"] = any(i.get("needs_manual") and not i.get("teacher_reviewed") for i in items)

    task.result_json = json.dumps(result, ensure_ascii=False)
    task.score = total
    task.teacher_comment = data.teacher_comment
    task.confirmed = data.confirm
    task.status = "completed" if data.confirm else "needs_review"
    db.commit()
    return {"id": task.id, "score": task.score, "status": task.status, "confirmed": task.confirmed,
            "accuracy": result["accuracy"], "mastery": result["mastery"], "verdicts": verdicts}


@router.post("/tasks/run-batch")
def run_batch(data: schemas.BatchIn, db: Session = Depends(get_db), user=Depends(current_user)):
    """批量批阅：按作业 / 考试 / 指定任务，后台逐份执行。"""
    from .deps import tasks_of

    require_api_key(db, "批量批阅")
    if grading_runner.batch_running(user.id):
        raise HTTPException(409, "批量批阅正在进行，请等待完成")
    query = tasks_of(db, user.id, assignment_id=data.assignment_id, exam_id=data.exam_id)
    if data.exam_id and not query:
        raise HTTPException(400, "该考试还没有收卷答卷，请先在「试卷批改」上传答卷")
    if data.task_ids:
        wanted = {int(x) for x in data.task_ids}
        rows = [t for t in query if t.id in wanted]
    else:
        rows = [t for t in query if t.status in ("queued", "failed")]
    rows = [t for t in rows if t.status != "processing" and t.file_id]
    if not rows:
        raise HTTPException(400, "没有待批阅的答卷（已有结果的任务可在任务详情中重跑）")
    ids = [t.id for t in rows]
    for task in rows:
        task.status = "processing"; task.progress = 0; task.stage = ""; task.error = ""
    db.commit()
    state = grading_runner.start_batch(user.id, ids)
    return {"started": True, "total": len(ids), "task_ids": ids, "state": state,
            "message": f"已开始批量批阅 {len(ids)} 份答卷"}


@router.post("/batch/stop")
def stop_batch(user=Depends(current_user)):
    if not grading_runner.stop_batch(user.id):
        raise HTTPException(400, "当前没有进行中的批量批阅")
    return {"ok": True, "message": "已发送停止指令，正在批阅的当前份会在下一个进度节点中止"}


@router.get("/batch/status")
def batch_status(user=Depends(current_user)):
    return grading_runner.batch_state(user.id)