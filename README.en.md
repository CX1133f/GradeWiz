# ZhiYue AI (GradeWiz)

**An AI homework-grading and learning-analytics workbench for teachers** — upload answer sheets, let three models reach a consensus, keep the marks on the original paper, and let the teacher confirm before any score or statistic counts.

> Current version **2.0.0** · License: **free for non-commercial use; a commercial license is required** (see [LICENSE](LICENSE))

中文文档：[README.md](README.md) ｜ UI screenshots: [docs/screenshots/](docs/screenshots/)

> **Demo account / password**: `teacher@gradewiz.com` / `Demo@123456`
> Run `cd backend && python scripts/seed_demo.py` first to generate the fully fictional demo dataset, then sign in with the account above to see every screen shown below (all demo records are generated locally by the script and contain no real student information — delete or rotate the credentials before any public deployment).

---

## Product Positioning

### One-liner

ZhiYue AI is a **teacher-owned AI grading workbench**: it hands the repetitive chain of collect → grade → review → discuss → analyse to vision models, while keeping the **final judgement entirely in the teacher's hands**.

### Who it is for, and what it fixes

| User | Pain today | What ZhiYue AI does |
| --- | --- | --- |
| Primary / middle-school teachers | Dozens of papers per assignment, grading eats the evening, comparing answers question by question is repetitive | Batch upload → background batch grading → you only look at what needs review |
| Before a paper review session | Scores are done, but "which question did the whole class miss?" is not | Per-question score rate + knowledge-point radar → the exact focus of the lesson |
| Exercises without a reference answer | Open-ended questions have no key, so the model can only guess | Smart Review: the AI solves the question first, then judges the student's answer |
| Teachers who don't trust black-box scoring | Untraceable marks, too risky for official grades | Marks overlaid on the original paper with per-question rationale; teacher edits and confirms |
| Teaching-research teams and training | Need something demonstrable and verifiable offline | Bundled fictional demo data + a local stub model server → the whole chain runs on zero quota |

### Why the grading is more trustworthy

1. **Two grading paradigms, side by side**
   - *With a reference answer*: only "student answer vs reference answer" is sent to the model for scoring (Homework / Paper Grading);
   - *Without a reference answer*: the model solves the question itself, then judges the student (Smart Review) — objective items are right/wrong, subjective items are judged on completeness (correct / partial / wrong), and no score is produced.
2. **Three-model consensus, not one model's opinion**
   Models 1 and 2 grade in parallel; when their gap exceeds the threshold, model 3 arbitrates. The arbitration counts only if it agrees with one of the first two — otherwise the question is flagged as an **anomaly and routed to a human**, never force-scored.
3. **Marks on the original paper + per-question review**
   Every question gets a box on the original sheet (green = correct, amber = partial, red = wrong) plus the AI's own solution, the rationale, the error type, the confidence and each model's opinion.
4. **Nothing counts until the teacher confirms it**
   AI results stay `needs_review` / `provisional`; unconfirmed scores never enter class statistics, knowledge-point radars or teaching advice.

### What it deliberately does not do

- No student or parent portal: students exist only as teacher-managed records, and there is no student login;
- No platform-admin console: this release is a single-teacher workspace, not a multi-tenant operations back office;
- No promise of fully automatic marking: handwriting, subjective items, formulas/charts and low-confidence content always require human review;
- It does not sign off grades: the score of record is the one the teacher confirmed.

---

## Feature Modules

