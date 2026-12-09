from typing import Literal

from pydantic import BaseModel, Field


class ChatTurn(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(min_length=1)


class IndexChunk(BaseModel):
    vector_id: str
    chunk_index: int
    content: str
    char_count: int


class IndexResponse(BaseModel):
    document_id: str
    knowledge_base_id: str
    embedding_model: str
    chunks: list[IndexChunk]


class Citation(BaseModel):
    vector_id: str
    knowledge_base_id: str
    document_id: str
    document_name: str
    chunk_index: int
    content: str
    score: float
    vector_score: float


class RetrieveRequest(BaseModel):
    query: str = Field(min_length=1, max_length=10000)
    knowledge_base_ids: list[str] = Field(min_length=1, max_length=20)
    history: list[ChatTurn] = Field(default_factory=list)
    top_k: int = Field(default=5, ge=1, le=20)
    candidate_k: int = Field(default=20, ge=1, le=100)
    score_threshold: float = Field(default=0.0, ge=-1.0, le=1.0)
    use_rerank: bool = True


class RetrieveResponse(BaseModel):
    rewritten_query: str
    rerank_used: bool
    citations: list[Citation]


class GenerateRequest(BaseModel):
    query: str = Field(min_length=1, max_length=10000)
    history: list[ChatTurn] = Field(default_factory=list)
    citations: list[Citation] = Field(min_length=1)
