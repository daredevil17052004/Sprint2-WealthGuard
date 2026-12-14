from __future__ import annotations

from datetime import date, datetime
from enum import Enum
from typing import Literal, Optional

from pydantic import BaseModel, Field


class DocumentStatus(str, Enum):
    APPROVED = "approved"
    SUPERSEDED = "superseded"
    DRAFT = "draft"
    EXPIRED = "expired"


class DocumentCategory(str, Enum):
    INVESTMENT_POLICY = "investment_policy"
    TAX_RULE = "tax_rule"
    PRODUCT_BROCHURE = "product_brochure"


class RiskProfile(str, Enum):
    CONSERVATIVE = "Conservative"
    MODERATE = "Moderate"
    GROWTH = "Growth"
    AGGRESSIVE = "Aggressive"


class WealthDocumentMeta(BaseModel):
    doc_id: str
    title: str
    category: DocumentCategory
    version: str
    status: DocumentStatus
    effective_date: date
    expiry_date: date
    approved_by: str
    owner: str
    supersedes: Optional[str] = None
    superseded_by: Optional[str] = None
    jurisdiction: Optional[str] = None
    risk_tiers: list[str] = Field(default_factory=list)
    filename: str
    checksum: str
    is_currently_effective: bool = False
    chunk_count: int = 0


class WealthDocumentDetail(WealthDocumentMeta):
    body: str
    chunks: list["DocumentChunk"] = Field(default_factory=list)


class DocumentChunk(BaseModel):
    chunk_id: str
    doc_id: str
    doc_title: str
    category: DocumentCategory
    version: str
    status: DocumentStatus
    effective_date: date
    expiry_date: date
    risk_tiers: list[str] = Field(default_factory=list)
    section_path: str
    text: str
    is_currently_effective: bool = False


class RetrievedChunk(BaseModel):
    chunk: DocumentChunk
    bm25_score: float
    vector_score: float
    rrf_score: float
    relevance_score: float


class Citation(BaseModel):
    cite_key: str  # e.g. "C1"
    chunk_id: str
    doc_id: str
    doc_title: str
    category: DocumentCategory
    version: str
    effective_date: date
    expiry_date: date
    section_path: str
    excerpt: str
    relevance_score: float


class ArchiveWarning(BaseModel):
    doc_id: str
    doc_title: str
    version: str
    status: DocumentStatus
    superseded_by: Optional[str] = None
    section_path: str
    relevance_score: float = 0.0
    message: str


class ComplianceFlag(BaseModel):
    severity: Literal["info", "warning", "block"]
    code: str
    title: str
    detail: str
    policy_ref: Optional[str] = None


class AdvisoryQueryRequest(BaseModel):
    query: str = Field(..., min_length=3, max_length=2000)
    client_risk_profile: Optional[RiskProfile] = None
    category_filter: Optional[DocumentCategory] = None
    include_archived_audit: bool = False
    synthesis_mode: Literal["auto", "deterministic", "gemini", "openai"] = "auto"
    top_k: int = Field(default=5, ge=1, le=10)


class AdvisoryQueryResponse(BaseModel):
    audit_id: str
    query: str
    grounding_status: Literal["grounded", "abstained", "compliance_blocked"]
    confidence_score: float
    synthesis_mode_used: str
    answer: str
    citations: list[Citation] = Field(default_factory=list)
    archive_warnings: list[ArchiveWarning] = Field(default_factory=list)
    compliance_flags: list[ComplianceFlag] = Field(default_factory=list)
    retrieved_chunks: list[RetrievedChunk] = Field(default_factory=list)
    timestamp: datetime


class DocumentStatusUpdateRequest(BaseModel):
    status: DocumentStatus
    superseded_by: Optional[str] = None
    approved_by: Optional[str] = None


class DocumentCreateRequest(BaseModel):
    doc_id: str = Field(..., min_length=3, max_length=64)
    title: str = Field(..., min_length=3, max_length=200)
    category: DocumentCategory
    version: str = Field(..., min_length=1, max_length=32)
    status: DocumentStatus = DocumentStatus.DRAFT
    effective_date: date
    expiry_date: date
    approved_by: str = "Pending Compliance Review"
    owner: str = "Wealth Policy Desk"
    risk_tiers: list[str] = Field(default_factory=lambda: ["Conservative", "Moderate", "Growth", "Aggressive"])
    body: str = Field(..., min_length=20)


class AuditLogEntry(BaseModel):
    audit_id: str
    timestamp: datetime
    query: str
    client_risk_profile: Optional[str] = None
    category_filter: Optional[str] = None
    grounding_status: str
    confidence_score: float
    synthesis_mode_used: str
    cited_docs: list[str] = Field(default_factory=list)
    archive_warning_count: int = 0
    compliance_flag_codes: list[str] = Field(default_factory=list)
