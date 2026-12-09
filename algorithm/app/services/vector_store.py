import re
from typing import Any

import chromadb
from chromadb.errors import NotFoundError

from app.config import Settings


class VectorStore:
    def __init__(self, settings: Settings):
        self.settings = settings
        self._client: chromadb.HttpClient | None = None

    @property
    def client(self) -> chromadb.HttpClient:
        if self._client is None:
            self._client = chromadb.HttpClient(
                host=self.settings.chroma_host,
                port=self.settings.chroma_port,
                ssl=self.settings.chroma_ssl,
                tenant=self.settings.chroma_tenant,
                database=self.settings.chroma_database,
            )
        return self._client

    @staticmethod
    def collection_name(knowledge_base_id: str) -> str:
        normalized = re.sub(r"[^a-zA-Z0-9_-]", "", knowledge_base_id)
        return f"kb_{normalized}"

    def replace_document(
        self,
        knowledge_base_id: str,
        document_id: str,
        document_name: str,
        chunks: list[str],
        embeddings: list[list[float]],
        vector_ids: list[str],
    ) -> None:
        collection = self.client.get_or_create_collection(
            name=self.collection_name(knowledge_base_id),
            metadata={"hnsw:space": "cosine"},
        )
        collection.delete(where={"document_id": document_id})
        collection.add(
            ids=vector_ids,
            embeddings=embeddings,
            documents=chunks,
            metadatas=[
                {
                    "knowledge_base_id": knowledge_base_id,
                    "document_id": document_id,
                    "document_name": document_name,
                    "chunk_index": index,
                }
                for index in range(len(chunks))
            ],
        )

    def delete_document(self, knowledge_base_id: str, document_id: str) -> None:
        try:
            collection = self.client.get_collection(self.collection_name(knowledge_base_id))
        except NotFoundError:
            return
        collection.delete(where={"document_id": document_id})

    def delete_knowledge_base(self, knowledge_base_id: str) -> None:
        try:
            self.client.delete_collection(self.collection_name(knowledge_base_id))
        except NotFoundError:
            return

    def search(
        self,
        knowledge_base_id: str,
        query_embedding: list[float],
        candidate_k: int,
        score_threshold: float,
    ) -> list[dict[str, Any]]:
        try:
            collection = self.client.get_collection(self.collection_name(knowledge_base_id))
        except NotFoundError:
            return []
        if collection.count() == 0:
            return []

        results = collection.query(
            query_embeddings=[query_embedding],
            n_results=min(candidate_k, collection.count()),
            include=["documents", "metadatas", "distances"],
        )
        citations: list[dict[str, Any]] = []
        ids = results.get("ids") or [[]]
        documents = results.get("documents") or [[]]
        metadatas = results.get("metadatas") or [[]]
        distances = results.get("distances") or [[]]
        for vector_id, document, metadata, distance in zip(
            ids[0], documents[0], metadatas[0], distances[0], strict=False
        ):
            vector_score = 1.0 - float(distance)
            if vector_score < score_threshold or not document or not metadata:
                continue
            citations.append(
                {
                    "vector_id": vector_id,
                    "knowledge_base_id": str(metadata["knowledge_base_id"]),
                    "document_id": str(metadata["document_id"]),
                    "document_name": str(metadata["document_name"]),
                    "chunk_index": int(metadata["chunk_index"]),
                    "content": document,
                    "score": vector_score,
                    "vector_score": vector_score,
                }
            )
        return citations
