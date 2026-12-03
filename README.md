# LearnPilot AI

LearnPilot 是面向不同学科的学习工作台，源自中国软件杯 A3 赛题。学生可以在人工智能、统计学基础和批判性阅读之间切换，使用同一套课程阅读、学习路径、资料检索、导师、练习与自评工具。

## 能力概览

| 能力 | 用户可见结果 |
| --- | --- |
| 课程工作台 | 按学科发现课程、搜索知识点、用知识卡自测，按课程继续上次阅读或回到个人学习路径 |
| 对话式画像 | 从自然语言中提取专业、目标、基础、薄弱点、偏好和认知风格等维度，并随学习更新 |
| 多智能体生成 | 生成讲义、PPTX、PDF/DOCX、思维导图、题库、拓展阅读、代码实验、项目任务和微课 |
| 个性化路径 | 基于画像、掌握度和知识图谱生成阶段、顺序、时长与检查点 |
| 智能辅导 | 使用课程证据、对话历史和学生画像进行多轮苏格拉底式辅导 |
| 学习评估 | 完成判分、错题分析、画像更新、路径重排与资源重推荐 |
| 内容治理 | 执行引用约束、提示注入拦截、隐私脱敏、安全审核和失败降级 |

## 系统组成

```text
Browser
  │
  ▼
Vue Web :8080
  │
  ▼
Backend :8001 ─────► MySQL
  │                   Redis / RQ Worker
  │
  └── HTTP ─────────► ML Service :8000
                         │
                         ├─ Spark LLM / iFlytek TTS
                         └─ verified local fallback
```

- `web/`：Vue 3 学生端和管理端，只访问 Backend。
- `backend/`：认证、持久化、业务编排、资源导出、异步任务和视频渲染。
- `ml/`：诊断、画像、排序、路径、RAG、内容生成、辅导、训练与评估。
- `data/`：外部来源登记和本地只读原始输入边界。
- `scripts/`：仓库级数据来源同步与课程包完整性校验。
- `docs/`：跨模块架构、接口、ML 设计和赛题追踪文档。

完整目录和依赖规则见[工程架构](docs/architecture.md)。

## 快速运行

### Docker 全栈

```powershell
Copy-Item .env.example .env
```

在 `.env` 中配置 `MYSQL_ROOT_PASSWORD`、`MYSQL_PASSWORD`、`JWT_SECRET_KEY` 和所需讯飞凭证，然后启动：

```powershell
docker compose up -d --build
docker compose ps
```

打开以下地址：

- Web：<http://127.0.0.1:8080>
- Backend Swagger：<http://127.0.0.1:8001/docs>
- ML Swagger：<http://127.0.0.1:8000/docs>

停止服务但保留数据：

```powershell
docker compose down
```

### 本地开发

```powershell
conda env create -f environment.yml
conda activate learnpilot-ai
Copy-Item .env.example .env
python backend/scripts/seed_ai_course.py
```

在三个终端中分别启动：

```powershell
learnpilot-ml-api
```

```powershell
learnpilot-backend
```

```powershell
cd web
npm ci
npm run dev
```

模块级命令和配置分别见 [Backend](backend/README.md)、[ML](ml/README.md) 和 [Web](web/README.md)。

## 运行模式

| 场景 | 关键配置 | 说明 |
| --- | --- | --- |
| 离线开发与自动化测试 | `LEARNPILOT_LLM_MODE=template` | 不访问外网，不产生模型费用 |
| 赛题真实联调 | `LEARNPILOT_LLM_MODE=auto`、`LEARNPILOT_LLM_PROVIDER=spark` | 使用科大讯飞星火，失败时保留可解释降级 |
| MP4 微课 | `LEARNPILOT_VIDEO_RENDER_ENABLED=true`、讯飞 TTS APPID | 讯飞配音并由 FFmpeg 渲染 720P MP4 |

所有可配置项以 [.env.example](.env.example) 为唯一模板，真实密钥只写入被 Git 忽略的 `.env`。

## 数据与模型

### 自己开设一门课

1. 登录普通账号，从导航打开「创作中心」，新建课程并填写学科。作者可以随时保存草稿、预览学生看到的内容。
2. 添加章节，编写正文和知识点。可上传 TXT、Markdown、DOCX 或含有可选文字的 PDF，每份原件最多 8 MiB。提取后的文字可以继续编辑，学生也能下载当时发布的原件。
3. 为知识点编写练习和答案，确认发布后即可分享课程链接。学生可以阅读章节、就资料向导师提问，登录后作答并查看反馈。
4. 在原课程上保存修订并再次发布，学生继续使用同一个链接。要恢复旧内容，在「版本记录」预览快照后确认回滚。回滚会建立一个新的发布版本并恢复工作草稿，已提交的学习记录保留。

