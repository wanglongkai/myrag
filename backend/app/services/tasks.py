import logging

from app.database import SessionLocal
from app.models import Document, DocumentChunk, DocumentStatus, KnowledgeBase
from app.services.algorithm import algorithm_client

logger = logging.getLogger(__name__)


async def process_document(document_id: str) -> None:
    db = SessionLocal()
    try:
        document = db.get(Document, document_id)
        if document is None:
            return
        document.status = DocumentStatus.PROCESSING
        document.error_message = ""
        db.commit()

        result = await algorithm_client.index_document(
            knowledge_base_id=document.knowledge_base_id,
            document_id=document.id,
            filename=document.filename,
            file_path=document.file_path,
            content_type=document.content_type,
            chunk_size=document.knowledge_base.chunk_size,
            chunk_overlap=document.knowledge_base.chunk_overlap,
        )
        db.query(DocumentChunk).filter(DocumentChunk.document_id == document.id).delete()
        for chunk in result["chunks"]:
            db.add(
                DocumentChunk(
                    vector_id=chunk["vector_id"],
                    document_id=document.id,
                    knowledge_base_id=document.knowledge_base_id,
                    chunk_index=chunk["chunk_index"],
                    content=chunk["content"],
                    char_count=chunk["char_count"],
                )
            )
        document.status = DocumentStatus.INDEXED
        document.chunk_count = len(result["chunks"])
        document.error_message = ""
        knowledge_base = db.get(KnowledgeBase, document.knowledge_base_id)
        if knowledge_base:
            knowledge_base.embedding_model = result["embedding_model"]
        db.commit()
    except Exception as exc:
        db.rollback()
        logger.exception("Document indexing failed: %s", document_id)
        document = db.get(Document, document_id)
        if document:
            document.status = DocumentStatus.FAILED
            document.error_message = str(exc)[:4000]
            document.chunk_count = 0
            db.commit()
    finally:
        db.close()
