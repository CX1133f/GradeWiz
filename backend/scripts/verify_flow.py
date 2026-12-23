"""端到端验证（零额度）：配合 scripts/stub_model_server.py 与一次性数据库跑通全部批阅链路。

用法：
    python scripts/stub_model_server.py            # 端口 8899
    bash scripts/run_scratch.sh                    # 端口 8321（避开本机其他项目的 8000/8010/8020）
    python scripts/verify_flow.py
"""

import json
import os
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import httpx  # noqa: E402

from app.db import SessionLocal  # noqa: E402
from app import models  # noqa: E402
from app.security import hash_password  # noqa: E402
from scripts.demo_sheets import render_sheet  # noqa: E402

APP_PORT = os.environ.get("VERIFY_APP_PORT", "8321")
STUB_PORT = os.environ.get("VERIFY_STUB_PORT", "8899")
BASE = f"http://127.0.0.1:{APP_PORT}/api/v1"
STUB = f"http://127.0.0.1:{STUB_PORT}/v1"
EMAIL, PASSWORD = "verify@gradewiz.local", "Verify@123456"
CHECKS: list[tuple[bool, str]] = []


def check(ok: bool, label: str, extra: str = "") -> None:
    CHECKS.append((bool(ok), label))
    print(f"{'PASS' if ok else 'FAIL'}  {label}{('  ' + extra) if extra else ''}")


def ensure_user() -> None:
    """一次性数据库：确保验证账号存在，并清空其历史数据，使脚本可重复运行。"""
    from app.services import files as file_service

    with SessionLocal() as db:
        user = db.query(models.User).filter_by(email=EMAIL).first()
        if not user:
            user = models.User(email=EMAIL, password_hash=hash_password(PASSWORD), display_name="验证教师")
            db.add(user); db.commit(); db.refresh(user)
        db.query(models.GradingTask).filter_by(teacher_id=user.id).delete()
        submissions = db.query(models.SubmissionFile).filter_by(teacher_id=user.id).all()
        file_service.delete_from_disk(submissions)
        db.query(models.SubmissionFile).filter_by(teacher_id=user.id).delete()
        db.query(models.AssignmentQuestion).filter_by(teacher_id=user.id).delete()
        db.query(models.Assignment).filter_by(teacher_id=user.id).delete()
        db.query(models.Exam).filter_by(teacher_id=user.id).delete()
        db.query(models.Student).filter_by(teacher_id=user.id).delete()
        db.query(models.ClassRoom).filter_by(teacher_id=user.id).delete()
        db.commit()


def sheet_bytes(name: str, no: str, answers: list[str]) -> bytes:
    path = Path(__file__).resolve().parent / "_tmp_sheet.png"
    render_sheet(path, title="验证试卷", student_name=name, student_no=no, questions=[
        {"no": str(i + 1), "stem": f"第{i + 1}题题干", "answer": a, "max_score": 5} for i, a in enumerate(answers)
    ])
    data = path.read_bytes()
    path.unlink(missing_ok=True)
    return data


def wait_task(client: httpx.Client, task_id: int, timeout: int = 120) -> dict:
    deadline = time.time() + timeout
    while time.time() < deadline:
        row = client.get(f"/grading/tasks/{task_id}/progress").json()
        if row["status"] != "processing":
            return row
        time.sleep(0.4)
    raise TimeoutError(f"任务 {task_id} 超时")


def wait_batch(client: httpx.Client, timeout: int = 300) -> dict:
    deadline = time.time() + timeout
    while time.time() < deadline:
        state = client.get("/grading/batch/status").json()
        if not state["running"]:
            return state
        time.sleep(0.5)
    raise TimeoutError("批量批阅超时")


