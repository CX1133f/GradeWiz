"""批阅执行器：后台线程运行、阶段进度上报、随时取消、批量排队。

进度以「阶段 + 三模型通道 + 当前题号 + 已完成的逐题判定」的形式写入任务行，
前端轮询即可看到实时批阅——切块 / 智能模式每完成一题就输出该题结果，无需等整份批完。
"""

import json
import threading
import time
from datetime import datetime

from .. import app_settings, models
from ..ai import clients, processor
from ..db import SessionLocal
from . import files, students

STAGE_LABELS = {
    "pages": "读取答卷",
    "identity": "识别考生",
    "extract": "提取题目",
    "ocr": "文字识别",
    "initial": "三模型并行评分",
    "arbitrate": "分歧仲裁",
    "merge": "合并共识",
    "questions": "逐题批阅",
    "done": "批阅完成",
}

_lock = threading.Lock()
_runs: dict[int, dict] = {}
_batch: dict[int, dict] = {}
_batch_cancel: dict[int, threading.Event] = {}


class Cancelled(Exception):
    pass


def recover_stale() -> int:
    """服务重启后内存中没有批阅线程，把 DB 里残留的 processing 任务重置为待批阅，避免永久卡死。"""
    with SessionLocal() as db:
        stale = db.query(models.GradingTask).filter_by(status="processing").all()
        for task in stale:
            task.status = "queued"
            task.progress = 0
            task.stage = ""
            task.stages_json = "{}"
            task.error = "服务重启导致批阅中断，请重新启动批阅"
        if stale:
            db.commit()
        return len(stale)


def _new_state(cancel: threading.Event) -> dict:
    return {"cancel": cancel, "percent": 0, "stage": "", "stages": [], "models": {}, "question": None,
            "last_write": 0.0, "lock": threading.Lock(), "items": []}


def _touch_stage(state: dict, key: str, detail: dict) -> None:
    for stage in state["stages"]:
        if stage["key"] == key:
            stage["status"] = "done" if key == "done" else "running"
            stage["detail"] = {**stage.get("detail", {}), **detail}
            stage["at"] = datetime.utcnow().isoformat(timespec="seconds")
            return
    for stage in state["stages"]:
        if stage["status"] == "running":
            stage["status"] = "done"
    state["stages"].append({
        "key": key, "label": STAGE_LABELS.get(key, key), "status": "running",
        "detail": detail, "at": datetime.utcnow().isoformat(timespec="seconds"),
    })


def _flush_locked(task_id: int, state: dict) -> None:
    """在持有 state['lock'] 的前提下序列化并写库，保证「改状态→序列化→落库」原子，
    避免并发的 report / publish_items 因锁外写库乱序而互相覆盖。"""
    payload = json.dumps(progress_payload(state), ensure_ascii=False)
    try:
        with SessionLocal() as db:
            task = db.get(models.GradingTask, task_id)
            if task and task.status == "processing":
                task.progress = state["percent"]
                task.stage = state["stage"]
                task.stages_json = payload
                db.commit()
    except Exception:  # noqa: BLE001 - 进度写入失败不应中断批阅
        pass


def _reporter(task_id: int, state: dict):
    # 三模型并行 + 逐题并行后，report 会被多个工作线程并发调用，共享状态需加锁
    report_lock = state.get("lock") or threading.Lock()

    def report(percent: int, stage: str | None = None, detail: dict | None = None) -> None:
        if state["cancel"].is_set():
            raise processor.GradingCancelled("批阅已由教师取消")
        detail = dict(detail or {})
        with report_lock:
            force = False
            if percent is not None:
                state["percent"] = max(state["percent"], min(100, int(percent)))
            if detail.get("role"):
                role = detail.pop("role")
                lane = {k: v for k, v in detail.items() if k in ("model", "status", "score", "items", "error")}
                state["models"][role] = {**state["models"].get(role, {}), **lane}
                force = True
            if detail.get("question_no") is not None or detail.get("index"):
                index = detail.get("index") or 0
                if state["question"] and state["question"].get("index") != index:
                    state["models"] = {}
                state["question"] = {"index": index, "total": detail.get("total") or 0, "question_no": detail.get("question_no")}
                stage = "questions"
                force = True
            if stage:
                if stage != state["stage"]:
                    force = True
                state["stage"] = stage
                _touch_stage(state, stage, {k: v for k, v in detail.items() if k not in ("index", "total", "question_no")})
            now = time.time()
            if not force and now - state["last_write"] < 0.6 and state["percent"] < 100:
                return
            state["last_write"] = now
            _flush_locked(task_id, state)

    return report


def progress_payload(state: dict) -> dict:
    return {
        "percent": state["percent"], "stage": state["stage"],
        "stage_label": STAGE_LABELS.get(state["stage"], ""),
        "stages": state["stages"], "models": state["models"], "question": state["question"],
        "items": state.get("items", []),
    }


def is_running(task_id: int) -> bool:
    with _lock:
        return task_id in _runs


