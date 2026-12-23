#!/usr/bin/env bash
# 一次性验证实例：独立数据库与上传目录，不触碰 zhiyue_dev.db / uploads。
cd "$(dirname "$0")/.." || exit 1
export DATABASE_URL="sqlite:///./scratch_verify.db"
export UPLOAD_DIR="./scratch_uploads"
export SECRET_KEY="scratch-verify-key"
export CORS_ORIGINS="http://localhost:5173,http://127.0.0.1:5173,http://localhost:5174,http://127.0.0.1:5174,http://localhost:5175,http://127.0.0.1:5175"
export PYTHONIOENCODING=utf-8
exec .venv/Scripts/python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8321 --log-level warning