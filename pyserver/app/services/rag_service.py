import httpx
from typing import Optional
from app.config import settings


class RAGClient:
    def __init__(self, base_url: str = None):
        self.base_url = base_url or settings.RAG_SERVER_URL

    async def query(self, query: str, crop_code: Optional[str] = None,
                    stage_code: Optional[str] = None, limit: int = 5) -> dict:
        payload = {"query": query, "limit": limit}
        if crop_code:
            payload["crop_code"] = crop_code
        if stage_code:
            payload["stage_code"] = stage_code
        try:
            async with httpx.AsyncClient(timeout=15.0) as client:
                resp = await client.post(f"{self.base_url}{settings.RAG_QUERY_ENDPOINT}", json=payload)
                resp.raise_for_status()
                return resp.json()
        except Exception as e:
            return {"answer": f"[RAG查询失败: {e}]", "results": []}

    async def reindex(self) -> dict:
        try:
            async with httpx.AsyncClient(timeout=30.0) as client:
                resp = await client.post(f"{self.base_url}{settings.RAG_REINDEX_ENDPOINT}")
                resp.raise_for_status()
                return resp.json()
        except Exception as e:
            return {"documents": 0, "chunks": 0, "error": str(e)}


rag_client = RAGClient()
