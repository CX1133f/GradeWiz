from datetime import datetime
from sqlalchemy import String, Integer, Float, DateTime, ForeignKey, Text, Boolean
from sqlalchemy.orm import Mapped, mapped_column, relationship
from .db import Base


class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    display_name: Mapped[str] = mapped_column(String(80), default="教师")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    students = relationship("Student", cascade="all, delete-orphan")
    assignments = relationship("Assignment", cascade="all, delete-orphan")
    submission_files = relationship("SubmissionFile", cascade="all, delete-orphan")
    grading_tasks = relationship("GradingTask", cascade="all, delete-orphan")
    exams = relationship("Exam", cascade="all, delete-orphan")
    questions = relationship("AssignmentQuestion", cascade="all, delete-orphan")


class ClassRoom(Base):
    __tablename__ = "classes"
    id: Mapped[int] = mapped_column(primary_key=True)
    teacher_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    name: Mapped[str] = mapped_column(String(100))
    grade: Mapped[str] = mapped_column(String(50), default="")
    subject: Mapped[str] = mapped_column(String(50), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    students = relationship("Student", back_populates="classroom", cascade="all, delete-orphan")


class Student(Base):
    __tablename__ = "students"
    id: Mapped[int] = mapped_column(primary_key=True)
    teacher_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    class_id: Mapped[int] = mapped_column(ForeignKey("classes.id"), index=True)
    student_no: Mapped[str] = mapped_column(String(60), default="")
    name: Mapped[str] = mapped_column(String(80))
    classroom = relationship("ClassRoom", back_populates="students")
    grading_tasks = relationship("GradingTask", back_populates="student")


class Assignment(Base):
    __tablename__ = "assignments"
    id: Mapped[int] = mapped_column(primary_key=True)
    teacher_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    class_id: Mapped[int | None] = mapped_column(ForeignKey("classes.id"), nullable=True)
    exam_id: Mapped[int | None] = mapped_column(ForeignKey("exams.id"), nullable=True, index=True)
    title: Mapped[str] = mapped_column(String(200))
    subject: Mapped[str] = mapped_column(String(50), default="未设置")
    assignment_type: Mapped[str] = mapped_column(String(30), default="homework")
    # whole=整卷评分；region=切块评分；smart=智能批阅（AI 自解题目，只判对错不打分）
    grading_mode: Mapped[str] = mapped_column(String(20), default="whole")
    status: Mapped[str] = mapped_column(String(30), default="draft")
    total_score: Mapped[float] = mapped_column(Float, default=100)
    grading_criteria: Mapped[str] = mapped_column(Text, default="")
    ocr_enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    files = relationship("SubmissionFile", back_populates="assignment", cascade="all, delete-orphan")
    grading_tasks = relationship("GradingTask", back_populates="assignment", cascade="all, delete-orphan")
    questions = relationship("AssignmentQuestion", back_populates="assignment", cascade="all, delete-orphan")
    exam = relationship("Exam", back_populates="assignments")


class AssignmentQuestion(Base):
    """题目清单：三种批改方式共用。

    切块批改必须有几何坐标（page_index/x/y/w/h）；智能批阅由 AI 从试卷提取，
    坐标可缺省（page_index=0 表示未定位）。参考答案留空时由 AI 自行解题。
    """
    __tablename__ = "assignment_questions"
    id: Mapped[int] = mapped_column(primary_key=True)
    teacher_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    assignment_id: Mapped[int] = mapped_column(ForeignKey("assignments.id"), index=True)
    question_no: Mapped[str] = mapped_column(String(30))
    stem: Mapped[str] = mapped_column(Text, default="")
    question_type: Mapped[str] = mapped_column(String(20), default="objective")
    max_score: Mapped[float] = mapped_column(Float, default=0)
    knowledge_point: Mapped[str] = mapped_column(String(200), default="")
    reference_answer: Mapped[str] = mapped_column(Text, default="")
    grading_note: Mapped[str] = mapped_column(Text, default="")
    page_index: Mapped[int] = mapped_column(Integer, default=0)
    x: Mapped[float] = mapped_column(Float, default=0.0)
    y: Mapped[float] = mapped_column(Float, default=0.0)
    w: Mapped[float] = mapped_column(Float, default=0.0)
    h: Mapped[float] = mapped_column(Float, default=0.0)
    sort_order: Mapped[int] = mapped_column(Integer, default=0)
    assignment = relationship("Assignment", back_populates="questions")

    @property
    def located(self) -> bool:
        return self.page_index >= 1 and self.w > 0 and self.h > 0

    def as_dict(self) -> dict:
        return {
            "id": self.id, "question_no": self.question_no, "stem": self.stem,
            "question_type": self.question_type, "max_score": self.max_score,
            "knowledge_point": self.knowledge_point, "reference_answer": self.reference_answer,
            "grading_note": self.grading_note, "page_index": self.page_index,
            "x": self.x, "y": self.y, "w": self.w, "h": self.h, "located": self.located,
        }


class SubmissionFile(Base):
    __tablename__ = "submission_files"
    id: Mapped[int] = mapped_column(primary_key=True)
    teacher_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    assignment_id: Mapped[int] = mapped_column(ForeignKey("assignments.id"), index=True)
    original_name: Mapped[str] = mapped_column(String(255))
    stored_name: Mapped[str] = mapped_column(String(255))
    content_type: Mapped[str] = mapped_column(String(120), default="")
    size: Mapped[int] = mapped_column(Integer, default=0)
    page_count: Mapped[int] = mapped_column(Integer, default=1)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    assignment = relationship("Assignment", back_populates="files")
    grading_tasks = relationship("GradingTask", back_populates="submission", cascade="all, delete-orphan")


class GradingTask(Base):
    __tablename__ = "grading_tasks"
    id: Mapped[int] = mapped_column(primary_key=True)
    teacher_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    assignment_id: Mapped[int] = mapped_column(ForeignKey("assignments.id"), index=True)
    file_id: Mapped[int | None] = mapped_column(ForeignKey("submission_files.id"), nullable=True)
    student_id: Mapped[int | None] = mapped_column(ForeignKey("students.id"), nullable=True, index=True)
    status: Mapped[str] = mapped_column(String(30), default="queued")
    progress: Mapped[int] = mapped_column(Integer, default=0)
    stage: Mapped[str] = mapped_column(String(40), default="")
    stages_json: Mapped[str] = mapped_column(Text, default="[]")
    score: Mapped[float | None] = mapped_column(Float, nullable=True)
    max_score: Mapped[float] = mapped_column(Float, default=100)
    result_json: Mapped[str] = mapped_column(Text, default="{}")
    teacher_comment: Mapped[str] = mapped_column(Text, default="")
    confirmed: Mapped[bool] = mapped_column(Boolean, default=False)
    error: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    started_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    assignment = relationship("Assignment", back_populates="grading_tasks")
    submission = relationship("SubmissionFile", back_populates="grading_tasks")
    student = relationship("Student", back_populates="grading_tasks")


class Exam(Base):
    __tablename__ = "exams"
    id: Mapped[int] = mapped_column(primary_key=True)
    teacher_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    class_id: Mapped[int | None] = mapped_column(ForeignKey("classes.id"), nullable=True)
    title: Mapped[str] = mapped_column(String(200))
    subject: Mapped[str] = mapped_column(String(50), default="未设置")
    exam_date: Mapped[str] = mapped_column(String(30), default="")
    status: Mapped[str] = mapped_column(String(30), default="created")
    total_score: Mapped[float] = mapped_column(Float, default=100)
    grading_mode: Mapped[str] = mapped_column(String(20), default="whole")
    grading_criteria: Mapped[str] = mapped_column(Text, default="")
    ocr_enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    assignments = relationship("Assignment", back_populates="exam")


class AppSetting(Base):
    """键值型应用设置（如评分/OCR API 配置），密钥脱敏后对外返回。"""
    __tablename__ = "app_settings"
    id: Mapped[int] = mapped_column(primary_key=True)
    key: Mapped[str] = mapped_column(String(60), unique=True, index=True)
    value_json: Mapped[str] = mapped_column(Text, default="{}")
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)