| Module | Entry | What it does |
| --- | --- | --- |
| Dashboard | `/dashboard` | Grading totals, pending / anomalous questions, recent assignments, weak knowledge points to watch |
| Homework Grading | `/homework` | Create assignments, batch-upload answer sheets, whole-sheet or block scoring, reference-answer parsing |
| Paper Grading | `/exams` | Create exams with an auto-maintained intake assignment, whole-exam analysis, CSV score export |
| Smart Review | `/smart` | No reference answer needed: AI extracts the questions, solves them, and judges correctness and completeness |
| Grading Tasks | `/tasks` | Batch upload and batch grading, live stage progress, per-model lane states, stop / re-run |
| Task Detail | `/tasks/:id` | Marks on the original paper, per-question review, re-scoring / re-judging, one-click adoption, anomalies to manual |
| Classes | `/classes` | Student records, per-attempt scores, knowledge-point mastery, history and trends |
| Learning Analytics | `/analytics` | Per-question averages and score rates, correct/partial/wrong distribution, knowledge-point radar, rule-based + AI teaching advice |
| API Settings | `/settings` | Zhipu / DeepSeek / Qwen / MiMo / Claude / custom OpenAI-compatible endpoints, per-model configuration, connection test |

### 1. Grading centre: three ways to grade

The list pages hold cards only; opening a card leads to a **dedicated second-level detail page** (Submissions & grading / Questions & blocks / Score analysis / Settings), so uploading, block setup and analysis no longer pile up on one screen:

- **Homework Grading** scores by comparing the student answer against the teacher's reference answer / rubric, whole-sheet or per block; questions without a reference answer are routed to manual grading instead of failing the whole submission.
- **Paper Grading** creates an exam, maintains its intake assignment automatically, grades with the same reference comparison, and closes the loop with whole-exam analysis and CSV export inside the exam detail page.
- **Smart Review** uploads questions and student answers together and needs **no reference answer**: the AI extracts the questions, solves them itself, then judges correctness (multi-blank / multi-part half-right counts as "partial"), marks illegible work as "needs a human", and never scores.

### 2. Reference answers and rubrics

- **Upload and auto-parse**: images / PDF / DOCX / TXT are parsed into per-question blocks (question number, type — objective or subjective, score, reference answer, rubric), all editable afterwards;
- **Manual per-question entry**: add question number, type, score, reference answer and rubric block by block;
- Both routes produce the same structured text, and **whole-sheet and block grading share it**.

### 3. Block templates

Draw boxes on a sample paper by hand, or let the AI extract questions with coordinates; the template is then reused for every submission of that paper so every question is scored on the same basis.

### 4. Three-model consensus

Models 1, 2 and 3 grade the paper simultaneously to compress wall time. Models 1 & 2 form the initial consensus: when their difference is `≤ min(GRADING_DISPUTE_MAX_DIFF, full_score × GRADING_DISPUTE_PERCENT / 100)` the average is taken; beyond that threshold model 3 arbitrates, and its score is accepted only if it agrees with one of the first two — otherwise the question is flagged as an anomaly for manual grading. Although model 3 runs the full paper in parallel, its score only counts on disputed questions; agreed questions remain decided by models 1 & 2.

Smart Review applies the same consensus to verdicts: models 1 & 2 each solve the question first, then return correct / partial / wrong / unclear. Equal verdicts are adopted; disputes go to model 3, whose verdict counts only if it matches one of the first two, otherwise it becomes a manual judgement. Mastery is computed as correct = 1 / partial = 0.5 / wrong = 0.

### 5. Grading tasks and live progress

Tasks run in background threads; the UI polls stage progress and per-model lane states (waiting / running / done / failed / not needed). Batch grading runs in the background with progress polling and can be stopped at any time; single runs can be cancelled, re-run or deleted.

### 6. Review and confirmation

The per-question review panel shows the question, the student's answer, the AI solution, the reference answer, the error type, the rationale, the confidence and all three models' opinions. Teachers can re-score, re-judge, or adopt the AI suggestions in one click; anomaly questions must be handled manually before the result can be confirmed. Confirmed scores then feed class statistics, knowledge-point radars and teaching advice.

### 7. Classes, students and learning analytics

- Student records are auto-bound by student number / name / filename, and can be bound manually in the task detail;
- Per-question average score and score rate, correct/partial/wrong distribution, common error types, knowledge-point mastery and a radar chart (student vs class);
- Score distribution, student profiles with history and trends; teaching advice can run on rules only (`ai=false`, no quota) or be augmented by AI.

