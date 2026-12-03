# API 参考

启动后访问 Swagger：

`http://127.0.0.1:8001/docs`

## 课程创作与发布

普通注册账号使用 Bearer Token 管理自己创建的课程。作者工作区编号 `id` 用于编辑，首次发布后生成的 `course_id` 用于学习服务，`slug` 用于分享链接。三个标识在后续修订和回滚中保持稳定。

| 操作 | 接口 | 请求与结果 |
| --- | --- | --- |
| 列出自己的课程 | `GET /api/author/courses` | 返回草稿标题、学科、修订号和当前发布版本 |
| 新建草稿 | `POST /api/author/courses` | 提交 `title`、`subject`、`description` |
| 上传资料 | `POST /api/author/materials/parse` | multipart 字段 `file`，返回 `id`、`title`、`filename`、`text`，保存到相应章节的 `materials` |
| 读取、保存草稿 | `GET / PUT /api/author/courses/{id}` | 保存提交 `{revision, draft}`，返回新修订号 |
| 发布、回滚 | `POST /api/author/courses/{id}/publish`、`POST /api/author/courses/{id}/rollback` | 发布提交 `{revision}`，回滚提交 `{revision, version}`，成功后返回作者详情和版本列表 |
| 预览历史版本 | `GET /api/author/courses/{id}/versions/{number}` | 返回当时保存的完整草稿、时间和恢复来源 |
| 浏览课程目录、阅读课程 | `GET /api/catalog/courses`、`GET /api/catalog/courses/{slug}` | 公开返回当前已发布的作者课及章节，包含知识点、阅读资料和练习数量 |
| 下载原件 | `GET /api/catalog/courses/{slug}/materials/{id}/download` | 章节中的 `download_url` 指向当前版本使用的原件 |

草稿包含课程信息和有序的 `chapters`，每章保存 `body`、`points`、`materials` 和 `questions`。编写过程中可以保存未完成的内容。发布时服务端验证知识点和答案，再一次性更新学生目录、题库和导师来源。两个标签页同时编辑时，持有旧 `revision` 的写入返回 409。历史作答与旧题目关联，替换题目的新版本生效后，提交旧版练习会提示重新开始。

支持 TXT、Markdown、DOCX 和带文字层的 PDF，每份上限 8 MiB、50 万提取字符，整门草稿上限 4 MiB。简答题保存参考要点供学生作答后对照。客观题由服务端评分。按章节取题时向 `GET /api/v1/courses/{course_id}/assessment/questions` 传 `chapter`，简答自评使用 `mode=reference`。从指定资料向导师提问时传 `course_id` 和 `resource_id`。

## ML 兼容接口

- `GET /api/ml/profile/current?userId=1` returns the latest profile or a default profile.
- `GET /api/ml/profile/questions` returns the six builder question definitions.
- `POST /api/ml/profile/answer` stores one answer and optional batched answers under an automatically generated or supplied session ID.
- `POST /api/ml/profile/generate` extracts and persists an eight-field learner profile.
- `POST /api/ml/learning-path/generate` delegates to the existing personalized path generator.

读取账户画像、创建路径和保存学习活动使用 Bearer Token。兼容字段 `userId` 和 `user_id` 可省略，传入时须匹配当前账户。访客可在问卷页预览画像，登录后可保存到自己的账户。

## 个性化画像与路径

Profile endpoints:

- `GET /profile/schema`
- `GET /profile/get?userId=1`
- `POST /profile/update`

`POST /profile/update` accepts a `userId` and a `profile` object. It updates the latest `student_profile` record or creates one when needed.

Path endpoints:

- `POST /path/generate`
- `GET /path/detail?pathId=1`
- `GET /path/list?userId=1`
- `PATCH /path/{path_id}`
- `DELETE /path/delete?pathId=1`
- `POST /path/progress/update`
- `GET /path/progress?pathId=1`
- `GET /path/resources?nodeId=1`
- `GET /path/recommend?userId=1`
- `POST /path/feedback`

Path and node responses expose camelCase `pathId` and `nodeId`, with numeric `path_id` and `node_id` compatibility fields. Path generation tries the configured ML path service first and falls back to local generation.

路径所有者可以用 `PATCH /path/{path_id}` 提交 `{"title":"本周复习","goal":"掌握卷积和池化"}`。保存会更新标题和目标，已有节点及其进度保留。路径列表和详情返回 `course_id`，旧路径可能为空，此时学习者可以手动选择测评课程。

