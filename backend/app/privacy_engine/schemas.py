"""API schemas for the privacy engine."""

from __future__ import annotations

from pydantic import BaseModel


class FindingOut(BaseModel):
    category: str
    start: int
    end: int
    detector: str
    confidence: float
    line: int
    action: str | None = None


class SanitizedContentOut(BaseModel):
    document_id: str
    text: str
    redacted_count: int
    tokenized_count: int
    replacements: list[dict[str, int | float | str]]


class PrivacyReportOut(BaseModel):
    document_id: str
    finding_count: int
    by_category: dict[str, int]
    findings: list[FindingOut]
    has_secrets: bool
