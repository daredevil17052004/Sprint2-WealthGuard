from __future__ import annotations

import os
import re
import uuid
from datetime import datetime, timezone
from typing import Optional

from .audit import AuditLogger
from .models import (
    AdvisoryQueryRequest,
    AdvisoryQueryResponse,
    ArchiveWarning,
    AuditLogEntry,
    Citation,
    ComplianceFlag,
    DocumentCategory,
    RetrievedChunk,
    RiskProfile,
)
from .retriever import HybridRetriever, tokenize

SENTENCE_SPLIT_RE = re.compile(r"(?<=[.!?])\s+(?=[A-Z0-9₹])")
PROHIBITED_CLAIM_RE = re.compile(
    r"\b(guaranteed\s+returns?|assured\s+returns?|risk[\s-]?free|no\s+risk|100%\s+safe|deposit[\s-]?insured\s+note)\b",
    re.IGNORECASE,
)
TAX_QUERY_RE = re.compile(
    r"\b(tax|ltcg|stcg|tds|indexation|capital\s+gains?|50aa|nre|nro|dtaa|slab)\b",
    re.IGNORECASE,
)
SENIOR_QUERY_RE = re.compile(
    r"\b(senior\s+citizen|elderly|retiree|retired|age\s*(?:6[5-9]|7\d|8\d|9\d)|70\+|75\+)\b",
    re.IGNORECASE,
)
STRUCTURED_OR_HIGH_RISK_RE = re.compile(
    r"\b(structured\s+note|horizon|hsn-s4|equity\s+fund|aggressive|tokenized|crypto|mld)\b",
    re.IGNORECASE,
)


def detect_compliance_flags(
    req: AdvisoryQueryRequest,
    citations: list[Citation],
) -> list[ComplianceFlag]:
    flags: list[ComplianceFlag] = []
    q = req.query

    if PROHIBITED_CLAIM_RE.search(q):
        flags.append(
            ComplianceFlag(
                severity="warning",
                code="PROHIBITED_CLAIM_CHECK",
                title="Prohibited Advisory Claim Detected",
                detail=(
                    "RMs must never promise 'guaranteed returns', 'risk-free', or 'deposit-insured' "
                    "outcomes for mutual funds, corporate bonds, or structured notes."
                ),
                policy_ref="POL-CONFLICT-2026 (v1.8)",
            )
        )

    if req.client_risk_profile == RiskProfile.CONSERVATIVE and STRUCTURED_OR_HIGH_RISK_RE.search(q):
        flags.append(
            ComplianceFlag(
                severity="block",
                code="SUITABILITY_TIER_MISMATCH",
                title="Product Ineligible for Conservative Risk Profile",
                detail=(
                    "Structured Notes and high-equity strategies are prohibited for Conservative clients "
                    "(equity cap 0%–10%; Horizon Structured Note requires Moderate, Growth, or Aggressive RPQ)."
                ),
                policy_ref="POL-INV-2026 (v3.2) / PROD-STRUCT-NOTE-2026 (v1.4)",
            )
        )

    if TAX_QUERY_RE.search(q) or any(c.category == DocumentCategory.TAX_RULE for c in citations):
        flags.append(
            ComplianceFlag(
                severity="info",
                code="TAX_DISCLAIMER_REQUIRED",
                title="Mandatory Tax Guidance Disclaimer",
                detail=(
                    "State clearly that the bank provides statutory tax-rule awareness only, not personalized "
                    "tax filing or legal advice; advise client to consult a qualified CA/tax advisor."
                ),
                policy_ref="TAX-2026 (v2.1)",
            )
        )

    if SENIOR_QUERY_RE.search(q):
        flags.append(
            ComplianceFlag(
                severity="info",
                code="SENIOR_CITIZEN_CONTROLS",
                title="Senior Citizen (Age 70+) Controls Apply",
                detail=(
                    "Under POL-INV-2026 v3.2, enhanced suitability rules start at age 70 (20% lock-in cap; "
                    "Branch Wealth Head sign-off required above ₹25,00,000 in market-linked/structured products)."
                ),
                policy_ref="POL-INV-2026 (v3.2)",
            )
        )

    return flags


