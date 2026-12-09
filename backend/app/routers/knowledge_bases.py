from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Document, KnowledgeBase
from app.schemas import KnowledgeBaseCreate, KnowledgeBaseOut, KnowledgeBaseUpdate
from app.services.algorithm import AlgorithmError, algorithm_client

router = APIRouter(prefix="/api/knowledge-bases", tags=["knowledge-bases"])


def _serialize(knowledge_base: KnowledgeBase, document_count: int = 0) -> KnowledgeBaseOut:
    return KnowledgeBaseOut.model_validate(knowledge_base).model_copy(
        update={"document_count": document_count}
    )


@router.get("", response_model=list[KnowledgeBaseOut])
def list_knowledge_bases(db: Session = Depends(get_db)):
    knowledge_bases = db.query(KnowledgeBase).order_by(KnowledgeBase.created_at.desc()).all()
    counts = dict(
        db.query(Document.knowledge_base_id, func.count(Document.id))
        .group_by(Document.knowledge_base_id)
        .all()
    )
    return [_serialize(item, counts.get(item.id, 0)) for item in knowledge_bases]


@router.post("", response_model=KnowledgeBaseOut, status_code=201)
def create_knowledge_base(payload: KnowledgeBaseCreate, db: Session = Depends(get_db)):
    knowledge_base = KnowledgeBase(**payload.model_dump())
    knowledge_base.name = payload.name.strip()
    db.add(knowledge_base)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail="知识库名称已存在") from exc
    db.refresh(knowledge_base)
    return _serialize(knowledge_base)


@router.get("/{knowledge_base_id}", response_model=KnowledgeBaseOut)
def get_knowledge_base(knowledge_base_id: str, db: Session = Depends(get_db)):
    knowledge_base = db.get(KnowledgeBase, knowledge_base_id)
    if not knowledge_base:
        raise HTTPException(status_code=404, detail="知识库不存在")
    return _serialize(knowledge_base, len(knowledge_base.documents))


@router.put("/{knowledge_base_id}", response_model=KnowledgeBaseOut)
def update_knowledge_base(
    knowledge_base_id: str,
    payload: KnowledgeBaseUpdate,
    db: Session = Depends(get_db),
):
    knowledge_base = db.get(KnowledgeBase, knowledge_base_id)
    if not knowledge_base:
        raise HTTPException(status_code=404, detail="知识库不存在")
    for field, value in payload.model_dump().items():
        setattr(knowledge_base, field, value)
    knowledge_base.name = payload.name.strip()
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail="知识库名称已存在") from exc
    db.refresh(knowledge_base)
    return _serialize(knowledge_base, len(knowledge_base.documents))


@router.delete("/{knowledge_base_id}", status_code=204)
async def delete_knowledge_base(knowledge_base_id: str, db: Session = Depends(get_db)):
    knowledge_base = db.get(KnowledgeBase, knowledge_base_id)
    if not knowledge_base:
        raise HTTPException(status_code=404, detail="知识库不存在")
    if any(
        document.status in ("pending", "processing")
        for document in knowledge_base.documents
    ):
        raise HTTPException(status_code=409, detail="知识库中有文档正在等待或处理中，请稍后删除")
    try:
        await algorithm_client.delete_knowledge_base(knowledge_base_id)
    except AlgorithmError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    file_paths = [document.file_path for document in knowledge_base.documents]
    db.delete(knowledge_base)
    db.commit()
    for file_path in file_paths:
        Path(file_path).unlink(missing_ok=True)
