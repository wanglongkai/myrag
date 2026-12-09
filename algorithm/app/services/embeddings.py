from llama_index.embeddings.openai import OpenAIEmbedding

from app.config import Settings


class EmbeddingService:
    def __init__(self, settings: Settings):
        self.settings = settings
        self._model: OpenAIEmbedding | None = None

    @property
    def model(self) -> OpenAIEmbedding:
        if not self.settings.effective_embedding_api_key:
            raise RuntimeError("未配置 Embedding API Key")
        if self._model is None:
            self._model = OpenAIEmbedding(
                model_name=self.settings.embedding_model,
                api_key=self.settings.effective_embedding_api_key,
                api_base=self.settings.effective_embedding_base_url,
                embed_batch_size=self.settings.embedding_batch_size,
                timeout=self.settings.request_timeout,
                max_retries=2,
            )
        return self._model