### 内置课程与推荐模型

已有 MySQL 实例升级时执行 [课程发布迁移](backend/migrations/mysql/03_course_publication.sql)，以创建版本与附件表并扩展课程资料正文容量。全新 Compose MySQL 数据卷在初始化时会执行该脚本。

- 内置三门课程。人工智能含 8 章、32 个知识点，统计学基础与批判性阅读各含 3 章、6 个知识点。题库共有 89 道客观题和 15 道简答对照练习。人工智能另有 37 份固定版本的中文课程与实验文档。
- 在 `backend/data/knowledge_base/` 添加符合现有结构的 `*_seed.json`，使用上面的初始化命令并重新构建前端，课程会进入公开目录、课程资料库与练习库。公开目录只包含阅读字段，题面和标准答案由后端提供给相应角色。
- OULAD 仅用于验证高等教育行为建模和推荐排序；其点击量是参与度代理，不代表知识掌握度。
- 正式排序模型保存在 `ml/models/ranker/`，采用可审查的 LightGBM 文本格式并校验 SHA-256。
- 原始数据、运行时训练产物、评估报告和生成视频不会进入 Git。

数据落盘规则与来源同步见[数据边界](data/README.md)，训练数据解释见[ML 数据说明](ml/data/README.md)。

## 质量检查

```powershell
python scripts/build_course_bundle.py verify
python -m pytest ml/tests -q
python -m pytest backend/tests -q
python -m ruff check ml/src ml/tests backend/src backend/tests
cd web
npm run lint
npm run test:unit
npm run build
npx playwright install chromium
npm run test:e2e
```

默认浏览器回归使用临时 SQLite 和本地教学模式。完整的资料问答验收使用独立 MySQL 测试库，可在本机模拟模型应答，无需模型密钥。模拟服务会根据检索到的讲义返回候选答案，并注入错引、错数值和漏选表格列等情况，用来检查学生最后读到的答案及引用。

在项目根目录创建本地连接配置（例如 `.venv/qa/connection.env`），填写 `MYSQL_HOST`、`MYSQL_PORT`、`MYSQL_USER`、`MYSQL_PASSWORD`、`MYSQL_DATABASE`。库名示例为 `learnpilot_qa_local`。脚本会注册普通账号，上传自编讲义，通过实际 API 发布、问答、练习及回滚。报告保存逐题回答、引文、字符区间、模型模式和判定结果。

```powershell
python backend/scripts/verify_live_publication.py --simulated --mysql-env .venv/qa/connection.env --report backend/generated/qa/publication-simulated.json
python backend/scripts/verify_live_tutor_documents.py --simulated --mysql-env .venv/qa/connection.env --report backend/generated/qa/tutor_documents-simulated.json
$env:LEARNPILOT_SIMULATED_MYSQL_ENV = (Resolve-Path '.venv/qa/connection.env').Path
Push-Location web
npm run test:e2e
Pop-Location
Remove-Item Env:LEARNPILOT_SIMULATED_MYSQL_ENV
```

指定该环境变量时，Playwright 运行双账号发布与学习流程，并检查实际响应来自本机模拟服务。复用测试库会保留此前运行的数据，每次使用新的账号和课程。需要验证外部模型时，可在 Python 命令中改用 `--live`，浏览器验收改用 `LEARNPILOT_LIVE_MYSQL_ENV`。在线模式使用项目配置的讯飞或通义服务，可能产生调用费用。

第二个 Python 脚本会生成英文版画记录 PDF 和中文水文表格 DOCX，用普通账号上传、发布并就自己的资料提问。它逐项检查答案是否属于正确对象、相邻的引用是否支持该事实、字符区间能否在原文中还原，以及回复是否指出资料缺少的字段。

## 文档入口

所有工程文档从[文档中心](docs/README.md)进入：

- [工程架构](docs/architecture.md)
- [学习产品调研与界面设计依据](docs/product-research.md)
- [API 参考](docs/api-reference.md)
- [ML 服务设计](docs/ml-design.md)
- [赛题要求与验收矩阵](docs/competition-requirements.md)
- [ML 技术追踪矩阵](docs/ml-requirements-traceability.md)

课程材料目录中的 `README.md` 是第三方课程正文，不是散落的工程说明；其目录和文件名用于上游兼容、许可证归属和哈希校验。

## 许可证

自主开发代码采用 [MIT License](LICENSE)。第三方课程、数据集、工具和服务的来源及许可证边界见 [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)。
