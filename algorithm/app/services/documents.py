import re
import uuid
from io import BytesIO
from pathlib import Path

from docx import Document as DocxDocument
from llama_index.core import Document
from llama_index.core.node_parser import SentenceSplitter
from llama_index.core.schema import TextNode
from pypdf import PdfReader

SUPPORTED_EXTENSIONS = {".pdf", ".docx", ".txt", ".md"}


class DocumentParseError(ValueError):
    pass


def parse_document(filename: str, data: bytes) -> str:
    extension = Path(filename).suffix.lower()
    if extension not in SUPPORTED_EXTENSIONS:
        raise DocumentParseError("仅支持 PDF、DOCX、TXT、Markdown 文件")

    try:
        if extension == ".pdf":
            text = _parse_pdf(data)
        elif extension == ".docx":
            text = _parse_docx(data)
        else:
            text = _decode_text(data)
    except DocumentParseError:
        raise
    except Exception as exc:
        raise DocumentParseError(f"文档解析失败：{exc}") from exc

    text = _clean_text(text)
    if not text:
        raise DocumentParseError("文档中未提取到可用文本；扫描件请先进行 OCR")
    return text


def create_nodes(
    text: str,
    knowledge_base_id: str,
    document_id: str,
    document_name: str,
    chunk_size: int,
    chunk_overlap: int,
) -> list[TextNode]:
    document = Document(id_=document_id, text=text)
    splitter = SentenceSplitter(
        chunk_size=chunk_size,
        chunk_overlap=chunk_overlap,
        tokenizer=list,
        include_metadata=False,
        include_prev_next_rel=False,
    )
    result: list[TextNode] = []
    for node in splitter.get_nodes_from_documents([document], show_progress=False):
        content = node.get_content().strip()
        if not content:
            continue
        chunk_index = len(result)
        node.text = content
        node.id_ = str(uuid.uuid5(uuid.NAMESPACE_URL, f"myrag:{document_id}:{chunk_index}"))
        node.metadata.update(
            {
                "knowledge_base_id": knowledge_base_id,
                "document_id": document_id,
                "document_name": document_name,
                "chunk_index": chunk_index,
            }
        )
        result.append(node)
    return result


def _parse_pdf(data: bytes) -> str:
    reader = PdfReader(BytesIO(data))
    if reader.is_encrypted:
        raise DocumentParseError("暂不支持加密 PDF")
    pages = [page.extract_text() or "" for page in reader.pages]
    return "\n\n".join(pages)


def _parse_docx(data: bytes) -> str:
    document = DocxDocument(BytesIO(data))
    parts = [paragraph.text for paragraph in document.paragraphs]
    for table in document.tables:
        for row in table.rows:
            parts.append("\t".join(cell.text for cell in row.cells))
    return "\n".join(parts)


def _decode_text(data: bytes) -> str:
    for encoding in ("utf-8-sig", "gb18030"):
        try:
            return data.decode(encoding)
        except UnicodeDecodeError:
            continue
    raise DocumentParseError("文本文件需使用 UTF-8 或 GB18030 编码")


def _clean_text(text: str) -> str:
    text = text.replace("\x00", "").replace("\r\n", "\n").replace("\r", "\n")
    lines = [re.sub(r"[ \t]+", " ", line).strip() for line in text.split("\n")]
    return re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).strip()
