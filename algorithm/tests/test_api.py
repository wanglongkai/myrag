from fastapi.testclient import TestClient

from app.main import app


def test_health():
    with TestClient(app) as client:
        response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "service": "algorithm"}


def test_openapi_available():
    with TestClient(app) as client:
        response = client.get("/openapi.json")
    assert response.status_code == 200
    assert "/internal/v1/retrieve" in response.json()["paths"]


def test_index_chroma_error_is_readable(monkeypatch):
    async def embed(_):
        return [[0.1, 0.2, 0.3]]

    def fail_index(**_):
        raise ValueError('{"detail":"Not Found"}')

    monkeypatch.setattr("app.main.embedding_service.embed", embed)
    monkeypatch.setattr("app.main.vector_store.replace_document", fail_index)
    with TestClient(app) as client:
        response = client.post(
            "/internal/v1/documents/index",
            data={
                "knowledge_base_id": "test-kb",
                "document_id": "test-document",
                "chunk_size": "500",
                "chunk_overlap": "80",
            },
            files={"file": ("test.txt", b"MyRAG indexing test", "text/plain")},
        )
    assert response.status_code == 503
    assert "Chroma 写入失败" in response.json()["detail"]
    assert "Not Found" in response.json()["detail"]
