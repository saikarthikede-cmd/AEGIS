"""API schemas for document ingestion."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

DocumentStatus = Literal["uploaded", "parsing", "parsed", "failed"]


class DocumentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    workspace_id: str
    original_filename: str
    media_type: str
    size_bytes: int
    sha256: str
    status: DocumentStatus
    page_count: int | None
    chunk_count: int | None
    error_code: str | None
    created_at: datetime
    updated_at: datetime


class ModelStatusOut(BaseModel):
    available: bool
    model_name: str
    dimension: int


class IndexBuildOut(BaseModel):
    workspace_id: str
    chunk_count: int
    generation: str


class SearchRequest(BaseModel):
    query: str = Field(min_length=1, max_length=8000)
    limit: int = Field(default=10, ge=1, le=100)


class SearchHitOut(BaseModel):
    workspace_id: str
    document_id: str
    chunk_id: str
    score: float
    text: str
    char_start: int
    char_end: int
    page_start: int | None
    page_end: int | None
    heading_path: list[str]
    original_filename: str


class SearchResponse(BaseModel):
    query: str
    hits: list[SearchHitOut]


class ResultOut(BaseModel):
    result_id: str
    task: str
    agent: str
    provider: str
    model: str
    payload_hash: str
    received_at: str
    status: str
    leak_categories: list[str]
    injection_signals: list[str]
    notes: list[str]
    source_refs: list[dict[str, int | str]]
    text: str
    payload_tokens: list[str] = Field(default_factory=list)
    restored_text: str | None = None
    restored_count: int | None = None
    unresolved_count: int | None = None


class ContextRequest(BaseModel):
    query: str = Field(min_length=1, max_length=8000)
    limit: int = Field(default=10, ge=1, le=100)
    max_tokens: int = Field(default=2048, ge=1, le=32768)


class ContextResponse(BaseModel):
    query: str
    text: str
    estimated_tokens: int
    source_refs: list[dict[str, int | str]]
    included_chunk_ids: list[str]
    excluded_chunk_ids: list[str]


class DocumentList(BaseModel):
    items: list[DocumentOut]
    total: int


class ChunkOut(BaseModel):
    chunk_id: str
    ordinal: int
    text: str
    char_start: int
    char_end: int
    page_start: int | None
    page_end: int | None
    heading_path: list[str]
    kind: str
    token_estimate: int


class ChunkList(BaseModel):
    document_id: str
    chunk_count: int
    items: list[ChunkOut]
    total: int
