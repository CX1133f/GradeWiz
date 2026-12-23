# 智阅 AI（GradeWiz）

**面向教师的 AI 作业批改与学情分析系统** —— 上传答卷，三模型共识评分，原卷留痕逐题复核，教师确认后成绩与学情才生效。

> 当前版本 **2.0.0** · 许可：**非商业使用免费，商用需授权**（详见 [LICENSE](LICENSE)）

English documentation: [README.en.md](README.en.md) ｜ 界面演示图：[docs/screenshots/](docs/screenshots/)

> **演示账号 / 密码**：`teacher@gradewiz.com` ／ `Demo@123456`
> 先执行 `cd backend && python scripts/seed_demo.py` 生成全部虚构演示数据，再用上面这组账号登录即可看到下方全部界面（演示数据为脚本本地生成，不含任何真实学生信息；公开部署前请删除或改密）。

---

## 产品定位

### 一句话定位

智阅 AI 是**教师个人自用的 AI 批阅工作台**：把「收卷 → 批改 → 复核 → 讲评 → 学情分析」这条重复劳动链交给多模型视觉模型完成，同时把**最终判定权完整留在教师手里**。

### 为谁解决什么问题

| 使用者 | 现在的痛 | 智阅 AI 给出的答案 |
| --- | --- | --- |
| 小学 / 初中教师 | 一次作业几十份卷子，批改占用整晚，逐题对答案重复度高 | 批量上传 → 后台批量批阅 → 只看需要复核的题 |
| 试卷讲评前 | 分数算完了，但不知道「哪类题全班都错」 | 逐题得分率 + 知识点掌握雷达，直接定位讲评重点 |
| 没有标准答案的练习 | 开放式题没有参考答案，AI 只能瞎猜 | 智能批阅：AI 先自己解题，再判定学生作答对错与完整度 |
| 对 AI 不放心的老师 | 黑盒打分无法追溯，不敢用于正式成绩 | 原卷叠加批阅痕迹、逐题给出评分依据，教师改判/确认后才计入成绩 |
| 教研组 / 培训场景 | 需要一套可演示、可离线验证的系统 | 内置虚构演示数据与本地桩模型，零额度即可跑通全链路 |

### 凭什么做得更准

1. **两种批改范式并存**
   - *有参考答案*：只把「学生答案 vs 参考答案」交给模型比较给分（作业批改 / 试卷批改）；
   - *无参考答案*：模型先自行解题，再判定学生作答（智能批阅），客观题判对 / 错，主观题按完整度判正确 / 部分正确 / 错误，不打分。
2. **三模型共识，而不是单模型说了算**
   模型 1、2 并行初评，分差超过阈值时由模型 3 仲裁；仲裁需与其中之一一致才采纳，仍不一致则标记为**异常题转人工**，绝不强行给分。
3. **原卷留痕 + 逐题复核**
   每道题在原卷上叠加批阅痕迹（绿框正确 / 橙框部分正确 / 红框错误），并给出 AI 解答、评分依据、错误类型、置信度与三模型各自意见。
4. **教师确认后才生效**
   AI 结果默认 `needs_review` / `provisional` 状态，未确认的成绩不进入班级统计、知识点雷达与教学建议。

### 明确不做什么

- 不做学生端 / 家长端：学生只是教师自建的档案，不提供学生登录；
- 不做平台管理员后台：本版本是教师单教师视角的 SaaS，不含多租户运营台；
- 不承诺全自动阅卷：手写体、主观题、公式图表、低置信度内容一律要求人工复核；
- 不替代教师签字：成绩以教师确认后的结果为准。

---

## 功能模块

