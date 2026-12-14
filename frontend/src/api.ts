import type {
  AdvisoryQueryResponse,
  AuditLogEntry,
  DocumentCategory,
  DocumentStatus,
  ExampleScenario,
  HealthInfo,
  RiskProfile,
  WealthDocumentDetail,
  WealthDocumentMeta,
} from "./types";

async function requestJson<T>(url: string, init?: RequestInit): Promise<T> {
  const res = await fetch(url, {
    headers: { "Content-Type": "application/json", ...(init?.headers ?? {}) },
    ...init,
  });
  if (!res.ok) {
    const errText = await res.text();
    throw new Error(errText || `HTTP ${res.status}`);
  }
  return res.json() as Promise<T>;
}

export const api = {
  getHealth: () => requestJson<HealthInfo>("/api/health"),
  getExamples: () => requestJson<ExampleScenario[]>("/api/examples"),
  listDocuments: () => requestJson<WealthDocumentMeta[]>("/api/documents"),
  getDocument: (docId: string) =>
    requestJson<WealthDocumentDetail>(`/api/documents/${encodeURIComponent(docId)}`),
  updateDocumentStatus: (
    docId: string,
    payload: { status: DocumentStatus; superseded_by?: string | null; approved_by?: string | null }
  ) =>
    requestJson<WealthDocumentDetail>(`/api/documents/${encodeURIComponent(docId)}/status`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    }),
  createDocument: (payload: {
    doc_id: string;
    title: string;
    category: DocumentCategory;
    version: string;
    status: DocumentStatus;
    effective_date: string;
    expiry_date: string;
    approved_by: string;
    owner: string;
    risk_tiers: string[];
    body: string;
  }) =>
    requestJson<WealthDocumentDetail>("/api/documents", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  queryAdvisor: (payload: {
    query: string;
    client_risk_profile: RiskProfile | null;
    category_filter: DocumentCategory | null;
    include_archived_audit: boolean;
    synthesis_mode: "auto" | "deterministic" | "gemini" | "openai";
    top_k?: number;
  }) =>
    requestJson<AdvisoryQueryResponse>("/api/query", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  listAudit: (limit = 50) => requestJson<AuditLogEntry[]>(`/api/audit?limit=${limit}`),
};
