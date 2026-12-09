import logging

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import StreamingResponse
from openai import OpenAIError
from starlette.concurrency import run_in_threadpool

from app.config import get_settings
from app.schemas import (
    GenerateRequest,
    IndexChunk,
    IndexResponse,
    RetrieveRequest,
    RetrieveResponse,
)
from app.services.documents import DocumentParseError, create_nodes, parse_document
from app.services.generation import GenerationService
from app.services.reranker import Reranker
from app.services.vector_store import VectorStore

settings = get_settings()
logger = logging.getLogger(__name__)
app = FastAPI(title=settings.app_name, version="1.0.0")
generation_service = GenerationService(settings)
reranker = Reranker(settings)
vector_store = VectorStore(settings)


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok", "service": "algorithm"}


@app.post("/internal/v1/documents/index", response_model=IndexResponse)
async def index_document(
    knowledge_base_id: str = Form(...),
    document_id: str = Form(...),
    chunk_size: int = Form(settings.default_chunk_size),
    chunk_overlap: int = Form(settings.default_chunk_overlap),
    file: UploadFile = File(...),
) -> IndexResponse:
    if chunk_size < 100 or chunk_size > 4000:
        raise HTTPException(status_code=400, detail="分块大小需在 100 到 4000 之间")
    if chunk_overlap < 0 or chunk_overlap >= chunk_size:
        raise HTTPException(status_code=400, detail="重叠长度必须大于等于 0 且小于分块大小")

    data = await file.read(50 * 1024 * 1024 + 1)
    if len(data) > 50 * 1024 * 1024:
        raise HTTPException(status_code=413, detail="文件不能超过 50 MB")
    try:
        text = parse_document(file.filename or "", data)
        nodes = create_nodes(
            text=text,
            knowledge_base_id=knowledge_base_id,
            document_id=document_id,
            document_name=file.filename or "未命名文档",
            chunk_size=chunk_size,
            chunk_overlap=chunk_overlap,
        )
    except DocumentParseError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    try:
        await run_in_threadpool(vector_store.replace_document, knowledge_base_id, document_id, nodes)
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except OpenAIError as exc:
        logger.exception("Embedding request failed")
        raise HTTPException(status_code=502, detail=f"Embedding 服务调用失败：{exc}") from exc
    except Exception as exc:
        logger.exception("Document indexing failed")
        raise HTTPException(status_code=503, detail=f"文档索引失败：{exc}") from exc

    return IndexResponse(
        document_id=document_id,
        knowledge_base_id=knowledge_base_id,
        embedding_model=settings.embedding_model,
        chunks=[
            IndexChunk(
                vector_id=node.node_id,
                chunk_index=int(node.metadata["chunk_index"]),
                content=node.get_content(),
                char_count=len(node.get_content()),
            )
            for node in nodes
        ],
    )


@app.delete("/internal/v1/documents/{document_id}", status_code=204)
def delete_document(document_id: str, knowledge_base_id: str) -> None:
    vector_store.delete_document(knowledge_base_id, document_id)


@app.delete("/internal/v1/knowledge-bases/{knowledge_base_id}", status_code=204)
def delete_knowledge_base(knowledge_base_id: str) -> None:
    vector_store.delete_knowledge_base(knowledge_base_id)


@app.post("/internal/v1/retrieve", response_model=RetrieveResponse)
async def retrieve(request: RetrieveRequest) -> RetrieveResponse:
    try:
        rewritten_query = await generation_service.rewrite_query(request.query, request.history)
    except Exception:
        rewritten_query = request.query

    try:
        citations = []
        for knowledge_base_id in dict.fromkeys(request.knowledge_base_ids):
            citations.extend(
                await vector_store.search(
                    knowledge_base_id=knowledge_base_id,
                    query=rewritten_query,
                    candidate_k=request.candidate_k,
                    score_threshold=request.score_threshold,
                )
            )
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except OpenAIError as exc:
        logger.exception("Retrieval embedding request failed")
        raise HTTPException(status_code=502, detail=f"Embedding 服务调用失败：{exc}") from exc
    except Exception as exc:
        logger.exception("Chroma retrieval failed")
        raise HTTPException(status_code=503, detail=f"Chroma 检索失败：{exc}") from exc

    rerank_used = False
    if citations:
        if request.use_rerank:
            citations, rerank_used = await reranker.rerank(
                rewritten_query, citations, request.top_k
            )
        else:
            citations = sorted(citations, key=lambda item: item.score, reverse=True)[: request.top_k]
    return RetrieveResponse(
        rewritten_query=rewritten_query,
        rerank_used=rerank_used,
        citations=citations,
    )


@app.post("/internal/v1/generate")
async def generate(request: GenerateRequest) -> StreamingResponse:
    return StreamingResponse(
        generation_service.stream_answer(request.query, request.history, request.citations),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