| 模块 | 入口 | 核心能力 |
| --- | --- | --- |
| 工作台 | `/dashboard` | 批阅总量、待批阅 / 异常题、最近作业、需要关注的薄弱知识点 |
| 作业批改 | `/homework` | 创建作业、批量上传答卷、整卷或切块评分、参考答案自动解析 |
| 试卷批改 | `/exams` | 创建考试并自动维护收卷作业、整场成绩分析、成绩单 CSV 导出 |
| 智能批阅 | `/smart` | 无需参考答案，AI 提取题目并自行解题，只判对错与完整度 |
| 批阅任务 | `/tasks` | 批量上传与批量批阅、实时阶段进度、三模型通道状态、停止 / 重跑 |
| 批阅详情 | `/tasks/:id` | 原卷批阅痕迹、逐题复核、改分 / 改判、一键采纳、异常题转人工 |
| 班级管理 | `/classes` | 学生档案、每次得分、知识点掌握、历次趋势 |
| 学情分析 | `/analytics` | 逐题平均分与得分率、对 / 部分 / 错分布、知识点雷达、规则 + AI 教学意见 |
| API 设置 | `/settings` | 智谱 / DeepSeek / 通义千问 / MiMo / Claude / 自定义 OpenAI 兼容接入，三模型分别配置，连接测试 |

### 1. 批改中心：三种批改方式

列表页只放卡片，点击进入**二级详情页**（答卷与批阅 / 题目与切块 / 成绩分析 / 设置 四个页签），上传、切块、分析不再堆在同一页：

- **作业批改**：按「学生答案 vs 参考答案」比较给分，可整卷评分或按题目切块评分；缺少参考答案的题自动转人工，不会因为缺答案整单失败。
- **试卷批改**：创建考试后系统自动维护收卷作业，同一套参考答案比较给分，整场成绩分析与 CSV 导出在考试详情页闭环。
- **智能批阅**：题目与学生作答一并上传，**无需参考答案**；AI 自动提取题目并先自行解题，再判定对错（多空 / 多小问半对半错判「部分正确」），字迹无法辨认判「待人工」，全程不打分。

### 2. 参考答案与评分细则

- **上传自动解析**：支持图片 / PDF / DOCX / TXT，解析后逐题给出题号、题型（客观题 / 主观题）、分值、参考答案与评分细则，可直接修改；
- **手动按题录入**：按题目块添加题号、题型、分值、参考答案与评分细则；
- 两种方式产出的文本结构一致，**整卷与切块批改共用**同一份依据。

### 3. 切块模板

在样卷上手动拖框，或用 AI 提取题目（含坐标），保存后启用切块批改；模板会被同一份试卷的所有答卷复用，保证逐题评分口径一致。

### 4. 三模型共识评分

模型 1、2、3 同时批阅整卷以压缩等待时间。模型 1、2 形成初评：分差 `≤ min(GRADING_DISPUTE_MAX_DIFF, 满分 × GRADING_DISPUTE_PERCENT / 100)` 时取平均；超过阈值时采纳模型 3 的仲裁——仲裁仅在与前两者之一在阈值内一致时生效，否则该题标记为异常并转入人工批改。模型 3 虽并行跑完整卷，但其分数只在分歧题上参与判定，一致题仍由模型 1、2 决定。

智能批阅把同一套共识用在「判定」上：模型 1、2 各自先解题再给出 correct / partial / wrong / unclear；判定一致即采纳，不一致由模型 3 仲裁，仲裁与其中之一一致才采纳，否则转人工判定。掌握率按 正确=1 / 部分正确=0.5 / 错误=0 折算。

### 5. 批阅任务与实时进度

任务在后台线程执行，前端轮询阶段进度与三模型通道状态（等待 / 评分中 / 完成 / 失败 / 无需仲裁）；批量批阅支持后台运行、进度查询与随时停止，单份可取消、可重跑、可删除。

### 6. 复核与确认

逐题复核区展示题目、学生作答、AI 解答、参考答案、错误类型、评分依据、置信度与三模型各自意见；教师可改分 / 改判、一键采纳 AI 建议，异常题必须人工处理后才能确认成绩。确认后成绩进入班级统计、知识点雷达与教学建议。

### 7. 班级、学生与学情

- 学生档案按学号 / 姓名 / 文件名自动绑定，批阅结果也可在任务详情手动绑定；
- 逐题平均分与得分率、对 / 部分 / 错分布、常见错误类型、知识点掌握率与雷达图（学生对照班级）；
- 成绩分布、学生画像与历次趋势；教学意见既可只跑规则（`ai=false`，不消耗额度），也可叠加 AI 生成。

### 8. 多厂商模型接入

内置 **智谱 GLM、DeepSeek、阿里通义千问（百炼）、小米 MiMo、Anthropic Claude** 官方接口，以及「自定义 OpenAI 兼容」接入任意兼容端点；三个评分模型可分别来自不同厂商，也可在网页「API 设置」里随时切换（存库、立即生效、密钥脱敏）。