删除路径必须携带 Bearer Token，仅路径所有者或管理员可以执行。删除采用软删除，成功后该路径会立即从学生的历史路径列表中消失。

Document recommendations use:

```json
{
  "open_type": "url",
  "url": "/resources/7/view",
  "detail_url": "/resources/7"
}
```

`GET /resources/{id}/view` returns the complete resource detail and Markdown content while incrementing the view count.

## 多智能体资源生成

`POST /producer/task`

可传 `course_id` 指定生成范围。服务检索本门课已发布且与主题匹配的课程资料，在结果和任务历史中保存课程编号与名称；引用可打开资料正文。没有匹配时课程来源为空，重试沿用原课程。省略课程编号时继续使用公共资料库。

```json
{
  "topic": "CNN",
  "requirement": "生成适合大二学生的学习资源",
  "types": ["lecture", "mind_map", "exercise", "video", "code"]
}
```

`types` 支持 `lecture`、`mind_map`、`exercise`、`video`、`code`、`reading`、`dataset` 和 `roadmap`。省略该字段会生成全部类型。新任务只保存和导出所选内容，重试沿用原来的选择。已有历史任务可以继续读取。

启用异步模式且 Redis 可用时，RQ Worker 会保存生成进度。选择视频并启用渲染后，任务按分镜执行配音和 FFmpeg 渲染。未配置队列时使用同步生成，未配置视频渲染时提供动画预览。结果及引用保存在 `producer_task` 和 `producer_artifact`。

`GET /producer/tasks`

返回当前登录学生自己的任务列表。该接口以及已登录用户创建的任务详情均执行归属校验。

`GET /producer/task/{task_id}`

Returns status, progress, and timestamps.

`POST /producer/task/{task_id}/cancel`

取消本人尚未完成的排队或执行中任务，并将状态持久化为 `cancelled`。重复取消保持幂等；已完成或失败任务返回 `409`。

`POST /producer/task/{task_id}/retry`

重新执行本人失败或已取消的任务，沿用原任务 ID 和生成参数并将进度重置为 `0`。Redis 可用时重新进入队列，否则同步降级执行。

`GET /producer/result/{task_id}`

Returns the persisted multi-agent generation result.

`GET /producer/export/{task_id}?format=docx|pptx|pdf`

将已完成任务导出为可直接打开的 DOCX、PPTX 或 PDF 文件。接口沿用任务所有者鉴权；任务未完成时返回 `409`，格式不受支持时返回 `422`。

`GET /producer/video/{task_id}`

以内联 `video/mp4` 返回任务生成的正式微课，沿用任务所有者鉴权。任务未完成或视频仍在降级预览状态时返回 `409`，视频文件丢失时返回 `404`。

`POST /producer/chat`

```json
{
  "session_id": "",
  "message": "什么是 CNN？",
  "topic": "CNN"
}
```

The session ID is optional. User and assistant messages are persisted.

Additional endpoints:

- `GET /producer/roadmap?topic=CNN`
- `GET /producer/exercises?topic=CNN`
- `GET /producer/videos?topic=CNN`
- `GET /producer/code?topic=CNN&language=python`
- `GET /producer/datasets?keyword=CNN`

`POST /producer/run`

```json
{
  "language": "python",
  "code": "print('hello')"
}
```

The endpoint returns `success`, `output`, and `error`. Python exercises support assignments, numeric arithmetic, lists, dictionaries, indexing, and `print`. JavaScript exercises accept one JSON-valued declaration or `console.log` per line. SQL exercises run one bounded read-only query against a fresh in-memory SQLite database. Unsupported expressions return an error. The browser also previews static HTML and exports editable source files.

## 资源中心

`GET /resources`

Each list item includes `open_type`, `detail_url`, and `url`.

- For `document`, `open_type` is `content`, `url` is an empty string, and `detail_url` is `/resources/{id}`.
- For `ppt` and `video`, `open_type` is `url`, and `url` contains the external courseware or video address.

`GET /resources/{id}`

Returns the full resource detail. A document response includes the complete Markdown `content`, which the frontend should render on its detail page. PPT and video resources should be opened through `url`.

`POST /resources/{id}/view`

Increments and returns the latest view count.

`POST /resources/{id}/like`

Increments and returns the latest like count.

## 对话式画像

`POST /profile-builder/start`

Creates an anonymous or authenticated profile-building session and returns the first question.

`POST /profile-builder/answer`

```json
{
  "session_id": "session-id",
  "answer": "我是软件工程大二学生，正在学习人工智能。"
}
```

