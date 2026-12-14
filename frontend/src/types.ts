export type DocumentStatus = "approved" | "superseded" | "draft" | "expired";
export type DocumentCategory = "investment_policy" | "tax_rule" | "product_brochure";
export type RiskProfile = "Conservative" | "Moderate" | "Growth" | "Aggressive";

export interface HealthInfo {
  status: string;
  total_documents: number;
  approved_effective_documents: number;
  non_approved_documents: number;
  total_chunks: number;
  gemini_configured: boolean;
  openai_configured: boolean;
}

export interface WealthDocumentMeta {
  doc_id: string;
  title: string;
  category: DocumentCategory;
  version: string;
  status: DocumentStatus;
  effective_date: string;
  expiry_date: string;
  approved_by: string;
  owner: string;
  supersedes?: string | null;
  superseded_by?: string | null;
  jurisdiction?: string | null;
  risk_tiers: string[];
  filename: string;
  checksum: string;
  is_currently_effective: boolean;
  chunk_count: number;
}

export interface DocumentChunk {
  chunk_id: string;
  doc_id: string;
  doc_title: string;
  category: DocumentCategory;
  version: string;
  status: DocumentStatus;
  effective_date: string;
  expiry_date: string;
  risk_tiers: string[];
  section_path: string;
  text: string;
  is_currently_effective: boolean;
}

export interface WealthDocumentDetail extends WealthDocumentMeta {
  body: string;
  chunks: DocumentChunk[];
}

export interface Citation {
  cite_key: string;
  chunk_id: string;
  doc_id: string;
  doc_title: string;
  category: DocumentCategory;
  version: string;
  effective_date: string;
  expiry_date: string;
  section_path: string;
  excerpt: string;
  relevance_score: number;
}

export interface ArchiveWarning {
  doc_id: string;
  doc_title: string;
  version: string;
  status: DocumentStatus;
  superseded_by?: string | null;
  section_path: string;
  relevance_score: number;
  message: string;
}

export interface ComplianceFlag {
  severity: "info" | "warning" | "block";
  code: string;
  title: string;
  detail: string;
  policy_ref?: string | null;
}

export interface AdvisoryQueryResponse {
  audit_id: string;
  query: string;
  grounding_status: "grounded" | "abstained" | "compliance_blocked";
  confidence_score: number;
  synthesis_mode_used: string;
  answer: string;
  citations: Citation[];
  archive_warnings: ArchiveWarning[];
  compliance_flags: ComplianceFlag[];
  timestamp: string;
}

export interface ExampleScenario {
  label: string;
  query: string;
  client_risk_profile: RiskProfile | null;
  category_filter: DocumentCategory | null;
  highlight: string;
}

export interface AuditLogEntry {
  audit_id: string;
  timestamp: string;
  query: string;
  client_risk_profile?: string | null;
  category_filter?: string | null;
  grounding_status: string;
  confidence_score: number;
  synthesis_mode_used: string;
  cited_docs: string[];
  archive_warning_count: number;
  compliance_flag_codes: string[];
}