def batch_state(teacher_id: int) -> dict:
    with _lock:
        state = _batch.get(teacher_id)
    if not state:
        return {"running": False, "total": 0, "done": 0, "graded": 0, "failed": 0, "skipped": 0,
                "cancelled": False, "current_task": None, "errors": [], "percent": 0, "finished_at": None}
    return {**state, "percent": round(state["done"] / state["total"] * 100) if state.get("total") else 0}


def batch_running(teacher_id: int) -> bool:
    with _lock:
        return bool(_batch.get(teacher_id, {}).get("running"))


def _questions(db, assignment) -> list[dict]:
    rows = sorted(assignment.questions, key=lambda q: (q.sort_order, q.page_index, q.question_no))
    return [r.as_dict() for r in rows]


def _save_extracted_questions(db, assignment, questions: list[dict]) -> None:
    db.query(models.AssignmentQuestion).filter_by(assignment_id=assignment.id).delete()
    for order, q in enumerate(questions):
        db.add(models.AssignmentQuestion(
            teacher_id=assignment.teacher_id, assignment_id=assignment.id, sort_order=order,
            question_no=q["question_no"], stem=q.get("stem", ""), question_type=q.get("question_type", "objective"),
            max_score=q.get("max_score", 0), knowledge_point=q.get("knowledge_point", ""),
            reference_answer="", grading_note="", page_index=q.get("page_index", 0),
            x=q.get("x", 0), y=q.get("y", 0), w=q.get("w", 0), h=q.get("h", 0),
        ))
    db.commit()


def _execute(task_id: int, teacher_id: int, cancel: threading.Event) -> str:
    """执行一份批阅，返回最终状态。异常不外抛，批量中单份失败不阻断后续。"""
    state = _new_state(cancel)
    with _lock:
        existing = _runs.get(task_id)
        if existing:
            existing["cancel"] = cancel
            existing["items"] = []
            state = existing
        _runs[task_id] = state
    # report 必须在 state 解析（可能复用 existing）之后再创建，
    # 否则闭包捕获的 state 与 publish_items 用的不是同一对象，重跑时逐题结果会被覆盖丢失。
    report = _reporter(task_id, state)
    status = "failed"
    try:
        with SessionLocal() as db:
            task = db.query(models.GradingTask).filter_by(id=task_id, teacher_id=teacher_id).first()
            if not task:
                return "failed"
            assignment = db.get(models.Assignment, task.assignment_id)
            submission = db.get(models.SubmissionFile, task.file_id) if task.file_id else None
            if not assignment or not submission:
                task.status = "failed"; task.error = "答卷文件缺失"; task.progress = 0
                db.commit()
                return "failed"
            path = files.file_path(submission.stored_name)
            if not path.is_file():
                task.status = "failed"; task.error = "服务器上找不到答卷文件"; task.progress = 0
                db.commit()
                return "failed"
            settings = app_settings.get_ai_settings(db)
            if not assignment.ocr_enabled:
                settings = {**settings, "ocr_provider": "none"}
            mode = assignment.grading_mode or "whole"
            questions = _questions(db, assignment)
            if mode in ("whole", "region") and questions and not any(float(q.get("max_score") or 0) > 0 for q in questions):
                # 题目清单里没有任何分值：无法按分数批阅，自动改走智能批阅（只判对/部分/错）
                mode = "smart"
                assignment.grading_mode = "smart"
                if assignment.exam_id:
                    exam = db.get(models.Exam, assignment.exam_id)
                    if exam:
                        exam.grading_mode = "smart"
                db.commit()
            subject, max_score = assignment.subject, task.max_score
            title, criteria = assignment.title, assignment.grading_criteria or ""
            assignment_id, filename = assignment.id, submission.original_name
            task.status = "processing"; task.progress = 3; task.stage = "pages"
            task.started_at = datetime.utcnow(); task.finished_at = None; task.error = ""
            task.stages_json = json.dumps(progress_payload(state), ensure_ascii=False)
            db.commit()

        # 不因缺少参考答案而整单失败：缺少参考答案 / 评分细则的题目按题标记异常转人工评分
        report(5, "pages")

        def publish_items(new_items: list[dict]) -> None:
            """逐题判定完成即并入进度载荷，前端轮询即可实时看到结果，不必等整份批完。"""
            with state["lock"]:
                merged = {str(i.get("question_no")): i for i in state["items"]}
                for it in new_items:
                    merged[str(it.get("question_no"))] = it
                state["items"] = list(merged.values())
                _flush_locked(task_id, state)

        if mode == "smart":
            # 每份答卷的题目可能不同（学生卷面题干并不通用）：逐份独立提取，
            # 作业级清单只作提取失败时的兜底与界面展示，不再跨卷复用批阅
            report(8, "extract")
            saved_questions = questions
            fresh = processor.extract_questions(path, subject, settings=settings)
            if fresh:
                questions = fresh
                if not saved_questions:
                    with SessionLocal() as db:
                        assignment = db.get(models.Assignment, assignment_id)
                        _save_extracted_questions(db, assignment, questions)
            elif not saved_questions:
                raise RuntimeError("AI 未能从答卷中提取出题目，请在「智能批阅」手动添加题目后重试")
            report(12, "extract", {"count": len(questions)})

        if mode == "region":
            result = processor.grade_regions(path, subject, max_score, questions, criteria=criteria,
                                             on_progress=report, settings=settings, on_items=publish_items,
                                             cancel=cancel)
        elif mode == "smart":
            result = processor.grade_smart(path, subject, questions, on_progress=report, settings=settings,
                                           max_score=max_score, on_items=publish_items, cancel=cancel)
        else:
            result = processor.grade_submission(path, subject, max_score, criteria,
                                                on_progress=report, settings=settings, questions=questions or None,
                                                on_items=publish_items, cancel=cancel)
        result["assignment_title"] = title
        result["questions_defined"] = len(questions)

        with SessionLocal() as db:
            task = db.get(models.GradingTask, task_id)
            task.status = "needs_review"; task.progress = 100; task.stage = "done"
            task.score = None
            task.result_json = json.dumps(result, ensure_ascii=False)
            task.confirmed = False; task.error = ""
            task.finished_at = datetime.utcnow()
            state["percent"] = 100
            state["stage"] = "done"
            _touch_stage(state, "done", {})
            task.stages_json = json.dumps(progress_payload(state), ensure_ascii=False)
            students.bind_from_result(db, task, result, filename)
            db.commit()
        status = "needs_review"
    except (processor.GradingCancelled, Cancelled):
        with SessionLocal() as db:
            task = db.get(models.GradingTask, task_id)
            if task:
                task.status = "queued"; task.progress = 0; task.stage = ""; task.stages_json = "[]"
                db.commit()
        status = "queued"
    except clients.LLMError as exc:
        status = _fail(task_id, f"模型 API 请求失败：{str(exc)[:400]}")
    except Exception as exc:  # noqa: BLE001 - 单份失败不影响批量
        status = _fail(task_id, f"{type(exc).__name__}: {str(exc)[:400]}")
    finally:
        with _lock:
            _runs.pop(task_id, None)
    return status


