"""生成全部虚构的演示数据：班级 / 学生 / 三种批阅方式 / 答卷图片 / 批阅结果。

所有姓名、学号、作答与分数均为脚本编造的占位内容，不含任何真实学生信息。

用法（在 backend 目录下）：
    python scripts/seed_demo.py
"""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.db import Base, engine, SessionLocal  # noqa: E402
from app import models  # noqa: E402
from app.core.config import UPLOAD_DIR  # noqa: E402
from app.security import hash_password  # noqa: E402
from scripts.demo_sheets import render_sheet  # noqa: E402

DEMO_ACCOUNTS = [
    {"email": "teacher@gradewiz.com", "password": "Demo@123456", "display_name": "演示教师"},
    {"email": "teacher@zhiyue-demo.com", "password": "zhiyue123456", "display_name": "示例教师"},
]

QUESTIONS = [
    {"no": "1", "stem": "口算：24 × 3 =", "type": "objective", "max": 5, "kp": "两位数乘法", "right": "72"},
    {"no": "2", "stem": "计算：3/4 + 1/4 =", "type": "objective", "max": 5, "kp": "同分母分数加法", "right": "1"},
    {"no": "3", "stem": "选择：下列哪个数是质数？A. 4  B. 6  C. 7  D. 9", "type": "objective", "max": 5, "kp": "质数与合数", "right": "C"},
    {"no": "4", "stem": "解方程：2x + 1 = 7", "type": "subjective", "max": 10, "kp": "一元一次方程", "right": "2x = 6，x = 3"},
    {"no": "5", "stem": "应用题：小明有 24 元，买 3 本笔记本，每本 5 元，还剩多少元？", "type": "subjective", "max": 15, "kp": "两步应用题", "right": "24 - 3 × 5 = 9（元）"},
    {"no": "6", "stem": "简答：为什么 0 不能作除数？", "type": "subjective", "max": 10, "kp": "除法的意义", "right": "任何数乘 0 都得 0，得不到非 0 的被除数，商不存在。"},
]

# 每名学生在各题上的作答：(作答文本, 判定, 得分率, 错误类型)
STUDENTS = [
    ("20250101", "李小明", [("72", "correct", 1.0, ""), ("1", "correct", 1.0, ""), ("C", "correct", 1.0, ""),
                          ("2x=6，x=3", "correct", 1.0, ""), ("24-3×5=9（元）", "correct", 1.0, ""),
                          ("任何数乘0都得0，商不存在", "correct", 1.0, "")]),
    ("20250102", "王小红", [("72", "correct", 1.0, ""), ("4/8", "wrong", 0.0, "概念错误"), ("C", "correct", 1.0, ""),
                          ("x=3", "partial", 0.7, "表达不完整"), ("24-15=9（元）", "correct", 1.0, ""),
                          ("0作除数没有意义", "partial", 0.6, "表达不完整")]),
    ("20250103", "张小华", [("62", "wrong", 0.0, "计算错误"), ("1", "correct", 1.0, ""), ("B", "wrong", 0.0, "概念错误"),
                          ("2x=6，x=3", "correct", 1.0, ""), ("24-5=19（元）", "wrong", 0.0, "审题错误"),
                          ("任何数乘0都得0，商不存在", "correct", 1.0, "")]),
    ("20250104", "刘小强", [("72", "correct", 1.0, ""), ("1", "correct", 1.0, ""), ("C", "correct", 1.0, ""),
                          ("x=4", "wrong", 0.0, "计算错误"), ("24-3×5=9（元）", "correct", 1.0, ""),
                          ("（字迹模糊，仅可辨认部分内容）", "unclear", 0.0, "其他")]),
    ("20250105", "陈小雨", [("72", "correct", 1.0, ""), ("1", "correct", 1.0, ""), ("C", "correct", 1.0, ""),
                          ("2x=6，x=3", "correct", 1.0, ""), ("24-3×5=9（元）", "correct", 1.0, ""),
                          ("任何数乘0都得0，得不到非0被除数，商不存在", "correct", 1.0, "")]),
    ("20250106", "赵小磊", [("72", "correct", 1.0, ""), ("3/8", "wrong", 0.0, "概念错误"), ("C", "correct", 1.0, ""),
                          ("2x=6，x=3", "correct", 1.0, ""), ("3×5=15，24-15=9", "partial", 0.5, "表达不完整"),
                          ("0不能作除数，因为除不尽", "partial", 0.5, "概念错误")]),
]

