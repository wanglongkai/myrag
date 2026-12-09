import math
import re

import chromadb
from chromadb.api.models.Collection import Collection
from chromadb.errors import NotFoundError
from llama_index.core import VectorStoreIndex
from llama_index.core.schema import TextNode
from llama_index.vector_stores.chroma import ChromaVectorStore

from app.config import Settings
from app.schemas import Citation
from app.services.embeddings import EmbeddingService


class VectorStore:
    def __init__(self, settings: Settings):
        self.settings = settings
        self.embedding_service = EmbeddingService(settings)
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

    def _collection(self, knowledge_base_id: str, create: bool = False) -> Collection:
        name = self.collection_name(knowledge_base_id)
        if create:
            return self.client.get_or_create_collection(
                name=name,
                metadata={"hnsw:space": "cosine"},
            )
        return self.client.get_collection(name)

    def _index(self, collection: Collection) -> VectorStoreIndex:
        vector_store = ChromaVectorStore(chroma_collection=collection)
        return VectorStoreIndex.from_vector_store(
            vector_store,
            embed_model=self.embedding_service.model,
        )

    def replace_document(
        self,
        knowledge_base_id: str,
        document_id: str,
        nodes: list[TextNode],
    ) -> None:
        collection = self._collection(knowledge_base_id, create=True)
        collection.delete(where={"document_id": document_id})
        self._index(collection).insert_nodes(nodes)

    def delete_document(self, knowledge_base_id: str, document_id: str) -> None:
        try:
            collection = self._collection(knowledge_base_id)
        except NotFoundError:
            return
        collection.delete(where={"document_id": document_id})

    def delete_knowledge_base(self, knowledge_base_id: str) -> None:
        try:
            self.client.delete_collection(self.collection_name(knowledge_base_id))
        except NotFoundError:
            return

    async def search(
        self,
        knowledge_base_id: str,
        query: str,
        candidate_k: int,
        score_threshold: float,
    ) -> list[Citation]:
        try:
            collection = self._collection(knowledge_base_id)
        except NotFoundError:
            return []
        document_count = collection.count()
        if document_count == 0:
            return []

        retriever = self._index(collection).as_retriever(
            similarity_top_k=min(candidate_k, document_count)
        )
        results = await retriever.aretrieve(query)
        citations: list[Citation] = []
        for result in results:
            # LlamaIndex 的 Chroma 插件返回 exp(-distance)，这里还原为余弦相似度。
            llama_score = max(float(result.score or 0.0), 1e-12)
            vector_score = 1.0 + math.log(llama_score)
            if vector_score < score_threshold:
                continue
            metadata = result.node.metadata
            citations.append(
                Citation(
                    vector_id=result.node.node_id,
                    knowledge_base_id=str(metadata["knowledge_base_id"]),
                    document_id=str(metadata["document_id"]),
                    document_name=str(metadata["document_name"]),
                    chunk_index=int(metadata["chunk_index"]),
                    content=result.node.get_content(),
                    score=vector_score,
                    vector_score=vector_score,
                )
            )
        return citations