---

## 界面演示（真实截图）

以下图片均为**本仓库自带脚本生成的虚构演示数据**，在本机真实运行的实例上用无头 Chrome 截取（1600 × 1000），未调用任何真实模型额度、不含任何真实学生信息。

登录使用的演示账号：`teacher@gradewiz.com` ／ `Demo@123456`（数据由 `python scripts/seed_demo.py` 生成）。

### 登录与工作台

![登录页](docs/screenshots/01-login.png)

**登录页**：左侧产品说明，右侧教师账号登录（无自助注册，账号由后端脚本创建）。

![工作台](docs/screenshots/02-dashboard.png)

**工作台**：批阅总量、待批阅 / 异常题、最近作业与需要关注的薄弱知识点一屏总览。

### 批改中心：三种批改方式

![作业批改列表](docs/screenshots/03-homework-list.png)

**作业批改**：卡片列表，作业即入口。

![试卷批改列表](docs/screenshots/08-exam-list.png)

**试卷批改**：考试卡片，整场成绩分析闭环在考试详情页。

![考试详情](docs/screenshots/09-exam-detail.png)

**考试详情**：与作业详情同一套页签，可切换切块批改，并直接导出成绩单 CSV。

![智能批阅列表](docs/screenshots/10-smart-list.png)

**智能批阅**：无需参考答案，只判对错与完整度。

![智能批阅详情](docs/screenshots/11-smart-detail.png)

**智能批阅详情**：题目清单可由 AI 提取并编辑，页签换成「题目清单 / 学情分析」，全程不打分。

### 作业详情：四个页签

![作业详情 - 答卷与批阅](docs/screenshots/04-homework-detail.png)

**答卷与批阅**：拖拽批量上传答卷，系统自动创建批阅任务并绑定学生档案。

![作业详情 - 题目与切块](docs/screenshots/05-homework-questions.png)

**题目与切块**：在样卷上框定题目区域，右侧维护切块列表与共用参考答案 / 评分细则；启用切块批改后按框剪切逐题评分。

![作业详情 - 成绩分析](docs/screenshots/06-homework-analysis.png)

**成绩分析**：逐题平均分、得分率、对 / 部分 / 错分布、常见错误，以及知识点掌握条形图与雷达图。

![作业详情 - 设置](docs/screenshots/07-homework-settings.png)

**设置**：上传参考答案文件自动解析为题目块，或手动按题录入题号 / 题型 / 分值 / 评分细则。

### 批阅任务与原卷复核

![批阅任务列表](docs/screenshots/12-tasks-list.png)

**批阅任务**：批量上传与批量批阅，实时显示阶段进度与三模型通道状态。

![批阅详情 - 原卷批阅痕迹](docs/screenshots/13-task-detail.png)

**批阅详情**：左栏原卷叠加批阅痕迹（绿框正确 / 橙框部分正确 / 红框错误），右栏逐题复核——AI 解答、评分依据、错误类型、置信度与三模型意见，教师在此改分 / 改判并确认。

![智能批阅详情](docs/screenshots/14-task-detail-smart.png)

**智能批阅详情**：同一套复核界面改为「教师判定」（正确 / 部分 / 错误），不打分只判对错与完整度。

### 班级、学生与学情

![班级管理](docs/screenshots/15-classes.png)

**班级管理**：教师自建的班级与学生档案。

![班级详情](docs/screenshots/16-class-detail.png)

**班级详情**：每个学生的得分、掌握率与待巩固知识点。

![学生画像](docs/screenshots/17-student-profile.png)

**学生画像**：知识点掌握雷达（学生对照班级）、知识点明细与历次批阅。

![学情分析](docs/screenshots/18-analytics.png)

**学情分析**：逐题统计、知识点掌握排序、全班平均雷达，并可叠加 AI 教学意见。

### 系统设置

![API 设置](docs/screenshots/19-settings.png)

**API 设置**：三个评分模型分别配置厂商、模型名、Base URL、API Key、是否支持图片输入与连接测试，并可调整分歧阈值等评分参数。

---

## 技术栈

