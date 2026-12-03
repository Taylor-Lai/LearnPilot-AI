# LearnPilot Web

Web 是 Vue 3 单页应用，提供学生画像、学习路径、多智能体资源生成、资源中心、智能辅导、学习评估和管理后台。前端只访问 Backend，不直接调用 ML Service，也不在浏览器中保存评测标准答案或服务密钥。

## 代码结构

```text
web/
├─ src/
│  ├─ api/          Backend 接口适配
│  ├─ components/   通用界面组件
│  ├─ router/       路由与权限守卫
│  ├─ stores/       用户会话状态
│  ├─ styles/       主题、令牌与布局
│  ├─ utils/        领域数据转换
│  └─ views/        学生端和管理端页面
├─ public/          静态资源
├─ nginx.conf       Docker 同源反向代理
└─ package.json     依赖与命令
```

## 本地开发

```powershell
cd web
npm ci
npm run dev
```

开发地址默认是 <http://127.0.0.1:5173>。Vite 将业务请求代理到 `http://127.0.0.1:8001`；如需修改，复制 `.env.example` 为 `.env.local` 并设置 `VITE_DEV_API_TARGET`。

Docker Compose 使用 Nginx 将 `/api`、`/resources`、`/admin`、`/path`、`/profile`、`/profile-builder` 和 `/producer` 同源代理到 Backend，因此 `VITE_API_BASE_URL` 保持为空。

## 验证

```powershell
npm run lint
npm run test:unit
npm run build
npx playwright install chromium
npm run test:e2e
```

浏览器回归会启动独立 Vite 服务、离线 FastAPI 和临时 SQLite 数据库。默认使用仓库根目录的 `.venv` 或 PATH 中的 Python，可用 `LEARNPILOT_TEST_PYTHON` 指定已安装后端依赖的解释器。已有本机 Chrome 时，设置 `PLAYWRIGHT_CHANNEL=chrome` 可跳过 Chromium 下载。

公开课程目录与知识卡在构建时从后端课程种子提取，构建上下文为仓库根目录。设计依据见[产品调研记录](../docs/product-research.md)。

接口定义见[统一 API 参考](../docs/api-reference.md)，整体服务边界见[工程架构](../docs/architecture.md)。
