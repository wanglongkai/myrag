# MyRAG

基于 React、FastAPI、MySQL 和 Chroma 的通用知识库问答系统。前端、业务后端和算法服务可独立部署。

## 功能

- 知识库增删改查及独立向量 Collection
- PDF、DOCX、TXT、Markdown 上传、解析、分块和异步索引
- 文档状态、失败原因、删除及重新索引
- 单库或跨库检索、Top K、相似度阈值配置
- OpenAI 兼容生成与 Embedding 接口
- Jina 兼容 Rerank，失败时自动降级为向量排序
- 多轮问题改写、SSE 流式回答、引用原文
- 会话新建、重命名、删除及历史持久化
- 无可靠检索结果时拒答

## 环境准备

- Python 3.11+（推荐 3.12）
- Node.js 20+
- MySQL 8+，创建 `utf8mb4` 数据库
- 可通过 HTTP 访问的 Chroma 服务

项目不部署 MySQL 和 Chroma，请先在对应实例中创建数据库和账号。本地开发可将 Chroma 启动在 `8100` 端口，避免与后端 `8000` 冲突：

```powershell
chroma run --host 0.0.0.0 --port 8100 --path ./data/chroma
```

默认端口约定：业务后端 `8000`、算法服务 `8001`、Chroma `8100`。

## 算法服务

```powershell
cd algorithm
Copy-Item .env.example .env
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
uvicorn app.main:app --host 0.0.0.0 --port 8001
```

在 `.env` 中配置 Chroma、生成模型和 Embedding 模型。Rerank 为可选项；`RERANK_BASE_URL` 可填写 Jina 兼容服务根地址，或完整的 `/rerank`、`/reranks` 地址。阿里百炼的 Rerank 地址为 `https://dashscope.aliyuncs.com/compatible-api/v1/reranks`。

## 业务后端

```powershell
cd backend
Copy-Item .env.example .env
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
alembic upgrade head
uvicorn app.main:app --host 0.0.0.0 --port 8000
```

`ALGORITHM_BASE_URL` 必须指向算法服务。上传文件保存在 `UPLOAD_DIR`，生产部署时应挂载持久化磁盘。

## 前端

```powershell
cd frontend
Copy-Item .env.example .env
npm install
npm run dev
```

开发服务器位于 `http://localhost:5173`，并将 `/api` 代理到 `http://localhost:8000`。如后端地址不同，请修改 `vite.config.ts` 的代理配置。

## Docker 独立部署

三个目录均可单独构建：

```powershell
docker build -t myrag-algorithm ./algorithm
docker build -t myrag-backend ./backend
docker build -t myrag-frontend ./frontend
```

运行算法和后端时通过 `--env-file` 传入配置；多机部署时，配置中的 `localhost` 应替换为对应机器的可访问地址。后端需挂载 `UPLOAD_DIR` 到持久卷。

前端容器通过 `BACKEND_URL` 配置业务后端地址：

```powershell
docker run -p 8080:80 -e BACKEND_URL=http://backend-host:8000 myrag-frontend
```

Nginx 已关闭 `/api` 的代理缓冲，以支持 SSE 流式响应。

## API 与验证

- 后端文档：`http://localhost:8000/docs`
- 算法文档：`http://localhost:8001/docs`
- 健康检查：两个 Python 服务均提供 `/health`

```powershell
# 在各自目录的虚拟环境中执行
pytest

# 前端类型检查与构建
cd frontend
npm run build
```

端到端问答需要有效的模型 API 配置，以及可访问的 MySQL、Chroma 实例。