Continue submitting answers until `finished` becomes `true`. The conversation collects `major`, `grade`, `course`, `goal`, `weak_points`, `preference`, `cognitive_style`, and `knowledge_level`.

`GET /profile-builder/result?session_id=session-id`

Returns the current or completed profile for the session.

`POST /profile-builder/regenerate`

```json
{
  "session_id": "session-id"
}
```

Rebuilds the profile from all existing user answers. If the session was started with a valid Bearer token, the completed profile is also synchronized to `student_profile`.

## 健康检查

`GET /health`

返回服务状态、数据库、ML 服务、Redis、当前大模型提供方，以及星火/Qwen 配置状态。

## 认证

`POST /api/v1/auth/register`

```json
{
  "username": "teacher1",
  "password": "secret123",
  "display_name": "学生一",
  "role": "student"
}
```

公开注册始终落为 `student`，即使请求传入 `teacher` 或 `admin` 也不会获得权限。教师账号由管理员或初始化脚本预置；管理员使用 `scripts/reset_admin_password.py` 受控创建。

前端邮箱认证兼容接口为 `POST /api/auth/register`、`POST /api/auth/login` 和 `GET /api/auth/me`。

`POST /api/v1/auth/login`

```json
{
  "username": "teacher1",
  "password": "secret123"
}
```

`GET /api/v1/auth/me`

写入类接口建议携带：

```text
Authorization: Bearer <access_token>
```

## 课程与知识点

`GET /api/v1/courses`

查询课程列表。

`GET /api/v1/knowledge-points?course_id=1`

查询课程知识点。

`POST /api/v1/courses/{course_id}/resources/import`

教师或管理员导入课程资料。支持 `markdown`、`pdf_text`、`question_json`、`mistake_json`。导入会写入课程资源、资源切片或题库。

```json
{
  "filename": "cnn.md",
  "source_type": "markdown",
  "content": "# CNN 入门\nCNN 包含卷积、池化和特征图。"
}
```

`GET /api/v1/import-jobs/{job_id}`

查询导入任务状态。

`GET /api/v1/courses/{course_id}/resources`

查询课程资源。

`GET /api/v1/courses/{course_id}/resources/{resource_id}` 读取指定课程已发布的材料，返回标题、类型和正文。测评结果中的 `recommended_resources` 提供这个接口的位置以及课程和材料的 ID。

`GET /api/v1/courses/{course_id}/questions`

教师或管理员查询完整课程题库。响应包含标准答案，不向学生端开放。

`GET /api/v1/courses/{course_id}/assessment/questions`

学生登录后获取题面、知识点、题型、难度与选项。默认 `mode=graded` 获取可自动判分的选择题和判断题；`mode=reference` 获取简答自评题。服务结合个人错题、薄弱点、待学节点与练习次数选题。同知识点订正优先提供未作答的变式题。提交前的响应不含参考答案。

| 查询参数 | 用途 |
| --- | --- |
| `limit` | 请求题数，允许 1–20，默认 5。返回数量以该课程实际题库为准。 |
| `path_id` | 可选，指定本人所属的路径。已绑定课程的路径必须与 URL 中的课程一致。 |
| `retry_question_id` | 可选，指定本人在该课程的历史错题，获取同知识点练习。缺少知识点标签的旧题会返回原题。 |

## 学习画像

`POST /api/v1/profile/analyze`

请求示例：

```json
{
  "user_id": 1,
  "text": "我是软件工程大二学生，正在学习人工智能，CNN比较薄弱，目标是准备期末考试"
}
```

返回字段包含：`major`、`grade`、`course`、`goal`、`weak_points`、`preference`、`cognitive_style`、`knowledge_level`。

## 资源生成

`POST /api/v1/resources/generate`

支持资源类型：

`lecture`、`mind_map`、`exercise`、`reading`、`code_example`、`video_script`

请求示例：

```json
{
  "user_id": 1,
  "course_id": 1,
  "topic": "CNN",
  "weak_points": ["卷积", "池化"],
  "resource_types": ["lecture", "exercise", "code_example"]
}
```

## 学习路径规划

`POST /api/v1/paths/plan`

请求示例：

```json
{
  "user_id": 1,
  "course_id": 1,
  "goal": "准备人工智能期末考试",
  "weak_points": ["CNN", "反向传播"],
  "resource_ids": [1, 2]
}
```

## 智能辅导

