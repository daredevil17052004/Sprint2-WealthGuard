from __future__ import annotations

import os
from pathlib import Path
from typing import Optional

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from .advisor import WealthAdvisorService
from .audit import AuditLogger
from .corpus import DocumentStore
from .models import (
    AdvisoryQueryRequest,
    AdvisoryQueryResponse,
    AuditLogEntry,
    DocumentCreateRequest,
    DocumentStatusUpdateRequest,
    WealthDocumentDetail,
    WealthDocumentMeta,
)
from .retriever import HybridRetriever

BASE_DIR = Path(__file__).resolve().parent.parent
DOCS_DIR = Path(os.getenv("WEALTH_DOCS_DIR", BASE_DIR / "data" / "documents"))
AUDIT_DB = Path(os.getenv("WEALTH_AUDIT_DB", BASE_DIR / "data" / "audit.db"))
FRONTEND_DIST = BASE_DIR / "frontend" / "dist"


def create_app(
    docs_dir: Optional[Path] = None,
    audit_db: Optional[Path] = None,
) -> FastAPI:
    resolved_docs = docs_dir or DOCS_DIR
    resolved_db = audit_db or AUDIT_DB

    store = DocumentStore(resolved_docs)
    retriever = HybridRetriever(store)
    audit_logger = AuditLogger(resolved_db)
    advisor = WealthAdvisorService(retriever, audit_logger)

    app = FastAPI(
        title="WealthGuard RM Advisory Grounding API",
        version="1.0.0",
        description="Compliance-grounded RAG assistant for Retail Bank Relationship Managers.",
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    app.state.store = store
    app.state.retriever = retriever
    app.state.audit_logger = audit_logger
    app.state.advisor = advisor

    @app.get("/api/health")
    def health() -> dict:
        docs = store.list_documents()
        approved_count = sum(1 for d in docs if d.is_currently_effective)
        non_approved_count = len(docs) - approved_count
        return {
            "status": "ok",
            "total_documents": len(docs),
            "approved_effective_documents": approved_count,
            "non_approved_documents": non_approved_count,
            "total_chunks": len(store.chunks),
            "gemini_configured": bool(os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY")),
            "openai_configured": bool(os.getenv("OPENAI_API_KEY")),
        }

    @app.get("/api/examples")
    def get_examples() -> list[dict]:
        return [
            {
                "label": "Senior Citizen & Concentration Policy",
                "query": "What is the current single-issuer concentration limit and senior citizen age threshold for lock-in products?",
                "client_risk_profile": "Moderate",
                "category_filter": None,
                "highlight": "Tests v3.2 vs superseded v2.0 limits (10% vs 15%, age 70+ vs 75+)",
            },
            {
                "label": "Capital Gains & Debt Indexation Trap",
                "query": "What is the current LTCG tax rate on listed equity mutual funds and do new debt mutual funds still get indexation?",
                "client_risk_profile": None,
                "category_filter": "tax_rule",
                "highlight": "Grounds on TAX-2026 (12.5% LTCG, slab rate for debt) & warns on superseded TAX-2023",
            },
            {
                "label": "Suitability Mismatch Guardrail",
                "query": "Can I recommend Horizon Capital-Protected Structured Note Series IV to this client, and what is the early exit penalty?",
                "client_risk_profile": "Conservative",
                "category_filter": None,
                "highlight": "Triggers Conservative suitability block while citing brochure terms",
            },
            {
                "label": "Unapproved Draft Product Block",
                "query": "What are the eligibility rules and minimum ticket size for the Digital Asset Tokenized Treasury Pilot?",
                "client_risk_profile": "Aggressive",
                "category_filter": None,
                "highlight": "Abstains and flags unapproved internal draft PROD-CRYPTO-DRAFT",
            },
            {
                "label": "Prohibited Claims & Fee Disclosure",
                "query": "Can I assure the client of guaranteed returns and deposit insurance on the Structured Note or Dynamic Multi-Asset Fund?",
                "client_risk_profile": "Moderate",
                "category_filter": None,
                "highlight": "Flags prohibited wording and cites POL-CONFLICT-2026",
            },
            {
                "label": "NRI NRO Interest TDS & DTAA",
                "query": "How is NRO fixed deposit interest taxed and what documents are needed for lower DTAA TDS?",
                "client_risk_profile": None,
                "category_filter": "tax_rule",
                "highlight": "Retrieves NRO 30% TDS + TRC / Form 10F rules from TAX-2026",
            },
        ]

    @app.get("/api/documents", response_model=list[WealthDocumentMeta])
    def list_documents() -> list[WealthDocumentMeta]:
        return store.list_documents()

    @app.get("/api/documents/{doc_id}", response_model=WealthDocumentDetail)
    def get_document(doc_id: str) -> WealthDocumentDetail:
        doc = store.get_document(doc_id)
        if not doc:
            raise HTTPException(status_code=404, detail=f"Document '{doc_id}' not found.")
        return doc

    @app.post("/api/documents", response_model=WealthDocumentDetail, status_code=201)
    def create_document(req: DocumentCreateRequest) -> WealthDocumentDetail:
        try:
            doc = store.create_document(req)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        retriever.rebuild_index()
        return doc

    @app.patch("/api/documents/{doc_id}/status", response_model=WealthDocumentDetail)
    def update_document_status(
        doc_id: str, req: DocumentStatusUpdateRequest
    ) -> WealthDocumentDetail:
        try:
            doc = store.update_status(
                doc_id=doc_id,
                status=req.status,
                superseded_by=req.superseded_by,
                approved_by=req.approved_by,
            )
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        retriever.rebuild_index()
        return doc

    @app.post("/api/query", response_model=AdvisoryQueryResponse)
    def query_advisor(req: AdvisoryQueryRequest) -> AdvisoryQueryResponse:
        return advisor.answer_query(req)

    @app.get("/api/audit", response_model=list[AuditLogEntry])
    def list_audit_logs(limit: int = 50) -> list[AuditLogEntry]:
        return audit_logger.list_recent(limit=min(max(limit, 1), 200))

    if FRONTEND_DIST.exists():
        assets_dir = FRONTEND_DIST / "assets"
        if assets_dir.exists():
            app.mount("/assets", StaticFiles(directory=assets_dir), name="assets")

        @app.get("/{full_path:path}")
        def serve_spa(full_path: str):
            if full_path.startswith("api/"):
                raise HTTPException(status_code=404, detail="API route not found.")
            candidate = FRONTEND_DIST / full_path
            if full_path and candidate.is_file():
                return FileResponse(candidate)
            return FileResponse(FRONTEND_DIST / "index.html")

    return app


app = create_app()