- **前端**：Vue 3 + Vite + Element Plus + vue-router（路由级代码分割）；图表与雷达图为自绘 SVG，无额外图表依赖
- **后端**：FastAPI + SQLAlchemy + JWT；路由按业务域拆分（`app/api/`），业务逻辑在 `app/services/`，AI 编排在 `app/ai/`
- **数据库**：本地 SQLite；Docker Compose 使用 MySQL 8；启动时增量迁移（只加列、不删数据）
- **视觉模型**：智谱 GLM、DeepSeek、通义千问、小米 MiMo、Anthropic Claude 官方接口及自定义 OpenAI 兼容
- **文档解析**：PyMuPDF（PDF）、Pillow（图片）、python-docx（DOCX）；可选 PaddleOCR 辅助文字识别

## 目录结构

```
GradeWiz/
├── backend/
│   ├── app/
│   │   ├── main.py            # 应用装配、CORS、路由注册、启动迁移
│   │   ├── models.py          # ORM：含题目清单 assignment_questions、任务阶段与学生绑定
│   │   ├── migrations.py      # 增量迁移（加列 / 旧切块表搬迁 / 残留 processing 复位）
│   │   ├── api/               # auth / classes / assignments / exams / grading / analytics / settings / parse
│   │   ├── services/          # grading_runner（后台执行+进度）/ scorebook（汇总）/ teaching / files / students / exporting
│   │   └── ai/                # clients（多厂商）/ processor（编排）/ consensus（三模型共识）/ prompts / images / ocr
│   ├── scripts/
│   │   ├── seed_demo.py       # 生成全部虚构演示数据（含本地绘制的答卷图片）
│   │   ├── demo_sheets.py     # 答卷图片绘制与题目坐标
│   │   ├── stub_model_server.py  # 本地桩模型（OpenAI 兼容），零额度验证三模型链路
│   │   ├── verify_flow.py     # 端到端验证脚本（49 项断言）
│   │   └── run_scratch.sh     # 一次性验证实例（独立数据库与上传目录）
│   ├── requirements.txt
│   └── .env.example
├── frontend/
│   └── src/
│       ├── pages/             # 列表页 + 二级详情页（作业/考试/智能批阅/班级/学生/任务）
│       ├── components/        # 卡片、原卷批阅视图、三模型进度、雷达图、题目编辑器等
│       ├── styles/            # tokens / base / components 三层设计令牌
│       └── stores/            # 会话、全局数据、批量批阅轮询
├── docs/
│   └── screenshots/           # README 演示截图（真实运行实例截取）
├── docker-compose.yml
├── LICENSE
└── README.en.md
```

---

## 部署方式

### 方式一：Docker Compose（推荐）

项目根目录复制 `.env.example` 为 `.env`，填写模型厂商、API Key 与强密码：

```bash
cp .env.example .env      # Windows: copy .env.example .env
# 编辑 .env：至少填写 AI_PROVIDER / AI_API_KEY / SECRET_KEY / MYSQL_ROOT_PASSWORD / MYSQL_PASSWORD / MINIO_ROOT_PASSWORD
docker compose up --build
```

启动后：

| 服务 | 地址 |
| --- | --- |
| 前端 | http://localhost:5173 |
| 后端 API | http://localhost:8000 |
| 接口文档（Swagger） | http://localhost:8000/docs |
| MySQL | localhost:3306 |
| Redis | localhost:6379 |
| MinIO 控制台 | http://localhost:9001 |

> 说明：`docker-compose.yml` 中的前端镜像以 Vite 开发服务器方式运行，便于快速起步；正式生产建议改为「`npm run build` 构建静态产物 + Nginx 托管 + 反向代理 `/api`」。

### 方式二：本地开发运行

**1) 配置模型 API Key**

1. 选择模型厂商：内置 **智谱 GLM、DeepSeek、阿里通义千问（百炼）、小米 MiMo、Anthropic Claude** 官方接口（优先走各家官方 SDK），也可选「自定义 OpenAI 兼容」接入任意兼容端点；
2. 到对应厂商控制台开通可用的视觉模型并创建 API Key（如百炼 https://bailian.console.aliyun.com/ 、智谱 https://open.bigmodel.cn/ ）；
3. 复制 `backend/.env.example` 为 `backend/.env`，填写 `AI_PROVIDER`、`AI_API_KEY`；
4. 按控制台实际可用模型调整 `AI_MODEL` 等配置；也可登录后在「API 设置」页面直接配置（存库、立即生效，密钥脱敏）；
5. **切勿将 API Key 提交到 Git 或写入前端代码**（`.gitignore` 已排除 `.env`）。

