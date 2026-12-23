from pydantic import BaseModel, Field
from typing import Optional

GRADING_MODE = "^(whole|region|smart)$"
QUESTION_TYPE = "^(objective|subjective)$"
VERDICT = "^(correct|partial|wrong|unclear)$"


class LoginIn(BaseModel):
    # 账号由后端脚本创建，登录只做标识符匹配：EmailStr 会拒绝 .local 等内部域名
    email: str = Field(min_length=3, max_length=255)
    password: str = Field(min_length=1, max_length=200)


class ClassIn(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    grade: str = Field(default="", max_length=50)
    subject: str = Field(default="", max_length=50)


class ClassUpdateIn(BaseModel):
    name: Optional[str] = Field(default=None, min_length=1, max_length=100)
    grade: Optional[str] = Field(default=None, max_length=50)
    subject: Optional[str] = Field(default=None, max_length=50)


class StudentIn(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    student_no: str = Field(default="", max_length=60)


class StudentImportIn(BaseModel):
    text: str = Field(min_length=1, max_length=20000)


class AssignmentIn(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    class_id: Optional[int] = None
    exam_id: Optional[int] = None
    subject: str = Field(default="未设置", max_length=50)
    assignment_type: str = Field(default="homework", pattern="^(homework|exam)$")
    grading_mode: str = Field(default="whole", pattern=GRADING_MODE)
    total_score: float = Field(default=100, gt=0, le=10000)
    grading_criteria: str = Field(default="", max_length=60000)
    ocr_enabled: bool = True


class AssignmentUpdateIn(BaseModel):
    title: Optional[str] = Field(default=None, min_length=1, max_length=200)
    class_id: Optional[int] = None
    exam_id: Optional[int] = None
    subject: Optional[str] = Field(default=None, max_length=50)
    assignment_type: Optional[str] = Field(default=None, pattern="^(homework|exam)$")
    grading_mode: Optional[str] = Field(default=None, pattern=GRADING_MODE)
    status: Optional[str] = Field(default=None, pattern="^(draft|processing|completed)$")
    total_score: Optional[float] = Field(default=None, gt=0, le=10000)
    grading_criteria: Optional[str] = Field(default=None, max_length=60000)
    ocr_enabled: Optional[bool] = None


class QuestionIn(BaseModel):
    question_no: str = Field(min_length=1, max_length=30)
    stem: str = Field(default="", max_length=4000)
    question_type: str = Field(default="objective", pattern=QUESTION_TYPE)
    max_score: float = Field(default=0, ge=0, le=1000)
    knowledge_point: str = Field(default="", max_length=200)
    reference_answer: str = Field(default="", max_length=4000)
    grading_note: str = Field(default="", max_length=4000)
    page_index: int = Field(default=0, ge=0, le=50)
    x: float = Field(default=0, ge=0, le=1)
    y: float = Field(default=0, ge=0, le=1)
    w: float = Field(default=0, ge=0, le=1)
    h: float = Field(default=0, ge=0, le=1)


class QuestionsIn(BaseModel):
    questions: list[QuestionIn] = Field(min_length=1, max_length=80)
    grading_mode: Optional[str] = Field(default=None, pattern=GRADING_MODE)


class RegionIn(BaseModel):
    """切块模板：题目必须带坐标。"""
    question_no: str = Field(min_length=1, max_length=30)
    page_index: int = Field(default=1, ge=1, le=50)
    x: float = Field(ge=0, le=1)
    y: float = Field(ge=0, le=1)
    w: float = Field(gt=0, le=1)
    h: float = Field(gt=0, le=1)
    max_score: float = Field(default=10, gt=0, le=1000)
    stem: str = Field(default="", max_length=4000)
    question_type: str = Field(default="objective", pattern=QUESTION_TYPE)
    knowledge_point: str = Field(default="", max_length=200)
    reference_answer: str = Field(default="", max_length=4000)
    grading_note: str = Field(default="", max_length=4000)


class RegionsIn(BaseModel):
    regions: list[RegionIn] = Field(min_length=1, max_length=80)


class ReviewItemIn(BaseModel):
    question_no: str
    score: Optional[float] = Field(default=None, ge=0)
    verdict: Optional[str] = Field(default=None, pattern=VERDICT)


class ReviewIn(BaseModel):
    score: Optional[float] = Field(default=None, ge=0)
    teacher_comment: str = Field(default="", max_length=2000)
    confirm: bool = False
    items: list[ReviewItemIn] = Field(default_factory=list)


class TaskStudentIn(BaseModel):
    student_id: Optional[int] = None


class BatchIn(BaseModel):
    assignment_id: Optional[int] = None
    exam_id: Optional[int] = None
    task_ids: Optional[list[int]] = None


class ExamIn(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    class_id: Optional[int] = None
    subject: str = Field(default="未设置", max_length=50)
    exam_date: str = Field(default="", max_length=30)
    total_score: float = Field(default=100, gt=0, le=10000)
    grading_mode: str = Field(default="whole", pattern=GRADING_MODE)
    grading_criteria: str = Field(default="", max_length=60000)
    ocr_enabled: bool = True


class ExamUpdateIn(BaseModel):
    title: Optional[str] = Field(default=None, min_length=1, max_length=200)
    class_id: Optional[int] = None
    subject: Optional[str] = Field(default=None, max_length=50)
    exam_date: Optional[str] = Field(default=None, max_length=30)
    status: Optional[str] = Field(default=None, pattern="^(created|processing|completed)$")
    total_score: Optional[float] = Field(default=None, gt=0, le=10000)
    grading_mode: Optional[str] = Field(default=None, pattern=GRADING_MODE)
    grading_criteria: Optional[str] = Field(default=None, max_length=60000)
    ocr_enabled: Optional[bool] = None


class AdviceIn(BaseModel):
    scope: str = Field(default="all", pattern="^(all|assignment|exam|class)$")
    id: Optional[int] = None
    ai: bool = False


class AISettingsIn(BaseModel):
    ai_model_1: Optional[str] = None
    ai_model_2: Optional[str] = None
    ai_model_3: Optional[str] = None
    model1_provider: Optional[str] = None
    model2_provider: Optional[str] = None
    model3_provider: Optional[str] = None
    model1_base_url: Optional[str] = None
    model2_base_url: Optional[str] = None
    model3_base_url: Optional[str] = None
    model1_api_key: Optional[str] = None
    model2_api_key: Optional[str] = None
    model3_api_key: Optional[str] = None
    model1_vision: Optional[bool] = None
    model2_vision: Optional[bool] = None
    model3_vision: Optional[bool] = None
    dispute_percent: Optional[float] = Field(default=None, ge=0, le=100)
    max_diff: Optional[float] = Field(default=None, ge=0, le=50)
    ai_timeout_seconds: Optional[int] = Field(default=None, ge=10, le=600)
    ocr_provider: Optional[str] = None
    ocr_base_url: Optional[str] = None
    ocr_api_key: Optional[str] = None
    ocr_model: Optional[str] = None


class AISettingsTestIn(AISettingsIn):
    target: str = "grading"