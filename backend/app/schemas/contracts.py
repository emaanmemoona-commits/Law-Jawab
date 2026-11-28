from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

VerificationStatus = Literal["unverified", "verified", "superseded", "needs_review"]
UserRole = Literal["admin", "lawyer_researcher", "student_general"]


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    role: UserRole


class UserOut(BaseModel):
    id: int
    email: str
    full_name: str
    role: UserRole


class ProvisionOut(BaseModel):
    id: int
    law_id: int
    provision_no: str
    heading: str | None
    body: str
    status: VerificationStatus
    source_url: str


class LawOut(BaseModel):
    id: int
    title: str
    short_title: str
    year: int
    jurisdiction: str = "Pakistan"
    status: VerificationStatus


class JudgmentOut(BaseModel):
    id: int
    citation: str
    title: str
    court: str
    date: str
    treatment: str | None = "followed"
    status: VerificationStatus
    source_url: str


class CitationRef(BaseModel):
    chunk_id: str
    citation: str
    authority: str
    status: VerificationStatus
    source_url: str
    excerpt: str


class AskRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    question: str = Field(..., min_length=3, max_length=4000)
    workspace_id: int | None = Field(default=None, gt=0)


class AskResponse(BaseModel):
    summary: str
    applicable_provisions: list[CitationRef]
    supporting_judgments: list[CitationRef]
    contrary_judgments: list[CitationRef]
    reasoning: str
    uncertainty_notes: str | None
    sources: list[CitationRef]


class WorkspaceCreate(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    title: str = Field(min_length=1, max_length=255)


class WorkspaceOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    title: str
    owner_id: int
    created_at: datetime
    updated_at: datetime