def main() -> None:
    ensure_user()
    client = httpx.Client(base_url=BASE, timeout=120)
    token = client.post("/auth/login", json={"email": EMAIL, "password": PASSWORD}).json()["access_token"]
    client.headers["Authorization"] = f"Bearer {token}"
    check(True, "登录取得 JWT")

    settings = client.put("/settings/ai", json={
        "ai_model_1": "stub-a", "ai_model_2": "stub-b", "ai_model_3": "stub-c",
        "model1_provider": "openai", "model2_provider": "openai", "model3_provider": "openai",
        "model1_base_url": STUB, "model2_base_url": STUB, "model3_base_url": STUB,
        "model1_api_key": "stub-key", "model2_api_key": "stub-key", "model3_api_key": "stub-key",
        "ocr_provider": "none", "dispute_percent": 5, "max_diff": 2,
    }).json()
    check(settings["model1_effective"]["model"] == "stub-a", "三模型指向本地桩服务")
    probe = client.post("/settings/ai/test", json={"target": "model1"}).json()
    check(probe["ok"], "模型连通性测试", probe["message"][:60])

    klass = client.post("/classes", json={"name": "验证一班", "grade": "三年级", "subject": "数学"}).json()
    imported = client.post(f"/classes/{klass['id']}/students/import",
                           json={"text": "李小明 20250101\n王小红 20250102\n张小华 20250103"}).json()
    check(imported["created"] == 3, "批量导入学生", imported["message"])
    roster = client.get(f"/classes/{klass['id']}/students").json()

    # ---------- 作业批改（整卷评分） ----------
    homework = client.post("/assignments", json={
        "title": "验证作业", "class_id": klass["id"], "subject": "数学", "grading_mode": "whole", "total_score": 50,
        "grading_criteria": "第1题72；第2题1；第3题C；第4题x=3；第5题9元；第6题任何数乘0都得0商不存在。按要点给分。",
    }).json()
    uploads = []
    for student in roster:
        data = sheet_bytes(student["name"], student["student_no"], ["72", "4/8", "C", "x=3", "9元", "0不能作除数"])
        uploads.append(("files", (f"{student['name']}-{student['student_no']}.png", data, "image/png")))
    uploaded = client.post(f"/assignments/{homework['id']}/upload", files=uploads).json()
    check(uploaded["uploaded"] == 3, "批量上传答卷")
    check(all(i["student_id"] for i in uploaded["items"]), "上传即按文件名绑定学生档案")

    batch = client.post("/grading/tasks/run-batch", json={"assignment_id": homework["id"]}).json()
    check(batch["total"] == 3, "发起批量批阅")
    state = wait_batch(client)
    check(state["graded"] == 3 and state["failed"] == 0, "批量批阅全部成功", json.dumps(state, ensure_ascii=False)[:120])

    tasks = client.get("/grading/tasks", params={"assignment_id": homework["id"]}).json()
    detail = client.get(f"/grading/tasks/{tasks[0]['id']}").json()
    items = detail["result"]["items"]
    check(len(items) == 6, "整卷批改返回逐题结果", f"{len(items)} 题")
    decisions = {i["question_no"]: i["decision"] for i in items}
    check(decisions.get("4") == "arbitrated", "分歧题由模型3仲裁", str(decisions))
    check(decisions.get("6") == "anomaly", "三方不一致判定为异常")
    check(all(i.get("mark") for i in items), "每题带原卷批阅坐标")
    check(detail["pages"], "原卷页图可渲染", f"{len(detail['pages'])} 页")
    check(detail["progress_detail"]["stages"], "实时进度含阶段与三模型通道",
          json.dumps(detail["progress_detail"]["models"], ensure_ascii=False)[:100])

    anomaly_task = next(t for t in tasks if t["anomaly_count"])
    blocked = client.post(f"/grading/tasks/{anomaly_task['id']}/review", json={"confirm": True, "items": []})
    check(blocked.status_code == 400, "异常题未评分时禁止确认", blocked.json()["detail"][:60])
    reviewed = client.post(f"/grading/tasks/{anomaly_task['id']}/review", json={
        "confirm": True, "teacher_comment": "已核对原卷",
        "items": [{"question_no": i["question_no"], "score": i["suggested_score"] if i["suggested_score"] is not None else 6}
                  for i in client.get(f"/grading/tasks/{anomaly_task['id']}").json()["result"]["items"]],
    }).json()
    check(reviewed["confirmed"] and reviewed["status"] == "completed", "人工评分后确认成绩", f"总分 {reviewed['score']}")

    analysis = client.get(f"/assignments/{homework['id']}/analysis").json()
    check(len(analysis["questions"]) == 6, "逐题统计齐全")
    q2 = next(q for q in analysis["questions"] if q["question_no"] == "2")
    check(q2["average_score"] == 0 and q2["wrong"] == 3, "逐题平均分与对错分布正确", json.dumps(q2, ensure_ascii=False)[:120])
    check(analysis["knowledge"] and analysis["radar"], "知识点掌握与雷达图数据")
    check(analysis["insights"], "规则教学意见")
    advice = client.post("/analytics/advice", json={"scope": "assignment", "id": homework["id"], "ai": True}).json()
    check(bool(advice["ai_tip"]), "AI 教学建议生成", (advice["ai_tip"] or advice["ai_error"] or "")[:60])
    csv = client.get(f"/assignments/{homework['id']}/export")
    check(csv.status_code == 200 and "第1题" in csv.text, "成绩单 CSV 导出")

    # ---------- 试卷批改（切块评分） ----------
    exam = client.post("/exams", json={"title": "验证考试", "class_id": klass["id"], "subject": "数学",
                                       "grading_mode": "region", "total_score": 50}).json()
    intake = exam["intake_assignment_id"]
    check(bool(intake), "考试自动创建收卷作业")
    for student in roster[:2]:
        data = sheet_bytes(student["name"], student["student_no"], ["72", "4/8", "C", "x=3", "9元", "0不能作除数"])
        client.post(f"/assignments/{intake}/upload", files=[("files", (f"{student['name']}.png", data, "image/png"))])
    extracted = client.post(f"/assignments/{intake}/questions/extract", json={}).json()
    check(len(extracted["questions"]) == 6, "AI 提取题目清单", extracted["message"])
    for q in extracted["questions"]:
        q["reference_answer"] = f"第{q['question_no']}题参考答案"
    saved = client.put(f"/assignments/{intake}/questions",
                       json={"questions": extracted["questions"], "grading_mode": "region"}).json()
    check(saved["grading_mode"] == "region" and saved["total_score"] == 50, "保存切块模板并同步满分")
    client.post("/grading/tasks/run-batch", json={"exam_id": exam["id"]})
    state = wait_batch(client)
    check(state["graded"] == 2, "切块批量批阅成功", json.dumps(state, ensure_ascii=False)[:100])
    exam_analysis = client.get(f"/exams/{exam['id']}/analysis").json()
    check(exam_analysis["stats"]["submissions"] == 2 and exam_analysis["questions"], "考试多维分析")
    check(client.get(f"/exams/{exam['id']}/export").status_code == 200, "整场成绩导出")

    # ---------- 智能批阅（无答案，只判对错） ----------
    smart = client.post("/assignments", json={"title": "验证智能批阅", "class_id": klass["id"],
                                              "subject": "数学", "grading_mode": "smart", "total_score": 50}).json()
    student = roster[0]
    data = sheet_bytes(student["name"], student["student_no"], ["72", "4/8", "C", "x=3", "9元", "0不能作除数"])
    up = client.post(f"/assignments/{smart['id']}/upload", files=[("files", (f"{student['name']}.png", data, "image/png"))]).json()
    task_id = up["items"][0]["task_id"]
    run = client.post(f"/grading/tasks/{task_id}/run").json()
    check(run["status"] == "processing", "智能批阅启动")
    final = wait_task(client, task_id)
    check(final["status"] == "needs_review", "智能批阅完成", final.get("error", "")[:80])
    smart_detail = client.get(f"/grading/tasks/{task_id}").json()
    smart_items = smart_detail["result"]["items"]
    check(len(smart_items) == 6, "智能批阅自动提取题目并逐题判定", f"{len(smart_items)} 题")
    check(all(i["suggested_score"] is None for i in smart_items), "智能批阅不产生分数")
    check(all(i.get("ai_answer") for i in smart_items), "每题给出 AI 自己的解答")
    check({i["question_no"]: i["decision"] for i in smart_items}.get("2") == "arbitrated", "判定分歧由模型3仲裁")
    check({i["question_no"]: i["decision"] for i in smart_items}.get("6") == "anomaly", "判定三方不一致转人工")
    check(smart_detail["result"]["accuracy"] is not None, "智能批阅给出正确率")
    confirmed = client.post(f"/grading/tasks/{task_id}/review", json={
        "confirm": True, "items": [{"question_no": i["question_no"], "verdict": "partial" if i["verdict"] in (None, "unclear") else i["verdict"]}
                                   for i in smart_items],
    }).json()
    check(confirmed["confirmed"] and confirmed["score"] is None, "智能批阅按判定确认，不写分数")

    # ---------- 班级学情 / 学生画像 ----------
    overview = client.get(f"/classes/{klass['id']}/overview").json()
    check(len(overview["students"]) == 3, "班级概览覆盖全部学生")
    bound = [s for s in overview["students"] if s["task_count"]]
    check(len(bound) == 3, "每个学生的成绩都归集到档案", str([(s['name'], s['task_count']) for s in overview['students']]))
    check(overview["knowledge"] and overview["radar"], "班级知识点与雷达图")
    profile = client.get(f"/classes/{klass['id']}/students/{bound[0]['id']}/profile").json()
    check(profile["history"] and profile["radar"], "学生画像含历次成绩与雷达")
    knowledge = client.get("/analytics/knowledge", params={"class_id": klass["id"]}).json()
    check(knowledge["knowledge_points"] and knowledge["students"], "知识点矩阵接口")
    questions_api = client.get("/analytics/questions", params={"assignment_id": homework["id"]}).json()
    check(len(questions_api["questions"]) == 6, "逐题平均分接口")
    dashboard = client.get("/dashboard").json()
    check(dashboard["completed_tasks"] >= 2, "工作台统计", json.dumps(dashboard, ensure_ascii=False)[:120])

    # ---------- 参考答案缺失保护 ----------
    bare = client.post("/assignments", json={"title": "无参考答案作业", "class_id": klass["id"], "subject": "数学",
                                             "grading_mode": "whole", "total_score": 50}).json()
    bare_sheet = sheet_bytes("李小明", "20250101", ["72"])
    bare_up = client.post(f"/assignments/{bare['id']}/upload", files=[("files", ("bare.png", bare_sheet, "image/png"))]).json()
    client.post(f"/grading/tasks/{bare_up['items'][0]['task_id']}/run")
    bare_final = wait_task(client, bare_up["items"][0]["task_id"])
    # 设计变更：缺参考答案不再整单拒绝，题目按「缺参考答案」标记异常转人工（整卷模式下由模型自觉留空）
    check(bare_final["status"] in ("needs_review", "completed"),
          "缺参考答案时整卷批改不再整单失败", f"status={bare_final['status']} " + (bare_final.get("error") or "")[:60])

    # ---------- 分析接口与额度保护 ----------
    full = client.get("/analytics/analysis", params={"scope": "all"}).json()
    check(full["questions"] and full["knowledge"] and full["score_rows"], "统一学情分析接口")
    rule_only = client.post("/analytics/advice", json={"scope": "all", "ai": False}).json()
    check(rule_only["insights"] and rule_only["ai_tip"] is None, "规则教学意见不消耗模型额度")
    smart_questions = client.get(f"/assignments/{smart['id']}/questions").json()
    check(len(smart_questions["questions"]) == 6, "智能批阅自动提取的题目已落库可编辑")
    region_detail = client.get(f"/grading/tasks/{client.get('/grading/tasks', params={'exam_id': exam['id']}).json()[0]['id']}").json()
    check(all(i["mark"] for i in region_detail["result"]["items"]), "切块批阅痕迹使用模板坐标")
    unbound = client.put(f"/grading/tasks/{tasks[0]['id']}/student", json={"student_id": None}).json()
    check(unbound["student_id"] is None, "可解除学生绑定")
    client.put(f"/grading/tasks/{tasks[0]['id']}/student", json={"student_id": roster[0]["id"]})

    failed = [label for ok, label in CHECKS if not ok]
    print(f"\n{len(CHECKS) - len(failed)}/{len(CHECKS)} 项通过")
    if failed:
        print("未通过：" + "；".join(failed))
        sys.exit(1)


if __name__ == "__main__":
    main()