**2) 启动后端**（任选一个 Python 环境，如 conda 或 venv）

```bash
cd backend
pip install -r requirements.txt
python -m uvicorn app.main:app --reload --port 8000
```

**3) 启动前端**

```bash
cd frontend
npm install
npm run dev
```

访问 http://localhost:5173 ，接口文档 http://localhost:8000/docs 。

### 配置项（`backend/.env`）

| 变量 | 说明 | 默认值 |
| --- | --- | --- |
| `DATABASE_URL` | 数据库连接 | `sqlite:///./zhiyue_dev.db` |
| `SECRET_KEY` | JWT 签名密钥，生产必须替换 | 占位符 |
| `ACCESS_TOKEN_MINUTES` | Token 有效期（分钟） | 1440 |
| `UPLOAD_DIR` / `MAX_UPLOAD_MB` | 上传目录 / 单文件大小上限 | `./uploads` / 20 |
| `CORS_ORIGINS` | 允许的前端来源 | `http://localhost:5173` |
| `AI_PROVIDER` | 模型厂商：`qwen` / `glm` / `deepseek` / `mimo` / `anthropic` / `openai`（自定义 OpenAI 兼容） | `qwen` |
| `AI_API_KEY` / `AI_BASE_URL` | API Key 与接口地址（留空时按厂商官方默认地址） | 空 / dashscope |
| `AI_MODEL` | 默认视觉模型 | `qwen-vl-max` |
| `AI_MODEL_1/2/3` | 三模型评分：模型 1、2 初评 + 模型 3 仲裁（三者并行） | max / plus / max |
| `GRADING_DISPUTE_PERCENT` / `GRADING_DISPUTE_MAX_DIFF` | 分歧阈值 | 5 / 2 |
| `GRADING_QUESTION_CONCURRENCY` | 切块 / 智能批阅并行处理的并发题数 | 3 |
| `AI_MAX_PAGES` | PDF 最多处理页数 | 8 |
| `ENABLE_PADDLE_OCR` | 本地 OCR 辅助开关（需先装 `backend/requirements-ocr.txt`） | false |

### 演示数据（可选）

仓库不包含任何真实数据库与上传文件。可运行以下命令生成**全部虚构**的演示数据（姓名、学号、作答、分数与答卷图片均为脚本本地绘制）：

```bash
cd backend
python scripts/seed_demo.py
```

演示账号（仅本地体验用，公开部署前请删除或改密）：

| 账号 | 密码 |
| --- | --- |
| `teacher@gradewiz.com` | `Demo@123456` |
| `teacher@zhiyue-demo.com` | `zhiyue123456` |

### 零额度验证

不消耗真实模型额度即可回归整条链路：

```bash
cd backend
python scripts/stub_model_server.py                 # 端口 8899，模拟三模型一致/分歧/异常
bash scripts/run_scratch.sh                         # 端口 8010，独立 scratch_verify.db 与 scratch_uploads
python scripts/verify_flow.py                       # 49 项端到端断言
STUB_DELAY=1.2 python scripts/stub_model_server.py  # 加延迟以便观察实时进度
```

### 上线前检查清单

- [ ] 替换 `SECRET_KEY` 为足够长的随机值
- [ ] 删除或改密演示账号
- [ ] 数据库与上传目录定时备份（`backend/uploads/` 与 MySQL 数据卷）
- [ ] 用真实视觉模型跑通一份样卷，确认 API Key 与额度
- [ ] 评估批阅并发与模型成本（当前为进程内后台线程，生产建议换 Celery/RQ 并加 retries 与成本控制）

---

## AI 批改流程

