import json
import logging
from collections.abc import AsyncIterator

from openai import AsyncOpenAI

from app.config import Settings
from app.schemas import ChatTurn, Citation

logger = logging.getLogger(__name__)


def sse_event(event_type: str, **payload: object) -> str:
    return f"data: {json.dumps({'type': event_type, **payload}, ensure_ascii=False)}\n\n"


class GenerationService:
    def __init__(self, settings: Settings):
        self.settings = settings
        self._client: AsyncOpenAI | None = None

    @property
    def client(self) -> AsyncOpenAI:
        if not self.settings.openai_api_key:
            raise RuntimeError("未配置生成模型 API Key")
        if self._client is None:
            self._client = AsyncOpenAI(
                api_key=self.settings.openai_api_key,
                base_url=self.settings.openai_base_url,
                timeout=self.settings.request_timeout,
            )
        return self._client

    async def rewrite_query(self, query: str, history: list[ChatTurn]) -> str:
        if not history:
            return query
        messages = [
            {
                "role": "system",
                "content": "请将用户基于对话历史的追问改写为可独立检索的问题。保留关键实体和约束，只输出改写后的问题，不要回答。",
            },
            *[turn.model_dump() for turn in history[-6:]],
            {"role": "user", "content": query},
        ]
        response = await self.client.chat.completions.create(
            model=self.settings.openai_model,
            messages=messages,
            temperature=0,
            max_tokens=200,
        )
        rewritten = (response.choices[0].message.content or "").strip()
        return rewritten or query

    async def stream_answer(
        self, query: str, history: list[ChatTurn], citations: list[Citation]
    ) -> AsyncIterator[str]:
        try:
            context = "\n\n".join(
                f"[{index}] 来源：{citation.document_name}\n{citation.content}"
                for index, citation in enumerate(citations, start=1)
            )
            messages = [
                {
                    "role": "system",
                    "content": (
                        "你是严谨的知识库问答助手。只能依据给定资料回答，不得编造资料中没有的事实。"
                        "资料不足时明确说明。回答使用中文，并在对应论述后使用 [1]、[2] 形式的引用编号。"
                    ),
                },
                *[turn.model_dump() for turn in history[-6:]],
                {
                    "role": "user",
                    "content": f"问题：{query}\n\n参考资料：\n{context}",
                },
            ]
            stream = await self.client.chat.completions.create(
                model=self.settings.openai_model,
                messages=messages,
                temperature=0.2,
                stream=True,
            )
            async for chunk in stream:
                if not chunk.choices:
                    continue
                token = chunk.choices[0].delta.content
                if token:
                    yield sse_event("token", content=token)
            yield sse_event("done")
        except Exception as exc:
            logger.exception("Answer generation failed")
            yield sse_event("error", detail=f"答案生成失败：{exc}")
