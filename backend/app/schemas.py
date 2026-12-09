from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.models import DocumentStatus


class KnowledgeBaseCreate(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    description: str = Field(default="", max_length=500)
    chunk_size: int = Field(default=500, ge=100, le=4000)
    chunk_overlap: int = Field(default=80, ge=0)

    @model_validator(mode="after")
    def validate_overlap(self):
        if self.chunk_overlap >= self.chunk_size:
            raise ValueError("重叠长度必须小于分块大小")
        return self


class KnowledgeBaseUpdate(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    description: str = Field(default="", max_length=500)
    chunk_size: int = Field(ge=100, le=4000)
    chunk_overlap: int = Field(ge=0)

    @model_validator(mode="after")
    def validate_overlap(self):
        if self.chunk_overlap >= self.chunk_size:
            raise ValueError("重叠长度必须小于分块大小")
        return self


class KnowledgeBaseOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    name: str
    description: str
    chunk_size: int
    chunk_overlap: int
    embedding_model: str
    document_count: int = 0
    created_at: datetime
    updated_at: datetime


class DocumentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    knowledge_base_id: str
    filename: str
    content_type: str
    size: int
    status: DocumentStatus
    error_message: str
    chunk_count: int
    created_at: datetime
    updated_at: datetime


class Citation(BaseModel):
    vector_id: str
    knowledge_base_id: str
    document_id: str
    document_name: str
    chunk_index: int
    content: str
    score: float
    vector_score: float


class ChatSessionCreate(BaseModel):
    title: str = Field(default="新会话", max_length=100)
    knowledge_base_ids: list[str] = Field(default_factory=list, max_length=20)


class ChatSessionUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=100)
    knowledge_base_ids: list[str] | None = Field(default=None, max_length=20)


class ChatSessionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    title: str
    knowledge_base_ids: list[str]
    created_at: datetime
    updated_at: datetime


class ChatMessageOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    session_id: str
    role: Literal["user", "assistant"]
    content: str
    citations: list[Citation] = Field(default_factory=list)
    created_at: datetime


class ChatSessionDetail(ChatSessionOut):
    messages: list[ChatMessageOut]


class ChatRequest(BaseModel):
    query: str = Field(min_length=1, max_length=10000)
    knowledge_base_ids: list[str] = Field(min_length=1, max_length=20)
    top_k: int = Field(default=5, ge=1, le=20)
    candidate_k: int = Field(default=20, ge=1, le=100)
    score_threshold: float = Field(default=0.0, ge=-1.0, le=1.0)
    use_rerank: bool = True
