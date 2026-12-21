"""Structured response schemas for AdvisorStar 2.0 (backward compatible with React UI)."""

from __future__ import annotations

from typing import Any, Optional

from pydantic import BaseModel, Field


class PolicyCard(BaseModel):
    name: str
    score: Optional[int] = None
    eligibility: str = "Subject to Underwriting"
    sum_insured: Optional[int] = None
    reasons: list[str] = Field(default_factory=list)
    benefits: list[str] = Field(default_factory=list)
    conditions: list[str] = Field(default_factory=list)
    exclusions: list[str] = Field(default_factory=list)
    waiting_periods: Optional[dict[str, Any]] = None
    sources: list[str] = Field(default_factory=list)


class StructuredAgentResponse(BaseModel):
    answer: str
    policies: list[PolicyCard] = Field(default_factory=list)
    comparisons: list[dict[str, Any]] = Field(default_factory=list)
    sources: list[str] = Field(default_factory=list)
    citations: list[dict[str, Any]] = Field(default_factory=list)
    missing_info: list[str] = Field(default_factory=list)
    follow_up_suggestions: list[str] = Field(default_factory=list)
    execution_trace: list[dict[str, Any]] = Field(default_factory=list)
    human_review_required: bool = True
    thread_id: str
    interrupt: None = None
    session_ended: bool = False
    checkpoint_backend: str = "memory"