### 8. Multi-vendor model support

Official integrations for **Zhipu GLM, DeepSeek, Alibaba Qwen (Bailian), Xiaomi MiMo and Anthropic Claude**, plus a **custom OpenAI-compatible** endpoint for anything else. The three grading models may each come from a different vendor, and everything can be switched later on the in-app "API Settings" page (stored in DB, applied immediately, keys masked).

---

## UI Tour (real screenshots)

Every image below was captured with headless Chrome (1600 × 1000) from a **real local instance** running this repository's own **fictional** demo seed data. No real model quota was spent and no real student information is involved.

Demo account used for the captures: `teacher@gradewiz.com` / `Demo@123456` (data generated by `python scripts/seed_demo.py`).

### Sign-in and dashboard

![Sign-in](docs/screenshots/01-login.png)

**Sign-in**: product summary on the left, teacher sign-in on the right (no self-service registration — accounts are created by backend scripts).

![Dashboard](docs/screenshots/02-dashboard.png)

**Dashboard**: grading totals, pending and anomalous submissions, recent assignments and weak knowledge points on a single screen.

### Grading centre: three ways to grade

![Homework grading list](docs/screenshots/03-homework-list.png)

**Homework Grading**: a card list where each assignment is the entry point.

![Paper grading list](docs/screenshots/08-exam-list.png)

**Paper Grading**: exam cards; whole-exam analysis lives in the exam detail page.

![Exam detail](docs/screenshots/09-exam-detail.png)

**Exam detail**: the same tab set as homework, switchable to block grading, with one-click CSV export.

![Smart Review list](docs/screenshots/10-smart-list.png)

**Smart Review**: no reference answer required — correctness and completeness only.

![Smart Review detail](docs/screenshots/11-smart-detail.png)

**Smart Review detail**: AI-extracted question lists, with "Question list / Learning analytics" tabs instead of the scored ones — no scores anywhere.

### Assignment detail: four tabs

![Assignment detail - submissions](docs/screenshots/04-homework-detail.png)

**Submissions & grading**: drag-and-drop batch upload; tasks are created automatically and bound to student records.

![Assignment detail - questions and blocks](docs/screenshots/05-homework-questions.png)

**Questions & blocks**: draw question regions on the sample paper, and maintain the block list plus the shared reference answers / rubric on the right; enabling block grading cuts the sheet per box and scores question by question.

![Assignment detail - score analysis](docs/screenshots/06-homework-analysis.png)

**Score analysis**: per-question averages, score rates, correct/partial/wrong distribution, common errors, plus a knowledge-point bar chart and radar.

![Assignment detail - settings](docs/screenshots/07-homework-settings.png)

**Settings**: upload a reference-answer file and auto-parse it into question blocks, or enter question number / type / score / rubric by hand.

### Grading tasks and review on the original paper

![Grading tasks list](docs/screenshots/12-tasks-list.png)

**Grading tasks**: batch upload and batch grading with live stage progress and per-model lane states.

![Task detail - marks on the original paper](docs/screenshots/13-task-detail.png)

**Task detail**: the original sheet on the left with grading marks overlaid (green correct / amber partial / red wrong); on the right the per-question review — AI solution, rationale, error type, confidence and all three models' opinions, where the teacher re-scores, re-judges and confirms.

![Smart Review task detail](docs/screenshots/14-task-detail-smart.png)

**Smart Review task detail**: the same review panel becomes a teacher verdict (correct / partial / wrong) — verdicts instead of scores.

### Classes, students and learning analytics

![Classes](docs/screenshots/15-classes.png)

**Classes**: the teacher's own class and student records.

![Class detail](docs/screenshots/16-class-detail.png)

**Class detail**: per-student score, mastery rate and the knowledge points that need work.

![Student profile](docs/screenshots/17-student-profile.png)

**Student profile**: knowledge-point radar (student vs class), a knowledge-point breakdown and the history of every graded paper.

