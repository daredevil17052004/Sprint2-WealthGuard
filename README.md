# WealthGuard RM — Grounded Wealth Advisory Workbench

A compliance-grounded RAG application for a retail bank's wealth division that ensures Relationship Managers (RMs) give consistent advice backed strictly by **currently approved, in-date** investment policies, tax rules, and product brochures.

## Key Capabilities

- **Approved-Only Grounding & Version Governance (`backend/corpus.py`)**:
  - Documents carry frontmatter metadata (`doc_id`, `version`, `status`, `effective_date`, `expiry_date`, `approved_by`, `risk_tiers`).
  - Only `approved` documents within their active `effective_date`–`expiry_date` window are eligible for live advisory citations.
  - Superseded (`POL-INV-2024`, `TAX-2023`), draft (`PROD-CRYPTO-DRAFT`), and expired documents are excluded from grounding and trigger explicit warnings when matched.
- **Hybrid Retrieval (`backend/retriever.py`)**:
  - Combines domain-aware Okapi BM25 + sublinear n-gram TF-IDF cosine similarity via Reciprocal Rank Fusion (RRF), calibrated with query-term coverage to avoid false matches on out-of-vocabulary queries.
  - Runs offline out of the box with zero external API keys required; optionally supports Gemini (`GEMINI_API_KEY`) or OpenAI (`OPENAI_API_KEY`) synthesis.
- **Compliance Guardrails & Abstention (`backend/advisor.py`)**:
  - Flags prohibited claims (*"guaranteed returns"*, *"risk-free"*), enforces RPQ risk-tier suitability blocks (e.g., blocking Structured Notes for Conservative profiles), triggers mandatory tax/senior-citizen (age 70+) disclosures, and abstains when no approved source covers a question or when an unapproved draft dominates.
- **Compliance Audit Trail (`backend/audit.py`)**:
  - Logs every RM query, client profile, grounding status, cited document versions, and compliance flags to SQLite (`data/audit.db`).
- **React Workbench (`frontend/`)**:
  - **RM Advisory Desk**: Client risk tier & category filters, interactive scenario presets, clickable inline `[C1]`/`[C2]` citations linked to verbatim approved excerpts.
  - **Policy & Brochure Governance**: Live document inspection, approval/superseding controls, and new document publishing with instant index refresh.
  - **Compliance Audit Trail**: Live log of all advisory queries and outcomes.

## Quick Start

1. **Install Python dependencies** (if not already installed):
   ```powershell
   pip install -r requirements.txt
   ```

2. **Build the frontend** (pre-built in `frontend/dist`):
   ```powershell
   cd frontend
   npm.cmd install
   npm.cmd run build
   ```

3. **Run the server** (serves both API and React UI on `http://127.0.0.1:8000`):
   ```powershell
   uvicorn backend.main:app --host 127.0.0.1 --port 8000
   ```

4. **Run the test suite**:
   ```powershell
   python -m pytest -v
   ```