同步接口 `POST /api/v1/tutor/ask` 返回完整 JSON。实时接口 `POST /api/v1/tutor/ask/stream` 接受相同请求，返回 UTF-8 的 `application/x-ndjson`，每行一个事件。两者都先验证 Bearer 登录令牌。未登录或令牌失效时返回 HTTP 401，即使导师开关已关闭。已登录时会校验平台开关和请求中的账户归属，再验证课程并开始检索；`course_id` 将检索范围限定在选定课程。

```json
{"course_id":1,"question":"CNN 里的卷积核为什么能提取特征？","history":[]}
```

| 事件 | 字段 | 含义 |
| --- | --- | --- |
| `status` | `stage: retrieving` | 开始检索课程依据 |
| `status` | `stage: retrieved`、`count` | 已完成检索，返回匹配的证据条数 |
| `status` | `stage: generating` | 正在请求在线讲解 |
| `delta` | `text` | 可以显示的讲解文本。资料问答在核验引文后输出，普通对话按句段输出 |
| `status` | `stage: local` | 使用本地教学模板，将完整结果一次返回 |
| `done` | `result` | 完整响应，结构与同步接口一致，包含讲解、依据和生成模式 |
| `error` | `message` | 生成期间中断，当前回合未完成 |

客户端按行解析网络字节流，收到 `done` 后以 `result` 为最终讲解。未登录、无权访问、课程不存在或导师关闭时，在开始输出前返回相应 HTTP 错误。在线服务在输出前不可用时可回落到本地模板；已输出部分讲解后中断会返回 `error`。用户可中止请求；后端仅在得到完整回答后将学生提问和导师回复一起写入数据库。