def _fail(task_id: int, message: str) -> str:
    try:
        with SessionLocal() as db:
            task = db.get(models.GradingTask, task_id)
            if task:
                task.status = "failed"; task.progress = 0; task.stage = ""
                task.error = message; task.finished_at = datetime.utcnow()
                task.result_json = json.dumps({"error": message, "needs_review": True}, ensure_ascii=False)
                db.commit()
    except Exception:  # noqa: BLE001
        pass
    return "failed"


def start_task(task_id: int, teacher_id: int) -> None:
    cancel = threading.Event()
    with _lock:
        if task_id in _runs:
            raise RuntimeError("该任务正在批改中")
        _runs[task_id] = _new_state(cancel)
    threading.Thread(target=_execute, args=(task_id, teacher_id, cancel), daemon=True).start()


def cancel_task(task_id: int) -> bool:
    with _lock:
        state = _runs.get(task_id)
    if state:
        state["cancel"].set()
        return True
    return False


def start_batch(teacher_id: int, task_ids: list[int]) -> dict:
    cancel = threading.Event()
    with _lock:
        if _batch.get(teacher_id, {}).get("running"):
            raise RuntimeError("批量批改正在进行，请等待完成")
        _batch[teacher_id] = {
            "running": True, "total": len(task_ids), "done": 0, "graded": 0, "failed": 0, "skipped": 0,
            "current_task": None, "errors": [], "started_at": time.time(), "finished_at": None, "cancelled": False,
        }
        _batch_cancel[teacher_id] = cancel
    threading.Thread(target=_batch_worker, args=(teacher_id, task_ids, cancel), daemon=True).start()
    return batch_state(teacher_id)


def stop_batch(teacher_id: int) -> bool:
    with _lock:
        event = _batch_cancel.get(teacher_id)
        running = bool(_batch.get(teacher_id, {}).get("running"))
    if not (event and running):
        return False
    event.set()
    return True


def _batch_worker(teacher_id: int, task_ids: list[int], cancel: threading.Event) -> None:
    state = _batch[teacher_id]
    cancelled = False
    for index, task_id in enumerate(task_ids):
        if cancel.is_set():
            cancelled = True
            for pending in task_ids[index:]:
                with SessionLocal() as db:
                    task = db.get(models.GradingTask, pending)
                    if task and task.status == "processing":
                        task.status = "queued"; task.progress = 0; task.stage = ""
                        db.commit()
                state["skipped"] += 1
                state["done"] += 1
            break
        state["current_task"] = task_id
        status = _execute(task_id, teacher_id, cancel)
        if status == "needs_review":
            state["graded"] += 1
        elif status == "queued":
            state["skipped"] += 1
        else:
            state["failed"] += 1
            with SessionLocal() as db:
                task = db.get(models.GradingTask, task_id)
                if task and task.error and len(state["errors"]) < 20:
                    state["errors"].append(f"任务 #{task_id}：{task.error[:160]}")
        state["done"] += 1
    state.update({"running": False, "current_task": None, "cancelled": cancelled, "finished_at": time.time()})
    with _lock:
        _batch_cancel.pop(teacher_id, None)