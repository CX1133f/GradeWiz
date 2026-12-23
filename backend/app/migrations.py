"""启动时的增量迁移：create_all 只建新表，已有表的新增列与历史数据搬迁在这里做。"""

from sqlalchemy import inspect, text

from .db import engine

ADDED_COLUMNS: dict[str, dict[str, str]] = {
    "assignments": {
        "grading_criteria": "TEXT NOT NULL DEFAULT ''",
        "exam_id": "INTEGER",
        "grading_mode": "VARCHAR(20) NOT NULL DEFAULT 'whole'",
        "ocr_enabled": "BOOLEAN NOT NULL DEFAULT 1",
    },
    "exams": {
        "total_score": "FLOAT NOT NULL DEFAULT 100",
        "grading_mode": "VARCHAR(20) NOT NULL DEFAULT 'whole'",
        "grading_criteria": "TEXT NOT NULL DEFAULT ''",
        "ocr_enabled": "BOOLEAN NOT NULL DEFAULT 1",
    },
    "submission_files": {
        "page_count": "INTEGER NOT NULL DEFAULT 1",
    },
    "grading_tasks": {
        "student_id": "INTEGER",
        "stage": "VARCHAR(40) NOT NULL DEFAULT ''",
        "stages_json": "TEXT NOT NULL DEFAULT '[]'",
        "error": "TEXT NOT NULL DEFAULT ''",
        "started_at": "DATETIME",
        "finished_at": "DATETIME",
    },
}


def _add_columns(conn, insp, table: str, columns: dict[str, str]) -> None:
    existing = {c["name"] for c in insp.get_columns(table)}
    for name, ddl in columns.items():
        if name not in existing:
            conn.execute(text(f"ALTER TABLE {table} ADD COLUMN {name} {ddl}"))


def _move_regions_to_questions(conn, insp) -> None:
    """旧切块模板表 question_regions → 统一题目清单表 assignment_questions。"""
    tables = set(insp.get_table_names())
    if "question_regions" not in tables or "assignment_questions" not in tables:
        return
    if conn.execute(text("SELECT COUNT(*) FROM assignment_questions")).scalar():
        return
    conn.execute(text(
        "INSERT INTO assignment_questions "
        "(teacher_id, assignment_id, question_no, stem, question_type, max_score, knowledge_point,"
        " reference_answer, grading_note, page_index, x, y, w, h, sort_order) "
        "SELECT teacher_id, assignment_id, question_no, '', 'objective', max_score, '',"
        " reference_answer, grading_note, page_index, x, y, w, h, sort_order FROM question_regions"
    ))


def _backfill_result_fields(conn, insp) -> None:
    """历史批阅结果只补缺失字段（verdict / question_type），不改动已有内容。"""
    import json

    from .ai.consensus import verdict_from_score, to_float

    if "grading_tasks" not in set(insp.get_table_names()):
        return
    rows = conn.execute(text("SELECT id, result_json FROM grading_tasks")).fetchall()
    for task_id, raw in rows:
        try:
            result = json.loads(raw or "{}")
        except (TypeError, ValueError):
            continue
        items = result.get("items")
        if not isinstance(items, list):
            continue
        changed = False
        for item in items:
            if not isinstance(item, dict):
                continue
            if not item.get("verdict"):
                item["verdict"] = verdict_from_score(
                    to_float(item.get("teacher_score")) if item.get("teacher_score") is not None else to_float(item.get("suggested_score")),
                    to_float(item.get("max_score")) or 0.0,
                    str(item.get("correctness") or ""),
                )
                changed = True
            if not item.get("question_type"):
                item["question_type"] = "objective"
                changed = True
            if not item.get("decision"):
                item["decision"] = "agreement" if item.get("suggested_score") is not None else "anomaly"
                changed = True
            if not item.get("scores"):
                score = to_float(item.get("suggested_score"))
                item["scores"] = {"model1": score, "model2": score, "model3": None}
                changed = True
        if not result.get("consensus"):
            counts = {"agreement": 0, "arbitrated": 0, "anomaly": 0}
            for item in items:
                if isinstance(item, dict) and item.get("decision") in counts:
                    counts[item["decision"]] += 1
            result["consensus"] = counts
            changed = True
        if changed:
            conn.execute(
                text("UPDATE grading_tasks SET result_json = :payload WHERE id = :id"),
                {"payload": json.dumps(result, ensure_ascii=False), "id": task_id},
            )


def run_migrations() -> None:
    insp = inspect(engine)
    tables = set(insp.get_table_names())
    with engine.begin() as conn:
        for table, columns in ADDED_COLUMNS.items():
            if table in tables:
                _add_columns(conn, insp, table, columns)
        _move_regions_to_questions(conn, insp)
        _backfill_result_fields(conn, insp)
        # 服务重启后残留的 processing 任务复位，避免前端一直显示“批改中”
        if "grading_tasks" in tables:
            conn.execute(text(
                "UPDATE grading_tasks SET status='queued', progress=0, stage=''"
                " WHERE status='processing'"
            ))