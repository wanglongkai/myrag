import json
from collections.abc import AsyncIterator
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from app.database import SessionLocal, get_db
from app.models import ChatMessage, ChatSession, KnowledgeBase, utcnow
from app.schemas import (
    ChatRequest,
    ChatSessionCreate,
    ChatSessionDetail,
    ChatSessionOut,
    ChatSessionUpdate,
)
from app.services.algorithm import AlgorithmError, algorithm_client

router = APIRouter(prefix="/api/chat/sessions", tags=["chat"])


def sse_event(event_type: str, **payload: Any) -> str:
    return f"data: {json.dumps({'type': event_type, **payload}, ensure_ascii=False)}\n\n"


def _validate_knowledge_bases(db: Session, knowledge_base_ids: list[str]) -> list[str]:
    unique_ids = list(dict.fromkeys(knowledge_base_ids))
    if not unique_ids:
        return []
    count = db.query(KnowledgeBase).filter(KnowledgeBase.id.in_(unique_ids)).count()
    if count != len(unique_ids):
        raise HTTPException(status_code=400, detail="包含不存在的知识库，请刷新后重试")
    return unique_ids


@router.get("", response_model=list[ChatSessionOut])
def list_sessions(db: Session = Depends(get_db)):
    return db.query(ChatSession).order_by(ChatSession.updated_at.desc()).limit(100).all()


@router.post("", response_model=ChatSessionOut, status_code=201)
def create_session(payload: ChatSessionCreate, db: Session = Depends(get_db)):
    knowledge_base_ids = _validate_knowledge_bases(db, payload.knowledge_base_ids)
    session = ChatSession(
        title=payload.title.strip() or "新会话",
        knowledge_base_ids=knowledge_base_ids,
    )
    db.add(session)
    db.commit()
    db.refresh(session)
    return session


@router.get("/{session_id}", response_model=ChatSessionDetail)
def get_session(session_id: str, db: Session = Depends(get_db)):
    session = db.get(ChatSession, session_id)
    if not session:
        raise HTTPException(status_code=404, detail="会话不存在")
    return session


@router.patch("/{session_id}", response_model=ChatSessionOut)
def update_session(session_id: str, payload: ChatSessionUpdate, db: Session = Depends(get_db)):
    session = db.get(ChatSession, session_id)
    if not session:
        raise HTTPException(status_code=404, detail="会话不存在")
    if payload.title is not None:
        session.title = payload.title.strip()
    if payload.knowledge_base_ids is not None:
        session.knowledge_base_ids = _validate_knowledge_bases(db, payload.knowledge_base_ids)
    session.updated_at = utcnow()
    db.commit()
    db.refresh(session)
    return session


@router.delete("/{session_id}", status_code=204)
def delete_session(session_id: str, db: Session = Depends(get_db)):
    session = db.get(ChatSession, session_id)
    if not session:
        raise HTTPException(status_code=404, detail="会话不存在")
    db.delete(session)
    db.commit()


@router.post("/{session_id}/stream")
def stream_chat(session_id: str, request: ChatRequest, db: Session = Depends(get_db)):
    session = db.get(ChatSession, session_id)
    if not session:
        raise HTTPException(status_code=404, detail="会话不存在")
    knowledge_base_ids = _validate_knowledge_bases(db, request.knowledge_base_ids)
    if not knowledge_base_ids:
        raise HTTPException(status_code=400, detail="请至少选择一个知识库")

    history_rows = (
        db.query(ChatMessage)
        .filter(ChatMessage.session_id == session_id)
        .order_by(ChatMessage.created_at.desc())
        .limit(12)
        .all()
    )
    history = [
        {"role": message.role, "content": message.content}
        for message in reversed(history_rows)
    ]
    user_message = ChatMessage(session_id=session_id, role="user", content=request.query)
    db.add(user_message)
    session.knowledge_base_ids = knowledge_base_ids
    if session.title == "新会话":
        session.title = request.query.strip()[:40]
    session.updated_at = utcnow()
    db.commit()

    payload = request.model_dump()
    payload["knowledge_base_ids"] = knowledge_base_ids
    payload["history"] = history
    return StreamingResponse(
        _chat_events(session_id, request.query, history, payload),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


async def _chat_events(
    session_id: str,
    query: str,
    history: list[dict[str, str]],
    payload: dict[str, Any],
) -> AsyncIterator[str]:
    answer_parts: list[str] = []
    citations: list[dict[str, Any]] = []
    try:
        retrieval = await algorithm_client.retrieve(payload)
        citations = retrieval["citations"]
        yield sse_event(
            "retrieval",
            rewritten_query=retrieval["rewritten_query"],
            rerank_used=retrieval["rerank_used"],
            citations=citations,
        )

        if citations:
            async for event in algorithm_client.generate(
                {"query": query, "history": history, "citations": citations}
            ):
                event_type = event.get("type")
                if event_type == "token":
                    token = str(event.get("content", ""))
                    answer_parts.append(token)
                    yield sse_event("token", content=token)
                elif event_type == "error":
                    raise AlgorithmError(str(event.get("detail", "答案生成失败")))
                elif event_type == "done":
                    break
        else:
            answer_parts.append("抱歉，当前选择的知识库中没有找到足够相关的内容，无法可靠回答该问题。")
            yield sse_event("token", content=answer_parts[0])

        message_id = _save_assistant_message(
            session_id, "".join(answer_parts), citations
        )
        yield sse_event("done", session_id=session_id, message_id=message_id)
    except Exception as exc:
        yield sse_event("error", detail=str(exc))


def _save_assistant_message(
    session_id: str, content: str, citations: list[dict[str, Any]]
) -> str:
    db = SessionLocal()
    try:
        message = ChatMessage(
            session_id=session_id,
            role="assistant",
            content=content,
            citations=citations,
        )
        db.add(message)
        session = db.get(ChatSession, session_id)
        if session:
            session.updated_at = utcnow()
        db.commit()
        db.refresh(message)
        return message.id
    finally:
        db.close()
