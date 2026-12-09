import pytest

from app.services.documents import DocumentParseError, parse_document, split_text


def test_parse_utf8_text():
    assert parse_document("notes.txt", "你好，MyRAG。".encode()) == "你好，MyRAG。"


def test_parse_empty_document_rejected():
    with pytest.raises(DocumentParseError, match="未提取到可用文本"):
        parse_document("empty.md", b" \n\n")


def test_split_text_with_overlap():
    chunks = split_text("第一段。" * 100, chunk_size=100, chunk_overlap=20)
    assert len(chunks) > 1
    assert all(len(chunk) <= 110 for chunk in chunks)