VERDICT_LABEL = {"correct": "正确", "partial": "部分正确", "wrong": "错误", "unclear": "无法判定"}


def _items(mode: str, answers: list, regions: list[dict]) -> list[dict]:
    items = []
    for q, (text, verdict, ratio, error), region in zip(QUESTIONS, answers, regions):
        smart = mode == "smart"
        score = None if smart else round(q["max"] * ratio, 2)
        anomaly = verdict == "unclear"
        decision = "anomaly" if anomaly else ("arbitrated" if verdict == "partial" else "agreement")
        mark = {"page": 1, "x": region["x"], "y": region["y"], "w": region["w"], "h": region["h"]}
        reason = {
            "correct": "作答与标准解答一致，要点完整。",
            "partial": "核心思路正确，但要点或步骤不完整，按要点给分。",
            "wrong": "答案与正确结果不符，属" + (error or "概念错误") + "。",
            "unclear": "三模型判定互不一致（正确 / 部分正确 / 错误），转人工判定。",
        }[verdict]
        items.append({
            "question_no": q["no"], "question": q["stem"], "question_type": q["type"],
            "student_answer": text, "reference_answer": "" if smart else q["right"],
            "ai_answer": q["right"], "completeness": {"correct": "complete", "partial": "partial", "wrong": "missing", "unclear": ""}[verdict],
            "max_score": 0 if smart else q["max"],
            "scores": {} if smart else {"model1": score, "model2": score, "model3": score if decision == "arbitrated" else None},
            "suggested_score": None if (smart or anomaly) else score,
            "score_sources": [] if anomaly else ["model1", "model2"],
            "verdict": verdict,
            "verdicts": {"model1": verdict, "model2": "partial" if anomaly else verdict, "model3": "wrong" if anomaly else None} if smart else {},
            "decision": decision, "decision_reason": reason, "reason": reason,
            "threshold": round(min(2, q["max"] * 0.05), 2),
            "correctness": VERDICT_LABEL[verdict], "error_type": error,
            "knowledge_point": q["kp"], "confidence": "low" if anomaly else "high",
            "needs_manual": anomaly, "needs_review": True, "mark": mark,
        })
    return items


def _result(mode: str, name: str, no: str, items: list[dict]) -> dict:
    counts = {"agreement": 0, "arbitrated": 0, "anomaly": 0}
    verdicts = {"correct": 0, "partial": 0, "wrong": 0, "unclear": 0}
    for item in items:
        counts[item["decision"]] += 1
        verdicts[item["verdict"]] += 1
    scored = [i["suggested_score"] for i in items if i["suggested_score"] is not None]
    judged = verdicts["correct"] + verdicts["partial"] + verdicts["wrong"]
    return {
        "provider": "demo-seed", "is_demo": True, "grading_mode": mode,
        "model": "演示数据（未调用真实模型）",
        "models": [{"role": f"model{n}", "model": "demo"} for n in (1, 2, 3)],
        "rules": {"percent": 5, "max_diff": 2, "formula": "min(max_diff, full_score * percent / 100)"},
        "consensus": counts, "verdict_counts": verdicts,
        "needs_manual": counts["anomaly"] > 0, "errors": [],
        "subject": "数学", "score": round(sum(scored), 2) if scored else None, "max_score": 50,
        "accuracy": round(verdicts["correct"] / judged * 100, 1) if judged else None,
        "mastery": round((verdicts["correct"] + 0.5 * verdicts["partial"]) / judged * 100, 1) if judged else None,
        "student_name": name, "student_no": no, "recognized_text": "",
        "items": items,
        "summary": f"演示数据：{name} 共 {len(items)} 题，正确 {verdicts['correct']} 题、部分正确 {verdicts['partial']} 题、错误 {verdicts['wrong']} 题。",
        "strengths": ["计算基础扎实"], "improvements": ["分数运算需巩固", "应用题要写完作答过程"],
        "needs_review": True, "provisional": True,
        "review_reason": "演示数据仅供体验界面，非真实批改结果",
    }