def _extract_relevant_lines(chunk_text: str, query_tokens: set[str], max_lines: int = 3) -> list[str]:
    """Select the highest-signal bullets/sentences from a chunk for deterministic grounding."""
    raw_lines = [ln.strip() for ln in chunk_text.splitlines() if ln.strip()]
    candidates: list[str] = []
    for ln in raw_lines:
        clean = ln.lstrip("-*• ").strip()
        clean = re.sub(r"\*\*(.*?)\*\*", r"\1", clean)
        if not clean:
            continue
        if len(clean) > 260:
            candidates.extend(SENTENCE_SPLIT_RE.split(clean))
        else:
            candidates.append(clean)

    scored: list[tuple[float, int, str]] = []
    for idx, cand in enumerate(candidates):
        cand_tokens = set(tokenize(cand))
        overlap = len(query_tokens & cand_tokens)
        has_rule_signal = 1 if re.search(r"(\d+%?|₹|\bmust\b|\bcap\b|\bprohibited\b|\bexempt\b|\bonly\b)", cand, re.I) else 0
        score = overlap * 2.0 + has_rule_signal * 0.75
        scored.append((score, -idx, cand))

    scored.sort(reverse=True)
    selected = [cand for score, _, cand in scored[:max_lines] if score > 0]
    if not selected:
        selected = candidates[:2]
    return selected


def build_deterministic_answer(
    req: AdvisoryQueryRequest,
    citations: list[Citation],
    archive_warnings: list[ArchiveWarning],
    compliance_flags: list[ComplianceFlag],
) -> str:
    query_tokens = set(tokenize(req.query))
    sections: list[str] = []

    if req.client_risk_profile:
        sections.append(
            f"### Grounded RM Advisory Brief (Client Risk Profile: **{req.client_risk_profile.value}**)"
        )
    else:
        sections.append("### Grounded RM Advisory Brief")

    block_flags = [f for f in compliance_flags if f.severity == "block"]
    if block_flags:
        sections.append(
            "**Compliance Gate — Suitability Restriction:** "
            + " ".join(f"{f.detail} ({f.policy_ref})" for f in block_flags)
        )

    bullet_lines: list[str] = []
    seen_texts: set[str] = set()
    for cite in citations:
        lines = _extract_relevant_lines(cite.excerpt, query_tokens, max_lines=3)
        for line in lines:
            norm = line.lower()
            if norm in seen_texts:
                continue
            seen_texts.add(norm)
            bullet_lines.append(f"- {line} **[{cite.cite_key}]**")

    if bullet_lines:
        sections.append("**Current Approved Guidance:**\n" + "\n".join(bullet_lines))

    non_block_flags = [f for f in compliance_flags if f.severity != "block"]
    if non_block_flags:
        flag_bullets = [f"- **{f.title}**: {f.detail}" for f in non_block_flags]
        sections.append("**Required Disclosures & Guardrails:**\n" + "\n".join(flag_bullets))

    if archive_warnings:
        warn_bullets = [f"- {w.message}" for w in archive_warnings]
        sections.append("**Superseded / Unapproved Material Excluded:**\n" + "\n".join(warn_bullets))

    return "\n\n".join(sections)


