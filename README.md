# MyRAG

基于 React、FastAPI、LlamaIndex、MySQL 和 Chroma 的通用知识库问答系统。前端、业务后端和算法服务可独立部署。

## 功能

- 知识库增删改查及独立向量 Collection
- PDF、DOCX、TXT、Markdown 上传、解析、分块和异步索引；原文件按知识库 ID、文档 UUID 分目录保存并保留原文件名
- 文档状态、失败原因、删除及重新索引
- 单库或跨库检索、Top K、相似度阈值配置
- 基于 LlamaIndex 的文档节点、字符分块、向量索引和检索，生成与 Embedding 使用 OpenAI 兼容接口
- Rerank，失败时自动降级为向量排序
- 多轮问题改写、SSE 流式回答、引用原文
- 会话新建、重命名、删除及历史持久化
- 无可靠检索结果时拒答

## 环境准备

- Python 3.11+（推荐 3.12）
- Node.js 20+
- MySQL 8+，创建 `utf8mb4` 数据库
- 可通过 HTTP 访问的 Chroma 服务

默认端口约定：业务后端 `8000`、算法服务 `8001`、Chroma `8100`。

## 向量数据库

```powershell
cd algorithm
Copy-Item .env.example .env
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
chroma run --host 0.0.0.0 --port 8100 --path ./chromadb/chroma
```

## 算法服务

```powershell
cd algorithm
.\.venv\Scripts\Activate.ps1
uvicorn app.main:app --host 0.0.0.0 --port 8001
```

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

## 前端

```powershell
cd frontend
Copy-Item .env.example .env
npm install
npm run dev
```
