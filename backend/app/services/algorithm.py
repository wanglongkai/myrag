import json
from collections.abc import AsyncIterator
from pathlib import Path
from typing import Any

import httpx

from app.config import get_settings


class AlgorithmError(RuntimeError):
    pass


class AlgorithmClient:
    def __init__(self):
        settings = get_settings()
        self.base_url = settings.algorithm_base_url.rstrip("/")
        self.timeout = settings.algorithm_timeout

    async def index_document(
        self,
        knowledge_base_id: str,
        document_id: str,
        filename: str,
        file_path: str,
        content_type: str,
        chunk_size: int,
        chunk_overlap: int,
    ) -> dict[str, Any]:
        data = {
            "knowledge_base_id": knowledge_base_id,
            "document_id": document_id,
            "chunk_size": str(chunk_size),
            "chunk_overlap": str(chunk_overlap),
        }
        try:
            with Path(file_path).open("rb") as source:
                async with httpx.AsyncClient(timeout=self.timeout) as client:
                    response = await client.post(
                        f"{self.base_url}/internal/v1/documents/index",
                        data=data,
                        files={"file": (filename, source, content_type or None)},
                    )
            self._raise_for_status(response)
            return response.json()
        except httpx.HTTPError as exc:
            raise AlgorithmError(f"算法服务连接失败：{exc}") from exc

    async def delete_document(self, knowledge_base_id: str, document_id: str) -> None:
        await self._delete(
            f"/internal/v1/documents/{document_id}",
            params={"knowledge_base_id": knowledge_base_id},
        )

    async def delete_knowledge_base(self, knowledge_base_id: str) -> None:
        await self._delete(f"/internal/v1/knowledge-bases/{knowledge_base_id}")

    async def _delete(self, path: str, params: dict | None = None) -> None:
        try:
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                response = await client.delete(f"{self.base_url}{path}", params=params)
            self._raise_for_status(response)
        except httpx.HTTPError as exc:
            raise AlgorithmError(f"算法服务连接失败：{exc}") from exc

    async def retrieve(self, payload: dict[str, Any]) -> dict[str, Any]:
        try:
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                response = await client.post(
                    f"{self.base_url}/internal/v1/retrieve", json=payload
                )
            self._raise_for_status(response)
            return response.json()
        except httpx.HTTPError as exc:
            raise AlgorithmError(f"算法服务连接失败：{exc}") from exc

    async def generate(self, payload: dict[str, Any]) -> AsyncIterator[dict[str, Any]]:
        try:
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                async with client.stream(
                    "POST", f"{self.base_url}/internal/v1/generate", json=payload
                ) as response:
                    if response.status_code >= 400:
                        await response.aread()
                        self._raise_for_status(response)
                    buffer = ""
                    async for text in response.aiter_text():
                        buffer += text
                        while "\n\n" in buffer:
                            raw_event, buffer = buffer.split("\n\n", 1)
                            data = "\n".join(
                                line[5:].lstrip()
                                for line in raw_event.splitlines()
                                if line.startswith("data:")
                            )
                            if data:
                                yield json.loads(data)
        except (httpx.HTTPError, json.JSONDecodeError) as exc:
            raise AlgorithmError(f"答案生成服务异常：{exc}") from exc

    @staticmethod
    def _raise_for_status(response: httpx.Response) -> None:
        if response.status_code < 400:
            return
        try:
            detail = response.json().get("detail", response.text)
        except (ValueError, AttributeError):
            detail = response.text or "未知错误"
        raise AlgorithmError(f"算法服务返回错误（{response.status_code}）：{detail}")


algorithm_client = AlgorithmClient()