![Learning analytics](docs/screenshots/18-analytics.png)

**Learning analytics**: per-question statistics, knowledge-point ranking, the class-average radar, plus optional AI teaching advice.

### System settings

![API settings](docs/screenshots/19-settings.png)

**API settings**: the three grading models each get their own vendor, model name, base URL, API key, image-input switch and connection test, plus the dispute thresholds.

---

## Tech Stack

- **Frontend**: Vue 3 + Vite + Element Plus + vue-router (route-level code splitting); charts and radars are hand-built SVG (no chart dependency)
- **Backend**: FastAPI + SQLAlchemy + JWT; routers split by domain (`app/api/`), business logic in `app/services/`, AI orchestration in `app/ai/`
- **Database**: local SQLite; MySQL 8 in Docker Compose; additive migrations at startup (columns added, never dropped)
- **Vision models**: official APIs of Zhipu GLM, DeepSeek, Alibaba Qwen, Xiaomi MiMo, Anthropic Claude, plus any custom OpenAI-compatible endpoint
- **Document parsing**: PyMuPDF (PDF), Pillow (images), python-docx (DOCX); optional PaddleOCR assist

## Repository Layout

```
GradeWiz/
├── backend/
│   ├── app/
│   │   ├── main.py            # app assembly, CORS, router registration, startup migrations
│   │   ├── models.py          # ORM incl. assignment_questions, task stages, student binding
│   │   ├── migrations.py      # additive migrations
│   │   ├── api/               # auth / classes / assignments / exams / grading / analytics / settings / parse
│   │   ├── services/          # grading_runner / scorebook / teaching / files / students / exporting
│   │   └── ai/                # clients / processor / consensus / prompts / images / ocr
│   ├── scripts/
│   │   ├── seed_demo.py       # generates the fully fictional demo dataset (incl. locally drawn answer sheets)
│   │   ├── demo_sheets.py     # answer-sheet drawing and question coordinates
│   │   ├── stub_model_server.py  # local stub model (OpenAI-compatible), zero-quota verification
│   │   ├── verify_flow.py     # end-to-end verification script (49 assertions)
│   │   └── run_scratch.sh     # one-off verification instance (isolated DB and upload dir)
│   ├── requirements.txt
│   └── .env.example
├── frontend/
│   └── src/
│       ├── pages/             # list pages + second-level detail pages
│       ├── components/        # cards, paper viewer, three-model progress, radar, question editor…
│       ├── styles/            # tokens / base / components design tokens
│       └── stores/            # session, global data, batch grading polling
├── docs/
│   └── screenshots/           # README demo screenshots (captured from a running instance)
├── docker-compose.yml
├── LICENSE
└── README.md
```

---

## Deployment

### Option 1: Docker Compose (recommended)

Copy `.env.example` to `.env` in the project root and fill in the model provider, API key and strong passwords:

```bash
cp .env.example .env      # Windows: copy .env.example .env
# edit .env: at least AI_PROVIDER / AI_API_KEY / SECRET_KEY / MYSQL_ROOT_PASSWORD / MYSQL_PASSWORD / MINIO_ROOT_PASSWORD
docker compose up --build
```

Endpoints once it is up:

| Service | URL |
| --- | --- |
| Frontend | http://localhost:5173 |
| Backend API | http://localhost:8000 |
| API docs (Swagger) | http://localhost:8000/docs |
| MySQL | localhost:3306 |
| Redis | localhost:6379 |
| MinIO console | http://localhost:9001 |

> Note: the frontend image in `docker-compose.yml` runs the Vite dev server for a quick start. For production, build the static bundle (`npm run build`) and serve it from Nginx with `/api` reverse-proxied to the backend.

### Option 2: Local development

**1) Configure the model API key**