1. 在「作业批改 / 试卷批改 / 智能批阅」创建记录，进入详情页。作业 / 试卷批改需提供参考答案 / 评分细则（整体或逐题），批改时只将学生答案与参考答案比较给分；智能批阅上传含题目与学生作答的答卷，无需参考答案。按份选择是否启用 OCR。
2. 详情页「答卷与批阅」上传答卷（支持拖拽批量），系统创建批阅任务并尝试绑定学生档案。
3. 切块批改先在「题目与切块」用 AI 提取题目或手动拖框，保存后点「启用切块批改」；智能批阅的题目清单可由 AI 自动提取并编辑。
4. 在「批阅任务」或详情页启动批阅 / 批量批阅；任务后台执行，页面实时显示阶段与三模型通道。
5. 点击任务进入详情：原卷叠加批阅痕迹，逐题查看模型分 / 判定、AI 解答、评分依据、错误类型与置信度。
6. 结果标记 `needs_review=true`、`provisional=true`；异常题必须教师手动评分 / 判定后才能确认，确认后计入成绩与学情分析。

---

## 主要 API

- `POST /api/v1/auth/login`（账号由种子脚本创建，无自助注册接口）
- 班级：`GET/POST/PUT/DELETE /api/v1/classes…`；`GET /classes/{id}/overview`（每个学生得分 / 趋势 / 薄弱点）；`GET /classes/{id}/students/{sid}/profile`（画像 + 雷达 + 历次逐题）
- 作业：`GET/POST/PUT/DELETE /api/v1/assignments…`；`POST …/{id}/upload`；`GET/DELETE …/{id}/files…`；`GET …/{id}/files/{fid}/pages[/{n}]`（样卷页图）
- 题目清单：`GET/PUT/DELETE /api/v1/assignments/{id}/questions`、`POST …/questions/extract`（AI 提取题干 / 题型 / 分值 / 知识点 / 坐标）
- 考试：`GET/POST/PUT/DELETE /api/v1/exams…`、`POST …/{id}/intake`、`GET …/{id}/detail|analysis|export`
- 批阅：`GET /api/v1/grading/tasks`、`GET …/tasks/{id}`（含原卷页图与题目）、`GET …/tasks/{id}/progress`（实时阶段 + 三模型通道）、`POST …/tasks/{id}/run|cancel|review`、`PUT …/tasks/{id}/student`、`DELETE …/tasks/{id}`
- 批量：`POST /api/v1/grading/tasks/run-batch`、`POST /api/v1/grading/batch/stop`、`GET /api/v1/grading/batch/status`
- 分析：`GET /api/v1/analytics/overview|knowledge|questions|analysis`、`POST /api/v1/analytics/advice`（`ai=false` 只跑规则，不消耗额度）
- 设置：`GET/PUT /api/v1/settings/ai`、`POST /api/v1/settings/ai/test`
- 素材：`POST /api/v1/parse/answer-file`（图片 / PDF / DOCX / TXT → 评分细则）

## 隐私与数据安全

- 本仓库已剔除真实数据库（`*.db`）、上传目录（`backend/uploads/`）与 `.env`，不包含任何学生个人信息；演示数据与答卷图片均由脚本本地生成。
- 上传学生答卷前应确认具备合法处理依据；遵守个人信息保护、数据最小化与留存要求。
- 学生个人信息仅存储于教师自己的数据库；对外 API 需教师 JWT 才能访问本人数据。

## 已知限制

- AI 输出是辅助建议，手写识别、主观题、公式图表、低置信度内容必须人工复核。
- 批阅在进程内后台线程执行（非分布式队列）：服务重启会复位进行中的任务；生产环境建议换 Celery/RQ 并加 retries、并发与成本控制。
- 整卷模式的批阅痕迹坐标由模型估计，切块模式使用模板坐标；两者都应以原卷内容为准复核。
- 上线前请替换 `SECRET_KEY`、修改演示账号密码并备份数据库。

---

## 许可证

本项目采用「**非商业使用免费、商用需授权**」许可，全文见 [LICENSE](LICENSE)。

- **允许**：在保留版权声明与许可全文的前提下，个人学习、教学研究、技能演示等非商业目的的复制、修改、运行与分发。
- **需要授权**：任何商业目的的使用——包括对外经营的产品或服务（含 SaaS 运营）、集成 / 嵌入 / 捆绑进商业软件或解决方案、基于本软件向第三方提供收费服务或技术支持。
- 商用授权请通过 Gitee 仓库 Issues 或作者公开联系方式联系洽谈。

Copyright (c) 2026 Soar（Gitee: CX521fly）
