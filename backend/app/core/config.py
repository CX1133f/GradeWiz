import os
from pathlib import Path
from dotenv import load_dotenv

# Load backend/.env for local development; process environment takes precedence.
load_dotenv(Path(__file__).resolve().parents[2] / ".env", override=False)

DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./zhiyue_dev.db")
SECRET_KEY = os.getenv("SECRET_KEY", "dev-only-change-me")
ACCESS_TOKEN_MINUTES = int(os.getenv("ACCESS_TOKEN_MINUTES", "1440"))
UPLOAD_DIR = Path(os.getenv("UPLOAD_DIR", "./uploads"))
MAX_UPLOAD_MB = int(os.getenv("MAX_UPLOAD_MB", "20"))
CORS_ORIGINS = os.getenv("CORS_ORIGINS", "http://localhost:5173").split(",")

# Vision grading configuration
# AI_PROVIDER: qwen | glm | deepseek | mimo | anthropic | openai（自定义 OpenAI 兼容）
AI_PROVIDER = os.getenv("AI_PROVIDER", "qwen")
AI_API_KEY = os.getenv("AI_API_KEY", "")
AI_BASE_URL = os.getenv("AI_BASE_URL", "https://dashscope.aliyuncs.com/compatible-mode/v1")
AI_MODEL = os.getenv("AI_MODEL", "qwen-vl-max")
AI_TIMEOUT_SECONDS = int(os.getenv("AI_TIMEOUT_SECONDS", "180"))
AI_MAX_PAGES = int(os.getenv("AI_MAX_PAGES", "8"))
ENABLE_PADDLE_OCR = os.getenv("ENABLE_PADDLE_OCR", "false").lower() == "true"

# Three-model consensus grading
# Models 1, 2 and 3 all grade the paper simultaneously to cut wall time.
# Responsibilities stay distinct: models 1/2 form the initial consensus for
# every question; model 3 is the arbiter only — its score/verdict is consulted
# solely when models 1/2 differ by more than
# min(GRADING_DISPUTE_MAX_DIFF, full_score * GRADING_DISPUTE_PERCENT / 100).
# A disputed question is accepted only when model 3 agrees with one of the
# first two; otherwise it is flagged as an anomaly for manual grading.
# Model 3's bbox coordinates may still be fused (median) for localization,
# which is not a scoring responsibility.
AI_MODEL_1 = os.getenv("AI_MODEL_1", AI_MODEL)
AI_MODEL_2 = os.getenv("AI_MODEL_2", "qwen-vl-plus")
AI_MODEL_3 = os.getenv("AI_MODEL_3", "qwen-vl-max")
GRADING_MODELS = [
    {"role": "model1", "model": AI_MODEL_1},
    {"role": "model2", "model": AI_MODEL_2},
    {"role": "model3", "model": AI_MODEL_3},
]
GRADING_DISPUTE_PERCENT = float(os.getenv("GRADING_DISPUTE_PERCENT", "5"))
GRADING_DISPUTE_MAX_DIFF = float(os.getenv("GRADING_DISPUTE_MAX_DIFF", "2"))
# Questions in region/smart grading run through the 3-model consensus in
# parallel; this caps how many questions are in flight (workers x 3 models).
GRADING_QUESTION_CONCURRENCY = max(1, int(os.getenv("GRADING_QUESTION_CONCURRENCY", "3")))
# Whole-paper grading streams each model response and emits per-question
# results live (same 3 calls, full context). Auto-falls back to the one-shot
# path if an endpoint can't stream. Set false to force one-shot.
GRADING_STREAM_WHOLE = os.getenv("GRADING_STREAM_WHOLE", "true").lower() == "true"
