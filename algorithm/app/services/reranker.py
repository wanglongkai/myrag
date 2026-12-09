import logging

import httpx

from app.config import Settings
from app.schemas import Citation

logger = logging.getLogger(__name__)


class Reranker:
    def __init__(self, settings: Settings):
        self.settings = settings

    @property
    def enabled(self) -> bool:
        return bool(
            self.settings.rerank_api_key
            and self.settings.rerank_base_url
            and self.settings.rerank_model
        )

    async def rerank(
        self, query: str, citations: list[Citation], top_k: int
    ) -> tuple[list[Citation], bool]:
        if not self.enabled or len(citations) <= 1:
            return sorted(citations, key=lambda item: item.score, reverse=True)[:top_k], False

        url = self.settings.rerank_base_url.rstrip("/")
        if not url.endswith(("/rerank", "/reranks")):
            url = f"{url}/rerank"
        payload = {
            "model": self.settings.rerank_model,
            "query": query,
            "documents": [citation.content for citation in citations],
            "top_n": min(top_k, len(citations)),
        }
        try:
            async with httpx.AsyncClient(timeout=self.settings.request_timeout) as client:
                response = await client.post(
                    url,
                    json=payload,
                    headers={"Authorization": f"Bearer {self.settings.rerank_api_key}"},
                )
                response.raise_for_status()
                results = response.json()["results"]
            reranked = []
            for item in results:
                source = citations[int(item["index"])]
                reranked.append(
                    source.model_copy(update={"score": float(item["relevance_score"])})
                )
            return reranked[:top_k], True
        except (httpx.HTTPError, KeyError, TypeError, ValueError, IndexError) as exc:
            logger.warning("Rerank failed, falling back to vector ranking: %s", exc)
            return sorted(citations, key=lambda item: item.score, reverse=True)[:top_k], False