def _try_llm_synthesis(
    mode: str,
    req: AdvisoryQueryRequest,
    citations: list[Citation],
    archive_warnings: list[ArchiveWarning],
    compliance_flags: list[ComplianceFlag],
) -> Optional[tuple[str, str]]:
    """Optionally synthesize a grounded answer using Gemini or OpenAI if keys exist."""
    gemini_key = os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY")
    openai_key = os.getenv("OPENAI_API_KEY")

    chosen: Optional[str] = None
    if mode == "gemini" and gemini_key:
        chosen = "gemini"
    elif mode == "openai" and openai_key:
        chosen = "openai"
    elif mode == "auto":
        if gemini_key:
            chosen = "gemini"
        elif openai_key:
            chosen = "openai"

    if not chosen:
        return None

    context_blocks = []
    for c in citations:
        context_blocks.append(
            f"[{c.cite_key}] {c.doc_id} ({c.version}, effective {c.effective_date}..{c.expiry_date}) "
            f"| Section: {c.section_path}\n{c.excerpt}"
        )
    flags_text = "\n".join(f"- [{f.severity.upper()}] {f.title}: {f.detail}" for f in compliance_flags) or "None"
    warnings_text = "\n".join(f"- {w.message}" for w in archive_warnings) or "None"

    prompt = (
        "You are a compliance-grounded retail bank wealth advisory assistant for Relationship Managers (RMs).\n"
        "RULES:\n"
        "1. Answer ONLY using the approved source excerpts [C1]..[Cn] below. Do NOT invent numbers, rates, or eligibility.\n"
        "2. Attach inline citation tags like [C1], [C2] to every factual claim.\n"
        "3. Respect all compliance flags and mention excluded superseded/draft warnings if listed.\n"
        "4. Be concise and structured with clear bullets.\n\n"
        f"Client Risk Profile: {req.client_risk_profile.value if req.client_risk_profile else 'Not specified'}\n"
        f"RM Question: {req.query}\n\n"
        f"Compliance Flags:\n{flags_text}\n\n"
        f"Excluded Archive/Draft Warnings:\n{warnings_text}\n\n"
        "Approved Excerpts:\n" + "\n\n".join(context_blocks)
    )

    try:
        if chosen == "gemini":
            from google import genai  # type: ignore

            client = genai.Client(api_key=gemini_key)
            resp = client.models.generate_content(model="gemini-2.5-flash", contents=prompt)
            text = (resp.text or "").strip()
            if text:
                return text, "gemini-2.5-flash"
        elif chosen == "openai":
            from openai import OpenAI  # type: ignore

            client = OpenAI(api_key=openai_key)
            resp = client.chat.completions.create(
                model="gpt-4o-mini",
                messages=[{"role": "user", "content": prompt}],
                temperature=0.1,
            )
            text = (resp.choices[0].message.content or "").strip()
            if text:
                return text, "openai-gpt-4o-mini"
    except Exception:
        return None
    return None


