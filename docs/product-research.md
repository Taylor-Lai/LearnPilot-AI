# 学习工作台产品调研与设计记录

2026 年 11 月 21 日。调研对象包括学习管理平台、互动练习产品、课程导师和基于资料的创作工具。以下依据产品团队的公开说明和帮助中心，记录可观察的学习流程。各平台自报的学习效果数字没有用于估算 LearnPilot 的效果。

| 产品 | 官方资料描述的学习动作 | LearnPilot 中的对应设计 |
| --- | --- | --- |
| Khan Academy | 学习队列按任务组织，仪表盘展示已练技能的掌握进度。 | 首页区分当前路径、实际完成记录与新用户起点。[学生仪表盘](https://support.khanacademy.org/hc/en-us/articles/46935588089997-How-do-I-use-the-student-dashboard-in-Khan-Academy) |
| Moodle | Dashboard 同时提供课程总览和近期活动时间线。 | 课程目录和个人路径各有入口。课程总览对访客开放，账户学习记录独立读取。[Dashboard](https://docs.moodle.org/en/Dashboard) |
| Duolingo | 单元内穿插针对以往错误的练习，也能回到已学单元。 | 路径保留完成节点，测评优先薄弱点，支持错题再练。[学习路径与练习](https://blog.duolingo.com/duolingo-101-how-to-learn-a-language-on-duolingo/) |
| Brilliant | 学生动手解题、查看可视化解释，逐步理解概念。 | 首页呈现可逐步迭代的梯度下降曲面。每次操作都计算新的位置和损失。[互动学习](https://brilliant.org/help/using-brilliant/how-do-i-get-started-on-brilliant/) |
| Quizlet | 同一学习集可以进行知识卡回忆，也可以进入正式测试。 | 章节知识卡支持先回忆再翻看。正式测评通过服务端出题与判分，练习答案保留在后端。[学习活动](https://help.quizlet.com/hc/zh-cn/articles/360030841732) |
| Coursera Coach | 学生在课程语境中回答引导问题，得到反馈并尝试下一步。 | 知识点可以预填到课程导师，学生自行发送、追问或回到原文。[引导式练习](https://blog.coursera.org/coursera-coach-leveraging-genai-to-empower-learners/) |
| Google NotebookLM | 笔记本按来源集合组织内容，聊天用于提问，Studio 汇总生成的材料。 | 课程导师展示回答对应的资料与摘录，生成工作室集中展示任务状态、结果和导出。[Google 产品说明](https://blog.google/innovation-and-ai/products/notebooklm-beginner-tips/) · [工作室与来源](https://support.google.com/gemininotebook/answer/16206563?hl=en-CA) |

## 在本项目里的取舍

- 首页展示课程、实测路径进度与可直接操作的实验。内置课程随应用分发，作者发布的课程从当前版本实时进入学习目录。
- Open edX Studio 将学生可见的已发布版本与作者正在修改的草稿分开，并提供预览。Canvas 支持查看修订并把历史页恢复成最新版本。LearnPilot 将这两种行为用于整门课，章节、资料、练习随同一次发布切换。[Open edX 发布状态](https://docs.openedx.org/en/latest/educators/references/course_development/unit_workflow_and_status.html) · [Canvas 页面历史](https://community.instructure.com/en/instructure/kb/articles/660960-how-do-i-view-the-history-of-a-page-in-a-course)
- 章节阅读位置保存在当前浏览器，登录账户的路径、画像和测评由服务端保存。访客试用、正式测评和只读复习之间有明确边界。
- 每次测评反馈由学生决定是否应用到路径，已经完成的学习记录保留。课程导师提供材料摘录，便于学生自行判断资料是否支持回答。
- 终端用户可直接看到生成中的状态、可用产物和可执行的恢复操作。使用本地模板、浏览器朗读和在线语音渲染时，分别呈现对应的能力状态。

## 产品成熟度和下一轮验收

赛题矩阵记录功能实现情况。判断是否适合长期运营，还需要在真实课程和目标部署环境收集以下证据。

| 优先验证的问题 | 当前证据 | 建议的验收方式 |
| --- | --- | --- |
| 学生学完后，能独立解决另一道题吗？ | 学习路径、作答、掌握度更新和复习建议已经贯通。随仓排序器的训练目标是参与度。 | 教师独立复核题目与答案，留出未向试用学生展示的迁移题。记录入学诊断和一周后复测的作答、参与人数与流失人数。对照不同起点学生的结果。 |
| 学生可以信任导师的解释吗？ | 导师支持查看来源、恢复历史和中断回答，模板及接口协议已有回归。 | 用真实课程问题在目标模型上逐条核对结论和出处。单列“材料里没有答案”的问题，并记录首段响应时长、生成失败率和单次成本。 |
| 学生忘记密码、后台任务停摆时，系统能恢复吗？ | 已有账号、任务状态、健康端点和 Compose 持久化卷，仓库内尚无完整的账号找回与备份恢复演练。 | 在预发布环境完成一次本人邮箱找回、一次备份还原和一次队列工作进程重启，核对学习记录、导出文件与积压任务。 |
| 不同学科的作者能持续维护课程吗？ | 普通账号可上传、改写、预览、发布和恢复课程历史。学习记录保留当时的题目。 | 让不同学科作者独立完成首课发布，观察材料提取、编题和发布检查在哪些地方需要帮助，并核对改版前后的学生体验。 |

产品面向个人、教师和学习小组。首轮试用可以并行选取计算机、数学和人文任务，分别观察首次测评完成率、学生是否回来复习、隔周新题表现。正式部署记录、教师复核和真实试用结果应分别保存。[学习数据口径](../ml/data/README.md) · [功能与交付验收矩阵](competition-requirements.md)
