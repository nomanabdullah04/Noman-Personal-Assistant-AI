"""Pydantic schemas for Calculator, Web Search, Document Reader, and RAG endpoints."""

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class CalculateRequest(BaseModel):
    expression: str = Field(..., min_length=1, max_length=200)


class CalculateResponse(BaseModel):
    original_expression: str
    normalized_expression: str
    result: float
    formatted_result: str


class WebSearchRequest(BaseModel):
    query: str = Field(..., min_length=1, max_length=300)
    max_results: int = Field(default=5, ge=1, le=10)


class WebSearchItemOut(BaseModel):
    title: str
    url: str
    snippet: str


class WebSearchResponseOut(BaseModel):
    success: bool
    provider: str
    query: str
    results: list[WebSearchItemOut]
    summary_text: str
    error: str | None = None


class DocumentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    contact_id: int | None
    title: str
    filename: str
    file_type: str
    file_size_bytes: int
    created_at: datetime
    chunk_count: int = 0
    summary_preview: str = ""


class DocumentAskRequest(BaseModel):
    question: str | None = Field(default=None, max_length=500)


class DocumentAskResponse(BaseModel):
    document_id: int
    title: str
    answered: bool
    answer: str
    supporting_excerpts: list[str]


class RAGQueryRequest(BaseModel):
    query: str = Field(..., min_length=1, max_length=500)
    contact_id: int | None = None
    top_k: int = Field(default=3, ge=1, le=10)


class RAGPassageOut(BaseModel):
    document_id: int
    document_title: str
    chunk_index: int
    score: float
    content: str


class RAGQueryResponse(BaseModel):
    has_evidence: bool
    answer: str
    passages: list[RAGPassageOut]
