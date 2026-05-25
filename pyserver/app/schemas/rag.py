from pydantic import BaseModel, Field
from uuid import UUID
from typing import Optional, List, Any


class RAGQueryReq(BaseModel):
    query: str = Field(..., min_length=1)
    crop_code: Optional[str] = None
    stage_code: Optional[str] = None
    limit: int = Field(default=5, ge=1, le=10)


class RAGResultItem(BaseModel):
    source: str
    heading: Optional[str] = None
    snippet: str
    score: float


class RAGQueryResp(BaseModel):
    answer: str
    results: List[RAGResultItem]


class DocumentCreateReq(BaseModel):
    crop_code: Optional[str] = None
    doc_type: str = "manual"
    title: str
    content: str


class DocumentUpdateReq(BaseModel):
    title: Optional[str] = None
    content: Optional[str] = None
    metadata_json: Optional[dict] = None


class DocumentItem(BaseModel):
    id: UUID
    title: str
    crop_code: Optional[str] = None
    doc_type: str
    language: str
    version: Optional[str] = None
    created_at: str

    class Config:
        from_attributes = True


class ReindexResp(BaseModel):
    documents: int
    chunks: int
