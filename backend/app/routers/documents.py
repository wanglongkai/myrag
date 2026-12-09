import uuid
from pathlib import Path

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, UploadFile
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import get_db
from app.models import Document, DocumentStatus, KnowledgeBase
from app.schemas import DocumentOut
from app.services.algorithm import AlgorithmError, algorithm_client
from app.services.tasks import process_document

router = APIRouter(prefix="/api", tags=["documents"])
settings = get_settings()
SUPPORTED_EXTENSIONS = {".pdf", ".docx", ".txt", ".md"}


@router.get(
    "/knowledge-bases/{knowledge_base_id}/documents", response_model=list[DocumentOut]
)
def list_documents(knowledge_base_id: str, db: Session = Depends(get_db)):
    if not db.get(KnowledgeBase, knowledge_base_id):
        raise HTTPException(status_code=404, detail="知识库不存在")
    return (
        db.query(Document)
        .filter(Document.knowledge_base_id == knowledge_base_id)
        .order_by(Document.created_at.desc())
        .all()
    )


@router.post(
    "/knowledge-bases/{knowledge_base_id}/documents",
    response_model=DocumentOut,
    status_code=202,
)
async def upload_document(
    knowledge_base_id: str,
    background_tasks: BackgroundTasks,
    file: UploadFile,
    db: Session = Depends(get_db),
):
    knowledge_base = db.get(KnowledgeBase, knowledge_base_id)
    if not knowledge_base:
        raise HTTPException(status_code=404, detail="知识库不存在")
    filename = Path((file.filename or "").replace("\\", "/")).name.strip()
    extension = Path(filename).suffix.lower()
    if extension not in SUPPORTED_EXTENSIONS:
        raise HTTPException(status_code=400, detail="仅支持 PDF、DOCX、TXT、Markdown 文件")
    if len(filename) > 255:
        raise HTTPException(status_code=400, detail="文件名不能超过 255 个字符")

    document_id = str(uuid.uuid4())
    directory = settings.upload_path / knowledge_base_id / document_id
    directory.mkdir(parents=True, exist_ok=True)
    file_path = directory / filename
    max_bytes = settings.max_file_size_mb * 1024 * 1024
    size = 0
    try:
        with file_path.open("wb") as target:
            while content := await file.read(1024 * 1024):
                size += len(content)
                if size > max_bytes:
                    raise HTTPException(
                        status_code=413,
                        detail=f"文件不能超过 {settings.max_file_size_mb} MB",
                    )
                target.write(content)
    except Exception:
        file_path.unlink(missing_ok=True)
        raise
    if size == 0:
        file_path.unlink(missing_ok=True)
        raise HTTPException(status_code=400, detail="不能上传空文件")

    document = Document(
        id=document_id,
        knowledge_base_id=knowledge_base_id,
        filename=filename,
        file_path=str(file_path),
        content_type=file.content_type or "",
        size=size,
        status=DocumentStatus.PENDING,
    )
    db.add(document)
    db.commit()
    db.refresh(document)
    background_tasks.add_task(process_document, document.id)
    return document


@router.post("/documents/{document_id}/reindex", response_model=DocumentOut, status_code=202)
def reindex_document(
    document_id: str,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
):
    document = db.get(Document, document_id)
    if not document:
        raise HTTPException(status_code=404, detail="文档不存在")
    if document.status in (DocumentStatus.PENDING, DocumentStatus.PROCESSING):
        raise HTTPException(status_code=409, detail="文档正在等待或处理中，请勿重复提交")
    if not Path(document.file_path).is_file():
        raise HTTPException(status_code=410, detail="原始文件已丢失，请重新上传")
    document.status = DocumentStatus.PENDING
    document.error_message = ""
    db.commit()
    background_tasks.add_task(process_document, document.id)
    return document


@router.delete("/documents/{document_id}", status_code=204)
async def delete_document(document_id: str, db: Session = Depends(get_db)):
    document = db.get(Document, document_id)
    if not document:
        raise HTTPException(status_code=404, detail="文档不存在")
    if document.status in (DocumentStatus.PENDING, DocumentStatus.PROCESSING):
        raise HTTPException(status_code=409, detail="文档正在等待或处理中，请稍后删除")
    try:
        await algorithm_client.delete_document(document.knowledge_base_id, document.id)
    except AlgorithmError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    file_path = document.file_path
    db.delete(document)
    db.commit()
    Path(file_path).unlink(missing_ok=True)
