from __future__ import annotations

import hashlib
import re
from datetime import date
from pathlib import Path
from typing import Optional

from .models import (
    DocumentCategory,
    DocumentChunk,
    DocumentCreateRequest,
    DocumentStatus,
    WealthDocumentDetail,
    WealthDocumentMeta,
)

FRONTMATTER_RE = re.compile(r"^---\s*\r?\n(.*?)\r?\n---\s*\r?\n(.*)$", re.DOTALL)


def parse_frontmatter(raw_text: str) -> tuple[dict[str, str], str]:
    """Parse simple key: value YAML-like frontmatter from markdown text."""
    match = FRONTMATTER_RE.match(raw_text.strip())
    if not match:
        raise ValueError("Document missing valid --- frontmatter --- header.")
    fm_block, body = match.group(1), match.group(2).strip()
    meta: dict[str, str] = {}
    for line in fm_block.splitlines():
        line = line.strip()
        if not line or line.startswith("#") or ":" not in line:
            continue
        key, value = line.split(":", 1)
        meta[key.strip()] = value.strip()
    return meta, body


def serialize_frontmatter(meta: dict[str, str], body: str) -> str:
    """Serialize frontmatter dict and markdown body back to disk."""
    lines = ["---"]
    for key, value in meta.items():
        if value is not None and value != "":
            lines.append(f"{key}: {value}")
    lines.append("---")
    lines.append("")
    lines.append(body.strip())
    lines.append("")
    return "\n".join(lines)


def compute_is_effective(
    status: DocumentStatus,
    effective_date: date,
    expiry_date: date,
    reference_date: Optional[date] = None,
) -> bool:
    """Return True only if document is approved and within its effective window."""
    today = reference_date or date.today()
    return (
        status == DocumentStatus.APPROVED
        and effective_date <= today <= expiry_date
    )


def chunk_markdown_document(
    meta: WealthDocumentMeta,
    body: str,
    max_chars: int = 900,
) -> list[DocumentChunk]:
    """Split markdown document into section-aware chunks preserving heading hierarchy."""
    lines = body.splitlines()
    h1 = meta.title
    h2 = ""
    h3 = ""
    sections: list[tuple[str, list[str]]] = []
    current_lines: list[str] = []

    def current_path() -> str:
        parts = [p for p in (h1, h2, h3) if p]
        return " > ".join(parts)

    for line in lines:
        stripped = line.strip()
        if stripped.startswith("# "):
            if current_lines:
                sections.append((current_path(), current_lines))
                current_lines = []
            h1 = stripped[2:].strip()
            h2 = ""
            h3 = ""
        elif stripped.startswith("## "):
            if current_lines:
                sections.append((current_path(), current_lines))
                current_lines = []
            h2 = stripped[3:].strip()
            h3 = ""
        elif stripped.startswith("### "):
            if current_lines:
                sections.append((current_path(), current_lines))
                current_lines = []
            h3 = stripped[4:].strip()
        else:
            current_lines.append(line)

    if current_lines:
        sections.append((current_path(), current_lines))

    chunks: list[DocumentChunk] = []
    chunk_idx = 0
    for section_path, sec_lines in sections:
        sec_text = "\n".join(sec_lines).strip()
        if not sec_text:
            continue
        # Split oversized sections by blank-line paragraphs while keeping section context
        paragraphs = [p.strip() for p in re.split(r"\n\s*\n", sec_text) if p.strip()]
        buffer = ""
        for para in paragraphs:
            candidate = f"{buffer}\n\n{para}".strip() if buffer else para
            if len(candidate) <= max_chars or not buffer:
                buffer = candidate
            else:
                chunk_idx += 1
                chunks.append(
                    DocumentChunk(
                        chunk_id=f"{meta.doc_id}#{chunk_idx:02d}",
                        doc_id=meta.doc_id,
                        doc_title=meta.title,
                        category=meta.category,
                        version=meta.version,
                        status=meta.status,
                        effective_date=meta.effective_date,
                        expiry_date=meta.expiry_date,
                        risk_tiers=meta.risk_tiers,
                        section_path=section_path or meta.title,
                        text=buffer,
                        is_currently_effective=meta.is_currently_effective,
                    )
                )
                buffer = para
        if buffer:
            chunk_idx += 1
            chunks.append(
                DocumentChunk(
                    chunk_id=f"{meta.doc_id}#{chunk_idx:02d}",
                    doc_id=meta.doc_id,
                    doc_title=meta.title,
                    category=meta.category,
                    version=meta.version,
                    status=meta.status,
                    effective_date=meta.effective_date,
                    expiry_date=meta.expiry_date,
                    risk_tiers=meta.risk_tiers,
                    section_path=section_path or meta.title,
                    text=buffer,
                    is_currently_effective=meta.is_currently_effective,
                )
            )
    return chunks