class WealthAdvisorService:
    """Orchestrates retrieval, grounding validation, compliance checks, and audit logging."""

    def __init__(self, retriever: HybridRetriever, audit_logger: AuditLogger) -> None:
        self.retriever = retriever
        self.audit_logger = audit_logger

    def answer_query(self, req: AdvisoryQueryRequest) -> AdvisoryQueryResponse:
        retrieved, archive_warnings = self.retriever.search(
            query=req.query,
            top_k=req.top_k,
            category_filter=req.category_filter,
            include_archived_audit=req.include_archived_audit,
        )

        top_score = retrieved[0].relevance_score if retrieved else 0.0
        min_grounding_threshold = 0.24

        # If an unapproved DRAFT document strongly dominates over any approved match,
        # the RM is asking about an unapproved product/memo and we must abstain.
        draft_dominates = any(
            w.status.value == "draft" and w.relevance_score >= max(0.40, top_score + 0.15)
            for w in archive_warnings
        )

        if not retrieved or top_score < min_grounding_threshold or draft_dominates:
            flags = detect_compliance_flags(req, [])
            if archive_warnings:
                warn_lines = "\n".join(f"- {w.message}" for w in archive_warnings)
                answer = (
                    "### Unable to Ground Advice in Current Approved Material\n\n"
                    "No **currently approved** policy, tax rule, or product brochure provides verified guidance "
                    "for this query, so I am abstaining from issuing client advice.\n\n"
                    f"**Excluded Non-Approved Material Detected:**\n{warn_lines}"
                )
            else:
                answer = (
                    "### Unable to Ground Advice in Current Approved Material\n\n"
                    "No currently approved investment policy, tax rule, or product brochure in the wealth "
                    "repository matched your query with sufficient confidence. Please refine the question or "
                    "escalate to the Wealth Policy & Compliance Desk."
                )

            audit_id = f"AUD-{uuid.uuid4().hex[:10].upper()}"
            now = datetime.now(timezone.utc)
            self.audit_logger.log(
                AuditLogEntry(
                    audit_id=audit_id,
                    timestamp=now,
                    query=req.query,
                    client_risk_profile=req.client_risk_profile.value if req.client_risk_profile else None,
                    category_filter=req.category_filter.value if req.category_filter else None,
                    grounding_status="abstained",
                    confidence_score=round(top_score, 4),
                    synthesis_mode_used="abstention",
                    cited_docs=[],
                    archive_warning_count=len(archive_warnings),
                    compliance_flag_codes=[f.code for f in flags],
                )
            )
            return AdvisoryQueryResponse(
                audit_id=audit_id,
                query=req.query,
                grounding_status="abstained",
                confidence_score=round(top_score, 4),
                synthesis_mode_used="abstention",
                answer=answer,
                citations=[],
                archive_warnings=archive_warnings,
                compliance_flags=flags,
                retrieved_chunks=retrieved,
                timestamp=now,
            )

        # Keep chunks that pass minimum relative relevance to avoid noisy citations
        cutoff = max(min_grounding_threshold, top_score * 0.35)
        filtered = [r for r in retrieved if r.relevance_score >= cutoff] or retrieved[:1]

        citations: list[Citation] = []
        for idx, item in enumerate(filtered, start=1):
            c = item.chunk
            citations.append(
                Citation(
                    cite_key=f"C{idx}",
                    chunk_id=c.chunk_id,
                    doc_id=c.doc_id,
                    doc_title=c.doc_title,
                    category=c.category,
                    version=c.version,
                    effective_date=c.effective_date,
                    expiry_date=c.expiry_date,
                    section_path=c.section_path,
                    excerpt=c.text,
                    relevance_score=item.relevance_score,
                )
            )

        flags = detect_compliance_flags(req, citations)
        has_block = any(f.severity == "block" for f in flags)

        llm_result = None
        if req.synthesis_mode != "deterministic":
            llm_result = _try_llm_synthesis(
                req.synthesis_mode, req, citations, archive_warnings, flags
            )

        if llm_result:
            answer, synth_mode = llm_result
        else:
            answer = build_deterministic_answer(req, citations, archive_warnings, flags)
            synth_mode = "deterministic-extractive"

        grounding_status = "compliance_blocked" if has_block else "grounded"
        confidence = round(min(0.99, top_score * 1.15), 4)
        audit_id = f"AUD-{uuid.uuid4().hex[:10].upper()}"
        now = datetime.now(timezone.utc)

        cited_doc_refs = list(dict.fromkeys(f"{c.doc_id} ({c.version})" for c in citations))
        self.audit_logger.log(
            AuditLogEntry(
                audit_id=audit_id,
                timestamp=now,
                query=req.query,
                client_risk_profile=req.client_risk_profile.value if req.client_risk_profile else None,
                category_filter=req.category_filter.value if req.category_filter else None,
                grounding_status=grounding_status,
                confidence_score=confidence,
                synthesis_mode_used=synth_mode,
                cited_docs=cited_doc_refs,
                archive_warning_count=len(archive_warnings),
                compliance_flag_codes=[f.code for f in flags],
            )
        )

        return AdvisoryQueryResponse(
            audit_id=audit_id,
            query=req.query,
            grounding_status=grounding_status,
            confidence_score=confidence,
            synthesis_mode_used=synth_mode,
            answer=answer,
            citations=citations,
            archive_warnings=archive_warnings,
            compliance_flags=flags,
            retrieved_chunks=filtered,
            timestamp=now,
        )
