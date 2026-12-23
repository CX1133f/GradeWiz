from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from . import models  # noqa: F401 - 建表前注册全部模型
from .api import analytics, assignments, auth, classes, dashboard, exams, grading, parse, settings
from .core.config import CORS_ORIGINS
from .db import Base, engine
from .migrations import run_migrations
from .services import files

Base.metadata.create_all(bind=engine)
run_migrations()
files.ensure_dirs()

from .services import grading_runner  # noqa: E402  重启后回收中断的批阅任务
grading_runner.recover_stale()

app = FastAPI(
    title="智阅 AI API",
    version="1.0.0",
    description="教师专属 AI 作业批改与智能阅卷平台：作业批改 / 试卷批改 / 智能批阅（三模型共识）",
)
app.add_middleware(
    CORSMiddleware, allow_origins=CORS_ORIGINS, allow_credentials=True,
    allow_methods=["*"], allow_headers=["*"],
)

for module in (auth, dashboard, classes, assignments, exams, grading, analytics, settings, parse):
    app.include_router(module.router)


@app.get("/health")
def health():
    return {"ok": True, "service": "gradewiz", "version": app.version}