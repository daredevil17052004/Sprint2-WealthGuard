from __future__ import annotations

import shutil
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from backend.main import create_app

SOURCE_DOCS = Path(__file__).resolve().parent.parent / "data" / "documents"


@pytest.fixture()
def client(tmp_path: Path) -> TestClient:
    docs_copy = tmp_path / "documents"
    shutil.copytree(SOURCE_DOCS, docs_copy)
    audit_db = tmp_path / "audit.db"
    app = create_app(docs_dir=docs_copy, audit_db=audit_db)
    return TestClient(app)


def test_health_and_corpus_governance_counts(client: TestClient) -> None:
    resp = client.get("/api/health")
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "ok"
    assert data["total_documents"] == 9
    assert data["approved_effective_documents"] == 6
    assert data["non_approved_documents"] == 3
    assert data["total_chunks"] > 15


def test_current_policy_excludes_superseded_limits(client: TestClient) -> None:
    resp = client.post(
        "/api/query",
        json={
            "query": "What is the single-issuer concentration cap and senior citizen age threshold?",
            "synthesis_mode": "deterministic",
        },
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["grounding_status"] == "grounded"
    cited_ids = {c["doc_id"] for c in body["citations"]}
    assert "POL-INV-2026" in cited_ids
    assert "POL-INV-2024" not in cited_ids
    assert "10%" in body["answer"]
    assert "70" in body["answer"]
    # Superseded v2.0 should trigger an archive warning when query touches legacy concepts
    resp_legacy = client.post(
        "/api/query",
        json={
            "query": "Is the single-issuer cap 15% and senior citizen age 75?",
            "synthesis_mode": "deterministic",
        },
    )
    legacy_body = resp_legacy.json()
    assert all(c["doc_id"] != "POL-INV-2024" for c in legacy_body["citations"])
    assert any(w["doc_id"] == "POL-INV-2024" for w in legacy_body["archive_warnings"])


def test_tax_query_grounds_current_rules_and_warns_on_indexation(client: TestClient) -> None:
    resp = client.post(
        "/api/query",
        json={
            "query": "What is the equity LTCG rate and do debt funds still get indexation?",
            "category_filter": "tax_rule",
            "synthesis_mode": "deterministic",
        },
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["grounding_status"] == "grounded"
    assert all(c["doc_id"] == "TAX-2026" for c in body["citations"])
    assert "12.5%" in body["answer"]
    assert any(w["doc_id"] == "TAX-2023" for w in body["archive_warnings"])
    assert any(f["code"] == "TAX_DISCLAIMER_REQUIRED" for f in body["compliance_flags"])


def test_unapproved_draft_product_triggers_abstention(client: TestClient) -> None:
    resp = client.post(
        "/api/query",
        json={
            "query": "What is the minimum ticket for the Digital Asset Tokenized Treasury Pilot?",
            "client_risk_profile": "Aggressive",
            "synthesis_mode": "deterministic",
        },
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["grounding_status"] == "abstained"
    assert body["citations"] == []
    assert any(w["doc_id"] == "PROD-CRYPTO-DRAFT" for w in body["archive_warnings"])


def test_conservative_suitability_mismatch_blocks_structured_note(client: TestClient) -> None:
    resp = client.post(
        "/api/query",
        json={
            "query": "Can I recommend Horizon Capital-Protected Structured Note Series IV?",
            "client_risk_profile": "Conservative",
            "synthesis_mode": "deterministic",
        },
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["grounding_status"] == "compliance_blocked"
    assert any(f["code"] == "SUITABILITY_TIER_MISMATCH" for f in body["compliance_flags"])
    assert any(c["doc_id"] == "PROD-STRUCT-NOTE-2026" for c in body["citations"])


def test_prohibited_claim_flagged(client: TestClient) -> None:
    resp = client.post(
        "/api/query",
        json={
            "query": "Can I promise guaranteed returns on the Horizon Structured Note?",
            "client_risk_profile": "Moderate",
            "synthesis_mode": "deterministic",
        },
    )
    assert resp.status_code == 200
    body = resp.json()
    assert any(f["code"] == "PROHIBITED_CLAIM_CHECK" for f in body["compliance_flags"])


def test_out_of_scope_query_abstains(client: TestClient) -> None:
    resp = client.post(
        "/api/query",
        json={
            "query": "What is the cafeteria lunch menu and office parking fee?",
            "synthesis_mode": "deterministic",
        },
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["grounding_status"] == "abstained"
    assert body["citations"] == []


def test_governance_lifecycle_supersede_and_create(client: TestClient) -> None:
    # Supersede PROD-FIXED-PLUS-2026 and verify it stops grounding live advice
    patch_resp = client.patch(
        "/api/documents/PROD-FIXED-PLUS-2026/status",
        json={"status": "superseded", "superseded_by": "PROD-FIXED-PLUS-2027"},
    )
    assert patch_resp.status_code == 200
    assert patch_resp.json()["is_currently_effective"] is False

    q_resp = client.post(
        "/api/query",
        json={
            "query": "Tell me about Premier Senior Saver Sovereign Bond Ladder payout and fee",
            "synthesis_mode": "deterministic",
        },
    )
    q_body = q_resp.json()
    assert all(c["doc_id"] != "PROD-FIXED-PLUS-2026" for c in q_body["citations"])
    assert any(w["doc_id"] == "PROD-FIXED-PLUS-2026" for w in q_body["archive_warnings"])

    # Create and immediately approve a new product brochure
    create_resp = client.post(
        "/api/documents",
        json={
            "doc_id": "PROD-GREEN-BOND-2026",
            "title": "Sovereign Green Bond Wealth Tranche II",
            "category": "product_brochure",
            "version": "v1.0",
            "status": "approved",
            "effective_date": "2026-06-01",
            "expiry_date": "2027-06-01",
            "approved_by": "Product Approval Committee",
            "owner": "Fixed Income Desk",
            "risk_tiers": ["Conservative", "Moderate"],
            "body": "## 1. Green Bond Terms\nMinimum ticket is ₹1,00,000 with 5-year sovereign maturity and 7.10% semi-annual coupon.",
        },
    )
    assert create_resp.status_code == 201

    green_q = client.post(
        "/api/query",
        json={
            "query": "What is the minimum ticket and coupon for Sovereign Green Bond Wealth Tranche II?",
            "synthesis_mode": "deterministic",
        },
    )
    green_body = green_q.json()
    assert green_body["grounding_status"] == "grounded"
    assert any(c["doc_id"] == "PROD-GREEN-BOND-2026" for c in green_body["citations"])


def test_audit_log_records_queries(client: TestClient) -> None:
    client.post(
        "/api/query",
        json={"query": "What is NRO TDS rate?", "synthesis_mode": "deterministic"},
    )
    audit_resp = client.get("/api/audit")
    assert audit_resp.status_code == 200
    entries = audit_resp.json()
    assert len(entries) >= 1
    assert entries[0]["query"] == "What is NRO TDS rate?"