class DocumentStore:
    """Loads, validates, and governs approved vs. non-approved wealth documents."""

    def __init__(self, docs_dir: Path, reference_date: Optional[date] = None) -> None:
        self.docs_dir = docs_dir
        self.docs_dir.mkdir(parents=True, exist_ok=True)
        self.reference_date = reference_date
        self.documents: dict[str, WealthDocumentDetail] = {}
        self.chunks: list[DocumentChunk] = []
        self.reload()

    def reload(self) -> None:
        self.documents.clear()
        self.chunks.clear()
        for path in sorted(self.docs_dir.glob("*.md")):
            doc = self._load_file(path)
            self.documents[doc.doc_id] = doc
            self.chunks.extend(doc.chunks)

    def _load_file(self, path: Path) -> WealthDocumentDetail:
        raw = path.read_text(encoding="utf-8")
        fm, body = parse_frontmatter(raw)
        checksum = hashlib.sha256(raw.encode("utf-8")).hexdigest()[:12]
        status = DocumentStatus(fm["status"])
        eff_date = date.fromisoformat(fm["effective_date"])
        exp_date = date.fromisoformat(fm["expiry_date"])

        # Automatically mark approved docs past expiry_date as expired in runtime view
        ref_today = self.reference_date or date.today()
        if status == DocumentStatus.APPROVED and ref_today > exp_date:
            effective_status = DocumentStatus.EXPIRED
        else:
            effective_status = status

        is_effective = compute_is_effective(
            effective_status, eff_date, exp_date, reference_date=self.reference_date
        )
        risk_tiers = [
            t.strip() for t in fm.get("risk_tiers", "").split(",") if t.strip()
        ]
        meta = WealthDocumentMeta(
            doc_id=fm["doc_id"],
            title=fm["title"],
            category=DocumentCategory(fm["category"]),
            version=fm["version"],
            status=effective_status,
            effective_date=eff_date,
            expiry_date=exp_date,
            approved_by=fm.get("approved_by", "Unknown"),
            owner=fm.get("owner", "Wealth Division"),
            supersedes=fm.get("supersedes") or None,
            superseded_by=fm.get("superseded_by") or None,
            jurisdiction=fm.get("jurisdiction") or None,
            risk_tiers=risk_tiers,
            filename=path.name,
            checksum=checksum,
            is_currently_effective=is_effective,
            chunk_count=0,
        )
        chunks = chunk_markdown_document(meta, body)
        meta.chunk_count = len(chunks)
        return WealthDocumentDetail(**meta.model_dump(), body=body, chunks=chunks)

    def list_documents(self) -> list[WealthDocumentMeta]:
        return [
            WealthDocumentMeta(**doc.model_dump(exclude={"body", "chunks"}))
            for doc in sorted(
                self.documents.values(),
                key=lambda d: (not d.is_currently_effective, d.category.value, d.doc_id),
            )
        ]

    def get_document(self, doc_id: str) -> Optional[WealthDocumentDetail]:
        return self.documents.get(doc_id)

    def create_document(self, req: DocumentCreateRequest) -> WealthDocumentDetail:
        safe_id = re.sub(r"[^A-Za-z0-9_-]", "-", req.doc_id).strip("-")
        if not safe_id:
            raise ValueError("Invalid doc_id.")
        if safe_id in self.documents:
            raise ValueError(f"Document '{safe_id}' already exists.")
        filename = f"{safe_id}.md"
        target_path = self.docs_dir / filename
        fm_dict = {
            "doc_id": safe_id,
            "title": req.title,
            "category": req.category.value,
            "version": req.version,
            "status": req.status.value,
            "effective_date": req.effective_date.isoformat(),
            "expiry_date": req.expiry_date.isoformat(),
            "approved_by": req.approved_by,
            "owner": req.owner,
            "risk_tiers": ", ".join(req.risk_tiers),
        }
        target_path.write_text(serialize_frontmatter(fm_dict, req.body), encoding="utf-8")
        self.reload()
        return self.documents[safe_id]

    def update_status(
        self,
        doc_id: str,
        status: DocumentStatus,
        superseded_by: Optional[str] = None,
        approved_by: Optional[str] = None,
    ) -> WealthDocumentDetail:
        doc = self.documents.get(doc_id)
        if not doc:
            raise KeyError(f"Document '{doc_id}' not found.")
        path = self.docs_dir / doc.filename
        raw = path.read_text(encoding="utf-8")
        fm, body = parse_frontmatter(raw)
        fm["status"] = status.value
        if superseded_by is not None:
            fm["superseded_by"] = superseded_by
        if approved_by is not None:
            fm["approved_by"] = approved_by
        path.write_text(serialize_frontmatter(fm, body), encoding="utf-8")
        self.reload()
        return self.documents[doc_id]
