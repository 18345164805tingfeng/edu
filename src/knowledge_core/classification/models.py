from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


class ClassificationCandidate(BaseModel):
    subject_name: str = Field(min_length=1, max_length=255)
    course_name: str | None = Field(default=None, max_length=255)
    role: Literal["primary", "supplementary", "exercise", "reference"] = "primary"
    confidence: float = Field(ge=0, le=1)
    rationale: str = Field(min_length=1, max_length=2000)


class ClassificationResult(BaseModel):
    candidates: list[ClassificationCandidate] = Field(min_length=1, max_length=5)
    language_codes: list[str] = Field(default_factory=list, max_length=10)
