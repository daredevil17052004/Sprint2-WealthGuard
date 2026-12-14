import React, { useState } from "react";
import { CheckCircle2, Eye, FilePlus2, FileWarning, ShieldOff, X } from "lucide-react";
import { api } from "../api";
import type {
  DocumentCategory,
  DocumentStatus,
  WealthDocumentDetail,
  WealthDocumentMeta,
} from "../types";

interface GovernancePanelProps {
  documents: WealthDocumentMeta[];
  onRefresh: () => Promise<void>;
}

const CATEGORY_LABELS: Record<DocumentCategory, string> = {
  investment_policy: "Investment Policy",
  tax_rule: "Tax Rule",
  product_brochure: "Product Brochure",
};

export const GovernancePanel: React.FC<GovernancePanelProps> = ({
  documents,
  onRefresh,
}) => {
  const [selectedDoc, setSelectedDoc] = useState<WealthDocumentDetail | null>(null);
  const [showCreate, setShowCreate] = useState(false);
  const [busyId, setBusyId] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  // Create form state
  const [docId, setDocId] = useState("PROD-SOV-GOLD-2026");
  const [title, setTitle] = useState("Sovereign Gold Deposit Tranche Brochure");
  const [category, setCategory] = useState<DocumentCategory>("product_brochure");
  const [version, setVersion] = useState("v1.0");
  const [status, setStatus] = useState<DocumentStatus>("approved");
  const [effectiveDate, setEffectiveDate] = useState("2026-06-01");
  const [expiryDate, setExpiryDate] = useState("2027-06-01");
  const [body, setBody] = useState(
    "## 1. Product Terms\n- Minimum subscription is 10 grams equivalent.\n- Eligible for Conservative, Moderate, and Growth clients.\n- Sovereign-backed 2.5% annual coupon payable semi-annually; 8-year tenure with exit window after Year 5."
  );

  const openDocument = async (id: string) => {
    setError(null);
    try {
      const detail = await api.getDocument(id);
      setSelectedDoc(detail);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load document");
    }
  };

  const changeStatus = async (id: string, nextStatus: DocumentStatus) => {
    setBusyId(id);
    setError(null);
    try {
      await api.updateDocumentStatus(id, {
        status: nextStatus,
        approved_by:
          nextStatus === "approved"
            ? "Wealth Compliance Officer"
            : "Pending Compliance Review",
      });
      await onRefresh();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to update status");
    } finally {
      setBusyId(null);
    }
  };

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setBusyId("create");
    try {
      await api.createDocument({
        doc_id: docId,
        title,
        category,
        version,
        status,
        effective_date: effectiveDate,
        expiry_date: expiryDate,
        approved_by:
          status === "approved"
            ? "Product Approval Committee"
            : "Pending Compliance Review",
        owner: "Wealth Policy & Product Desk",
        risk_tiers: ["Conservative", "Moderate", "Growth"],
        body,
      });
      setShowCreate(false);
      await onRefresh();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to create document");
    } finally {
      setBusyId(null);
    }
  };

  const statusBadge = (doc: WealthDocumentMeta) => {
    if (doc.is_currently_effective) {
      return (
        <span className="status-badge status-grounded">
          <CheckCircle2 size={12} /> APPROVED & EFFECTIVE
        </span>
      );
    }
    if (doc.status === "superseded") {
      return (
        <span className="status-badge status-abstained">
          <FileWarning size={12} /> SUPERSEDED
        </span>
      );
    }
    return (
      <span className="status-badge status-blocked">
        <ShieldOff size={12} /> {doc.status.toUpperCase()}
      </span>
    );
  };

  return (
    <div className="card">
      <div className="card-header">
        <h2 className="card-title">
          Document Governance Repository ({documents.length} documents)
        </h2>
        <button
          type="button"
          className="btn-primary"
          onClick={() => setShowCreate(true)}
        >
          <FilePlus2 size={15} /> Publish Policy / Brochure
        </button>
      </div>
      <div className="card-body">
        {error && (
          <div className="banner banner-block" style={{ marginBottom: 12 }}>
            {error}
          </div>
        )}
        <p style={{ marginTop: 0, fontSize: 13, color: "#475569" }}>
          Only documents marked <strong>APPROVED & EFFECTIVE</strong> are indexed for live RM
          advisory responses. Superseded, draft, and expired documents are blocked from grounding
          and trigger compliance warnings if matched.
        </p>
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th>Document</th>
                <th>Category</th>
                <th>Version</th>
                <th>Governance Status</th>
                <th>Effective Window</th>
                <th>Chunks</th>
                <th>Actions</th>
              </tr>
            </thead>
            <tbody>
              {documents.map((doc) => (
                <tr key={doc.doc_id}>
                  <td>
                    <div style={{ fontWeight: 700 }}>{doc.doc_id}</div>
                    <div style={{ fontSize: 12.5, color: "#334155" }}>{doc.title}</div>
                    <div style={{ fontSize: 11, color: "#64748b" }}>
                      Owner: {doc.owner}
                    </div>
                  </td>
                  <td>{CATEGORY_LABELS[doc.category]}</td>
                  <td>
                    <strong>{doc.version}</strong>
                  </td>
                  <td>
                    {statusBadge(doc)}
                    {doc.superseded_by && (
                      <div style={{ fontSize: 11, color: "#b45309", marginTop: 4 }}>
                        Replaced by {doc.superseded_by}
                      </div>
                    )}
                  </td>
                  <td style={{ fontSize: 12 }}>
                    {doc.effective_date} → {doc.expiry_date}
                  </td>
                  <td>{doc.chunk_count}</td>
                  <td>
                    <div style={{ display: "flex", gap: 6, flexWrap: "wrap" }}>
                      <button
                        type="button"
                        className="btn-secondary"
                        onClick={() => openDocument(doc.doc_id)}
                      >
                        <Eye size={13} /> Inspect
                      </button>
                      {doc.status !== "approved" ? (
                        <button
                          type="button"
                          className="btn-secondary"
                          disabled={busyId === doc.doc_id}
                          onClick={() => changeStatus(doc.doc_id, "approved")}
                        >
                          Approve
                        </button>
                      ) : (
                        <button
                          type="button"
                          className="btn-secondary"
                          disabled={busyId === doc.doc_id}
                          onClick={() => changeStatus(doc.doc_id, "superseded")}
                        >
                          Supersede
                        </button>
                      )}
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      {selectedDoc && (
        <div className="modal-backdrop" onClick={() => setSelectedDoc(null)}>
          <div className="modal" onClick={(e) => e.stopPropagation()}>
            <div className="card-header">
              <div>
                <h3 className="card-title">
                  {selectedDoc.doc_id} ({selectedDoc.version}) — {selectedDoc.title}
                </h3>
                <div style={{ fontSize: 12, color: "#64748b", marginTop: 3 }}>
                  Approved by: {selectedDoc.approved_by} | Checksum: {selectedDoc.checksum}
                </div>
              </div>
              <button
                type="button"
                className="btn-secondary"
                onClick={() => setSelectedDoc(null)}
              >
                <X size={14} /> Close
              </button>
            </div>
            <div className="modal-body">
              <div className="doc-pre">{selectedDoc.body}</div>
            </div>
          </div>
        </div>
      )}

      {showCreate && (
        <div className="modal-backdrop" onClick={() => setShowCreate(false)}>
          <div className="modal" onClick={(e) => e.stopPropagation()}>
            <div className="card-header">
              <h3 className="card-title">Publish New Policy, Tax Rule, or Brochure</h3>
              <button
                type="button"
                className="btn-secondary"
                onClick={() => setShowCreate(false)}
              >
                <X size={14} /> Close
              </button>
            </div>
            <form className="modal-body" onSubmit={handleCreate}>
              <div className="controls-row">
                <div className="field">
                  <label>Document ID</label>
                  <input value={docId} onChange={(e) => setDocId(e.target.value)} required />
                </div>
                <div className="field">
                  <label>Category</label>
                  <select
                    value={category}
                    onChange={(e) => setCategory(e.target.value as DocumentCategory)}
                  >
                    <option value="investment_policy">Investment Policy</option>
                    <option value="tax_rule">Tax Rule</option>
                    <option value="product_brochure">Product Brochure</option>
                  </select>
                </div>
                <div className="field">
                  <label>Version</label>
                  <input value={version} onChange={(e) => setVersion(e.target.value)} required />
                </div>
              </div>
              <div className="controls-row">
                <div className="field">
                  <label>Status</label>
                  <select
                    value={status}
                    onChange={(e) => setStatus(e.target.value as DocumentStatus)}
                  >
                    <option value="approved">Approved</option>
                    <option value="draft">Draft (Unapproved)</option>
                    <option value="superseded">Superseded</option>
                  </select>
                </div>
                <div className="field">
                  <label>Effective Date</label>
                  <input
                    type="date"
                    value={effectiveDate}
                    onChange={(e) => setEffectiveDate(e.target.value)}
                    required
                  />
                </div>
                <div className="field">
                  <label>Expiry Date</label>
                  <input
                    type="date"
                    value={expiryDate}
                    onChange={(e) => setExpiryDate(e.target.value)}
                    required
                  />
                </div>
              </div>
              <div className="field" style={{ marginBottom: 12 }}>
                <label>Document Title</label>
                <input value={title} onChange={(e) => setTitle(e.target.value)} required />
              </div>
              <div className="field" style={{ marginBottom: 14 }}>
                <label>Markdown Content</label>
                <textarea
                  rows={7}
                  value={body}
                  onChange={(e) => setBody(e.target.value)}
                  required
                />
              </div>
              <div style={{ display: "flex", justifyContent: "flex-end", gap: 8 }}>
                <button
                  type="button"
                  className="btn-secondary"
                  onClick={() => setShowCreate(false)}
                >
                  Cancel
                </button>
                <button type="submit" className="btn-primary" disabled={busyId === "create"}>
                  {busyId === "create" ? "Indexing..." : "Save & Re-Index"}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
};