1. Pick a provider: built-in official integrations for **Zhipu GLM, DeepSeek, Alibaba Qwen (Bailian), Xiaomi MiMo and Anthropic Claude** (each driven by its official SDK when installed), plus a **custom OpenAI-compatible** endpoint for anything else;
2. Enable a vision model and create an API key at the provider's console (e.g. https://bailian.console.aliyun.com/ , https://open.bigmodel.cn/ );
3. Copy `backend/.env.example` to `backend/.env` and set `AI_PROVIDER` and `AI_API_KEY`;
4. Adjust `AI_MODEL` to a model actually available in your console, or configure everything from the web UI;
5. **Never commit API keys to Git or embed them in frontend code** (`.gitignore` already excludes `.env`).

**2) Run the backend** (any Python environment works, e.g. conda or venv)

```bash
cd backend
pip install -r requirements.txt
python -m uvicorn app.main:app --reload --port 8000
```

**3) Run the frontend**

```bash
cd frontend
npm install
npm run dev
```

Open http://localhost:5173 ; API docs at http://localhost:8000/docs .

### Configuration (`backend/.env`)

| Variable | Description | Default |
| --- | --- | --- |
| `DATABASE_URL` | Database URL | `sqlite:///./zhiyue_dev.db` |
| `SECRET_KEY` | JWT signing secret, must be replaced in production | placeholder |
| `ACCESS_TOKEN_MINUTES` | Token lifetime (minutes) | 1440 |
| `UPLOAD_DIR` / `MAX_UPLOAD_MB` | Upload directory / per-file size limit | `./uploads` / 20 |
| `CORS_ORIGINS` | Allowed frontend origins | `http://localhost:5173` |
| `AI_PROVIDER` | Model provider: `qwen` / `glm` / `deepseek` / `mimo` / `anthropic` / `openai` (custom OpenAI-compatible) | `qwen` |
| `AI_API_KEY` / `AI_BASE_URL` | API key and endpoint (falls back to the provider's official base URL) | empty / dashscope |
| `AI_MODEL` | Default vision model | `qwen-vl-max` |
| `AI_MODEL_1/2/3` | Three-model grading: 2 raters + arbiter (all run in parallel) | max / plus / max |
| `GRADING_DISPUTE_PERCENT` / `GRADING_DISPUTE_MAX_DIFF` | Dispute thresholds | 5 / 2 |
| `GRADING_QUESTION_CONCURRENCY` | Questions graded concurrently in block / Smart Review | 3 |
| `AI_MAX_PAGES` | Max PDF pages processed | 8 |
| `ENABLE_PADDLE_OCR` | Local OCR assist switch (install `backend/requirements-ocr.txt` first) | false |

### Demo data (optional)

The repository contains no real database or uploaded files. Generate a **fully fictional** demo dataset — names, student numbers, answers, scores and even the answer-sheet images are drawn locally by the script:

```bash
cd backend
python scripts/seed_demo.py
```

Demo accounts (local evaluation only — delete or change them before any public deployment):

| Account | Password |
| --- | --- |
| `teacher@gradewiz.com` | `Demo@123456` |
| `teacher@zhiyue-demo.com` | `zhiyue123456` |

### Zero-quota verification

Regression-test the whole pipeline without spending real model quota:

```bash
cd backend
python scripts/stub_model_server.py                 # port 8899, simulates agreement / dispute / anomaly
bash scripts/run_scratch.sh                         # port 8010, isolated scratch_verify.db + scratch_uploads
python scripts/verify_flow.py                       # 49 end-to-end assertions
STUB_DELAY=1.2 python scripts/stub_model_server.py  # add latency to observe live progress
```

### Pre-launch checklist

- [ ] Replace `SECRET_KEY` with a long random value
- [ ] Delete or rotate the demo accounts
- [ ] Back up the database and the upload directory (`backend/uploads/`, the MySQL volume) on a schedule
- [ ] Grade one real sample paper with a live vision model to confirm the API key and quota
- [ ] Review grading concurrency and model cost (grading currently runs in in-process background threads; production should move to Celery/RQ with retries and cost controls)

---

## AI Grading Flow

1. Create a record under Homework / Paper / Smart Review and open its detail page. Homework / Paper grading needs reference answers or a rubric (whole or per question); grading only compares the student answer against the reference. Smart Review uploads answer sheets that contain both questions and answers and needs no reference. OCR is enabled per item.
2. Upload answer sheets in the detail page (drag & drop batch supported); tasks are created and student binding is attempted.
3. For block grading, extract questions with AI or draw boxes under "Questions & blocks", save, then click "Enable block grading". Smart Review question lists can be AI-extracted and edited.
4. Start grading from Grading Tasks or the detail page; tasks run in the background with live stage and per-model lane progress.
5. Open a task to see marks on the original paper plus per-question model scores/verdicts, the AI's own solution, rationale, error type and confidence.
6. Results stay `needs_review=true` / `provisional=true`; anomalies require manual scoring/verdict before confirmation, and confirmation feeds grades and analytics.

---

## Key APIs

- `POST /api/v1/auth/login` (accounts come from the seed script; no self-service register endpoint)
- Classes: `GET/POST/PUT/DELETE /api/v1/classes…`; `GET /classes/{id}/overview` (per-student scores, trend, weak points), `GET /classes/{id}/students/{sid}/profile`
- Assignments: CRUD, `POST …/{id}/upload`, `GET/DELETE …/{id}/files…`, `GET …/{id}/files/{fid}/pages[/{n}]`
- Questions: `GET/PUT/DELETE /api/v1/assignments/{id}/questions`, `POST …/questions/extract`
- Exams: CRUD, `POST …/{id}/intake`, `GET …/{id}/detail|analysis|export`
- Grading: `GET /api/v1/grading/tasks`, `GET …/tasks/{id}`, `GET …/tasks/{id}/progress`, `POST …/tasks/{id}/run|cancel|review`, `PUT …/tasks/{id}/student`, `DELETE …/tasks/{id}`
- Batch: `POST /api/v1/grading/tasks/run-batch`, `POST /api/v1/grading/batch/stop`, `GET /api/v1/grading/batch/status`
- Analytics: `GET /api/v1/analytics/overview|knowledge|questions|analysis`, `POST /api/v1/analytics/advice` (`ai=false` runs rules only, no quota)
- Settings: `GET/PUT /api/v1/settings/ai`, `POST /api/v1/settings/ai/test`
- Materials: `POST /api/v1/parse/answer-file` (images / PDF / DOCX / TXT → rubric)

## Privacy & Data Safety

- This repository excludes real databases (`*.db`), the upload directory (`backend/uploads/`) and `.env`; it contains no student personal information — the demo data and the answer-sheet images are generated locally by the script.
- Confirm a lawful basis before uploading student work; follow data-minimization and retention requirements.
- Student records live only in the teacher's own database; the API requires the teacher's JWT to access their data.

## Known Limitations

- AI output is advisory; handwriting, subjective items, formulas/charts and low-confidence content must be reviewed manually.
- Grading runs in in-process background threads (not a distributed queue): restarting the service resets in-flight tasks; production should move to Celery/RQ with retries, concurrency and cost controls.
- Whole-sheet mark coordinates are model estimates; block mode uses template coordinates. Always review against the original paper.
- Before going live: replace `SECRET_KEY`, rotate demo credentials, and back up the database.

---

## License

This project is free for **non-commercial** use; **commercial use requires a license**. Full terms in [LICENSE](LICENSE).

- **Allowed**: copying, modifying, running and distributing the software for non-commercial purposes such as personal study, teaching research and demonstrations, provided the copyright notice and the full license text are retained.
- **Requires a license**: any commercial use — using the software or its derivatives in a product or service offered for revenue (including SaaS operation), integrating / embedding / bundling it into commercial software, hardware or solutions, or providing paid services or technical support based on it.
- For a commercial license, please contact the author via the Gitee repository Issues or other public contact channels.

Copyright (c) 2026 Soar (Gitee: CX521fly)