在线模式从提供方读取 `choices[0].delta.content`。资料问答把答复中的引用编号关联到 `evidence[].citation_id`，引文取自对应资料的原文。课程正文中的 `quote_start` 和 `quote_end` 是以 Unicode 码点计数的半开区间。学生可以点击引用打开资料并定位该段。复合问题可以部分作答，已核实的事实附有各自的引用，缺少依据的字段单独说明。所有字段均缺少可核实的依据时，`grounded` 为 `false`。调用方可通过 `generation_meta.fallback_used` 判断是否启用了本地模式。[通义千问流式输出](https://help.aliyun.com/zh/model-studio/stream) · [星火 HTTP 接口](https://www.xfyun.cn/doc/spark/HTTP%E8%B0%83%E7%94%A8%E6%96%87%E6%A1%A3.html)

### 学习对话记录

`GET /api/v1/tutor/turns/{turn_id}/citations/{citation_id}` 返回本人对话保存的课程引文。资料更新后，`archived` 表示当时引用的版本已经归档，阅读器仍可展示原摘录。清空该回合后，引文接口返回 404。

登录后，`GET /api/v1/tutor/history?course_id=1` 返回本账号指定课程最近 20 个已完成回合，按时间从早到晚排列。省略 `course_id` 读取“全部课程”讨论区，该讨论区单独保存自由提问。每个 `items[]` 包含 `id`、`created_at`、`question` 和 `result`。后者与同步回答及流式 `done.result` 相同，含 `turn_id`、完整引用、讲解、学习提示与生成信息。来源在完成回答时存档。

接口同时返回 `user_id`、`revision` 和 `legacy_messages`。早期服务器消息缺少课程和来源，仅在自由讨论区按原样展示最近 40 条。本浏览器保存的旧版课程对话在原账号和讨论范围下单独展示。未发送的问题保存在本标签页。

`DELETE /api/v1/tutor/history?course_id=1` 清空本账号该讨论区的全部回合和关联消息，返回新的 `revision`。清空自由讨论区也会清除本账号的早期无课程导师消息。读取和清空在暂停导师提问时仍可用。提问可传入刚读取的 `history_revision`，若讨论区已清空则返回 HTTP 409。生成期间发生清空时，流以 `error` 结束。重新回答时附带原 `replace_turn_id` 和相同问题，完成后原位更新答案与引用。

## 学习效果评估

`POST /api/v1/evaluations/submit`

请求示例：

```json
{
  "user_id": 1,
  "path_id": 1,
  "answers": [
    {"question_id": 1, "answer": "true", "elapsed_seconds": 12}
  ],
  "completed_resource_count": 3,
  "study_minutes": 120
}
```

提交需要登录。每道题提交一次，必须来自同一课程。浏览器记录每道题的可见作答时间，包括回看题目的时间。提交必须带有至少一条逐题作答，成绩由服务端据题库计算。只有汇总数字的旧请求返回 422；已有成绩仍可查询。

系统在同一个数据库事务中保存作答、反馈、更新后的画像与测评记录。返回的 `adaptation` 包含本次策略、掌握度前后变化、待学安排与推荐材料。启用 ML 时，后端向 `POST /feedback` 发送课程图谱、学生以往掌握度和各知识点得分，并传入 `path_only: true` 计算画像和计划。调用失败时使用本地确定性规则。单独请求 ML 的 `POST /path` 只做路径规划。

`POST /api/v1/evaluations/{evaluation_id}/apply` 将这次测评的建议应用到本人的学习路径，返回更新后的 `adaptation`，其中 `applied` 为 `true`。已完成的节点保留位置和进度，剩余节点按当前状态调整。需要专项补习且没有匹配节点时，会增加一个复习节点。重复应用同一建议会返回已有结果；路径已全部完成、存在更新的测评或未关联路径时返回 HTTP 409。

- `GET /api/v1/evaluations/history`：当前学生最近的已评分测评 `items` 和简答作答 `reference_items`。混合提交按客观题统计总数与正确率，简答只返回自评要点。只提交简答时，`evaluation_id`、`score`、`accuracy`、`mastery_score` 均为 `null`，作答保存到本人的自评记录。历史已评分测评沿用提交时保存的结果。
- `GET /api/v1/evaluations/{evaluation_id}`：评测详情，只允许本人或管理员读取。

## 问题反馈与后台配置

- `POST /api/feedback`：匿名或登录用户提交问题反馈，内容真实入库。
- `GET /admin/feedback`：管理员分页筛选反馈。
- `PUT /admin/feedback/{feedback_id}/status`：更新处理状态。
- `DELETE /admin/feedback/{feedback_id}`：删除反馈。
- `GET /admin/settings`、`PUT /admin/settings`：读取和持久化平台设置。

以上 `/admin` 接口均要求有效管理员 Bearer Token。

## 一键学习流程

`POST /api/v1/learning/start`

该接口串联：

ProfileAgent -> DiagnosisAgent -> ResourceAgent -> ReviewAgent -> PlannerAgent

启用 LearnPilot AI ML 服务后，`/api/v1/learning/start` 会优先调用 ML 服务 `/recommend`。前端请求结构不变，主后端会自动查询 `student_profile`、`student_weakness`、`knowledge_point`、`course_resource`，并转换为 ML 所需的 `student`、`resources`、`knowledge_graph` 和 `course_context`。

ML 返回的 `profile`、`recommendations`、`learning_path`、`generated_cards/resources`、`agent_traces` 会被映射为当前主后端响应结构并落库；如果 ML 服务不可用，会自动回退到本地 Agent 流程。如果 ML 只返回部分字段，后端只补齐缺失资源或路径，不会丢弃已返回的 ML 结果。

请求示例：

```json
{
  "user_id": 1,
  "course_id": 1,
  "requirement": "我是软件工程大二学生，正在学习人工智能，CNN比较薄弱，目标是准备期末考试"
}
```

## 主后端与 ML 服务启动顺序

默认端口：

- LearnPilot AI ML 服务：`http://127.0.0.1:8000`
- 当前主后端：`http://127.0.0.1:8001`

`.env` 配置：

```env
APP_PORT=8001
ML_SERVICE_URL=http://127.0.0.1:8000
USE_ML_SERVICE=true
ML_SERVICE_TIMEOUT_SECONDS=15
```

启动顺序：

1. 启动 MySQL。
2. 启动 LearnPilot AI ML 服务。
3. 启动当前主后端：

```powershell
uvicorn backend.app.main:app --reload --host 127.0.0.1 --port 8001
```

联调验证：

```powershell
Invoke-RestMethod -Method Post `
  -Uri http://127.0.0.1:8001/api/v1/learning/start `
  -ContentType "application/json" `
  -Body '{"user_id":1,"course_id":1,"requirement":"我是软件工程大二学生，CNN比较薄弱，想准备期末考试"}'
```

响应中的资源应来自后端 `course_resource` 经过 ML 推荐/生成后的结果，而不是 ML 默认 Python demo 数据。

## Docker 生产部署

推荐使用根目录 `docker-compose.yml`：

```powershell
Copy-Item .env.example .env
docker compose up --build
```

服务：

- `backend`: `http://127.0.0.1:8001`
- `ml-service`: `http://127.0.0.1:8000`
- `mysql`: `3306`
- `redis`: `6379`
- `worker`: RQ worker，用于导入、训练、批处理等长任务扩展。
- `web`: `http://127.0.0.1:8080`
