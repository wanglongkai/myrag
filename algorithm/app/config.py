from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_name: str = "MyRAG Algorithm Service"
    chroma_host: str = "localhost"
    chroma_port: int = 8100
    chroma_ssl: bool = False
    chroma_tenant: str = "default_tenant"
    chroma_database: str = "default_database"

    openai_api_key: str = ""
    openai_base_url: str = "https://api.openai.com/v1"
    openai_model: str = "gpt-4o-mini"
    embedding_api_key: str = ""
    embedding_base_url: str = ""
    embedding_model: str = "text-embedding-3-small"
    embedding_batch_size: int = 32

    rerank_api_key: str = ""
    rerank_base_url: str = ""
    rerank_model: str = "jina-reranker-v2-base-multilingual"

    request_timeout: float = 120.0
    default_chunk_size: int = 500
    default_chunk_overlap: int = 80

    @property
    def effective_embedding_api_key(self) -> str:
        return self.embedding_api_key or self.openai_api_key

    @property
    def effective_embedding_base_url(self) -> str:
        return self.embedding_base_url or self.openai_base_url


@lru_cache
def get_settings() -> Settings:
    return Settings()