def _add_questions(db, assignment, regions: list[dict], mode: str) -> None:
    for order, (q, region) in enumerate(zip(QUESTIONS, regions)):
        located = mode in ("region", "smart")
        db.add(models.AssignmentQuestion(
            teacher_id=assignment.teacher_id, assignment_id=assignment.id, sort_order=order,
            question_no=q["no"], stem=q["stem"], question_type=q["type"],
            max_score=0 if mode == "smart" else q["max"], knowledge_point=q["kp"],
            reference_answer="" if mode == "smart" else q["right"], grading_note="",
            page_index=1 if located else 0,
            x=region["x"] if located else 0, y=region["y"] if located else 0,
            w=region["w"] if located else 0, h=region["h"] if located else 0,
        ))


def _seed_assignment(db, user, klass, *, title: str, mode: str, exam=None, students=None) -> None:
    assignment = models.Assignment(
        teacher_id=user.id, class_id=klass.id, exam_id=exam.id if exam else None, title=title,
        subject="数学", assignment_type="exam" if exam else "homework", grading_mode=mode,
        status="processing", total_score=50,
        grading_criteria="" if mode == "smart" else "按步骤给分：列式 40%，计算 40%，作答完整 20%。（演示数据）",
    )
    db.add(assignment); db.flush()

    first_regions = None
    for no, name, answers in students:
        sheet_name = f"demo-{assignment.id}-{no}.png"
        regions = render_sheet(
            UPLOAD_DIR / sheet_name, title=title, student_name=name, student_no=no,
            questions=[{"no": q["no"], "stem": q["stem"], "answer": a[0], "max_score": q["max"]} for q, a in zip(QUESTIONS, answers)],
        )
        first_regions = first_regions or regions
        student = next(s for s in klass.students if s.student_no == no)
        submission = models.SubmissionFile(
            teacher_id=user.id, assignment_id=assignment.id, original_name=f"{name}-{no}.png",
            stored_name=sheet_name, content_type="image/png",
            size=(UPLOAD_DIR / sheet_name).stat().st_size, page_count=1,
        )
        db.add(submission); db.flush()
        result = _result(mode, name, no, _items(mode, answers, regions))
        scored = [i["suggested_score"] for i in result["items"] if i["suggested_score"] is not None]
        db.add(models.GradingTask(
            teacher_id=user.id, assignment_id=assignment.id, file_id=submission.id, student_id=student.id,
            status="needs_review", progress=100, stage="done", score=None, max_score=50,
            result_json=json.dumps(result, ensure_ascii=False),
        ))
    _add_questions(db, assignment, first_regions, mode)


def seed_for_user(db, user) -> None:
    klass = models.ClassRoom(teacher_id=user.id, name="三年级(1)班（演示）", grade="三年级", subject="数学")
    db.add(klass); db.flush()
    for no, name, _ in STUDENTS:
        db.add(models.Student(teacher_id=user.id, class_id=klass.id, student_no=no, name=name))
    db.flush()

    _seed_assignment(db, user, klass, title="第三单元 分数与方程 课后作业（演示）", mode="whole", students=STUDENTS)
    exam = models.Exam(teacher_id=user.id, class_id=klass.id, title="期中模拟卷（演示）", subject="数学",
                       exam_date="2026-05-01", status="created", total_score=50, grading_mode="region")
    db.add(exam); db.flush()
    _seed_assignment(db, user, klass, title="期中模拟卷（演示）", mode="region", exam=exam, students=STUDENTS)
    _seed_assignment(db, user, klass, title="口算与简答 智能批阅（演示）", mode="smart", students=STUDENTS)


def main() -> None:
    Base.metadata.create_all(bind=engine)
    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    db = SessionLocal()
    try:
        created = []
        for acc in DEMO_ACCOUNTS:
            if db.query(models.User).filter_by(email=acc["email"]).first():
                print(f"Account already exists: {acc['email']} (skipped)")
                continue
            user = models.User(email=acc["email"], password_hash=hash_password(acc["password"]), display_name=acc["display_name"])
            db.add(user); db.flush()
            seed_for_user(db, user)
            created.append(acc)
        db.commit()
        for acc in created:
            print(f"Demo account ready: {acc['email']} / {acc['password']}")
        print("All seeded records are fictional placeholders.")
    finally:
        db.close()


if __name__ == "__main__":
    main()