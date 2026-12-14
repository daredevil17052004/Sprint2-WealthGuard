import React, { useEffect, useState } from "react";
import {
  AlertTriangle,
  BookOpen,
  CheckCircle2,
  ClipboardList,
  FileCheck2,
  MessageSquareText,
  Send,
  ShieldAlert,
  ShieldCheck,
  Sparkles,
} from "lucide-react";
import { api } from "./api";
import { AuditPanel } from "./components/AuditPanel";
import { GovernancePanel } from "./components/GovernancePanel";
import { RichAnswer } from "./components/RichAnswer";
import type {
  AdvisoryQueryResponse,
  AuditLogEntry,
  DocumentCategory,
  ExampleScenario,
  HealthInfo,
  RiskProfile,
  WealthDocumentMeta,
} from "./types";

type Tab = "advisory" | "governance" | "audit";

export const App: React.FC = () => {
  const [tab, setTab] = useState<Tab>("advisory");
  const [health, setHealth] = useState<HealthInfo | null>(null);
  const [examples, setExamples] = useState<ExampleScenario[]>([]);
  const [documents, setDocuments] = useState<WealthDocumentMeta[]>([]);
  const [auditEntries, setAuditEntries] = useState<AuditLogEntry[]>([]);

  // Advisory Desk form state
  const [query, setQuery] = useState("");
  const [riskProfile, setRiskProfile] = useState<RiskProfile | "">("");
  const [categoryFilter, setCategoryFilter] = useState<DocumentCategory | "">("");
  const [synthesisMode, setSynthesisMode] = useState<
    "auto" | "deterministic" | "gemini" | "openai"
  >("auto");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [response, setResponse] = useState<AdvisoryQueryResponse | null>(null);
  const [activeCiteKey, setActiveCiteKey] = useState<string | null>(null);

  const loadWorkspaceData = async () => {
    try {
      const [h, ex, docs, aud] = await Promise.all([
        api.getHealth(),
        api.getExamples(),
        api.listDocuments(),
        api.listAudit(50),
      ]);
      setHealth(h);
      setExamples(ex);
      setDocuments(docs);
      setAuditEntries(aud);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to connect to backend API");
    }
  };

  useEffect(() => {
    void loadWorkspaceData();
  }, []);

  const runQuery = async (
    overrideQuery?: string,
    overrideRisk?: RiskProfile | "",
    overrideCat?: DocumentCategory | ""
  ) => {
    const finalQuery = (overrideQuery ?? query).trim();
    if (finalQuery.length < 3) return;
    setLoading(true);
    setError(null);
    setActiveCiteKey(null);
    try {
      const res = await api.queryAdvisor({
        query: finalQuery,
        client_risk_profile: (overrideRisk ?? riskProfile) || null,
        category_filter: (overrideCat ?? categoryFilter) || null,
        include_archived_audit: false,
        synthesis_mode: synthesisMode,
        top_k: 5,
      });
      setResponse(res);
      if (res.citations.length > 0) {
        setActiveCiteKey(res.citations[0].cite_key);
      }
      const aud = await api.listAudit(50);
      setAuditEntries(aud);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Query failed");
    } finally {
      setLoading(false);
    }
  };

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    void runQuery();
  };

  const handleSelectScenario = (sc: ExampleScenario) => {
    const nextRisk = sc.client_risk_profile ?? "";
    const nextCat = sc.category_filter ?? "";
    setQuery(sc.query);
    setRiskProfile(nextRisk);
    setCategoryFilter(nextCat);
    void runQuery(sc.query, nextRisk, nextCat);
  };

  const handleSelectCite = (citeKey: string) => {
    setActiveCiteKey(citeKey);
    const el = document.getElementById(`cite-card-${citeKey}`);
    if (el) {
      el.scrollIntoView({ behavior: "smooth", block: "nearest" });
    }
  };

  return (
    <div className="app-shell">
      <header className="topbar">
        <div className="brand">
          <div className="brand-icon">
            <ShieldCheck size={20} color="#ffffff" />
          </div>
          <div>
            <h1>WealthGuard RM Advisory</h1>
            <p>
              Policy-, Tax- & Brochure-Grounded Relationship Manager Workbench
            </p>
          </div>
        </div>

        <nav className="nav-tabs" aria-label="Primary Navigation">
          <button
            type="button"
            className={`nav-tab ${tab === "advisory" ? "active" : ""}`}
            onClick={() => setTab("advisory")}
          >
            <MessageSquareText size={15} /> RM Advisory Desk
          </button>
          <button
            type="button"
            className={`nav-tab ${tab === "governance" ? "active" : ""}`}
            onClick={() => setTab("governance")}
          >
            <FileCheck2 size={15} /> Policy & Brochure Governance
          </button>
          <button
            type="button"
            className={`nav-tab ${tab === "audit" ? "active" : ""}`}
            onClick={() => setTab("audit")}
          >
            <ClipboardList size={15} /> Compliance Audit Trail
          </button>
        </nav>

        <div className="health-pills">
          {health && (
            <>
              <span className="pill pill-approved">
                <CheckCircle2 size={12} /> {health.approved_effective_documents} Approved Active
              </span>
              <span className="pill pill-muted">
                {health.non_approved_documents} Excluded (Superseded/Draft)
              </span>
            </>
          )}
        </div>
      </header>

      <main className="workspace">
        {tab === "advisory" && (
          <div className="advisory-grid">
            <div>
              <div className="card">
                <div className="card-header">
                  <h2 className="card-title">
                    <Sparkles size={16} color="#2563eb" /> Ask Approved Wealth Material
                  </h2>
                  <span style={{ fontSize: 12, color: "#64748b" }}>
                    Strict Approved-Only Grounding
                  </span>
                </div>
                <div className="card-body">
                  <form className="query-box" onSubmit={handleSubmit}>
                    <div className="controls-row">
                      <div className="field">
                        <label htmlFor="risk-select">Client RPQ Risk Tier</label>
                        <select
                          id="risk-select"
                          value={riskProfile}
                          onChange={(e) =>
                            setRiskProfile(e.target.value as RiskProfile | "")
                          }
                        >
                          <option value="">Any / Unspecified</option>
                          <option value="Conservative">Conservative</option>
                          <option value="Moderate">Moderate</option>
                          <option value="Growth">Growth</option>
                          <option value="Aggressive">Aggressive</option>
                        </select>
                      </div>
                      <div className="field">
                        <label htmlFor="cat-select">Material Scope</label>
                        <select
                          id="cat-select"
                          value={categoryFilter}
                          onChange={(e) =>
                            setCategoryFilter(
                              e.target.value as DocumentCategory | ""
                            )
                          }
                        >
                          <option value="">All Approved Material</option>
                          <option value="investment_policy">Investment Policies</option>
                          <option value="tax_rule">Tax Rules</option>
                          <option value="product_brochure">Product Brochures</option>
                        </select>
                      </div>
                      <div className="field">
                        <label htmlFor="synth-select">Synthesis Mode</label>
                        <select
                          id="synth-select"
                          value={synthesisMode}
                          onChange={(e) =>
                            setSynthesisMode(
                              e.target.value as
                                | "auto"
                                | "deterministic"
                                | "gemini"
                                | "openai"
                            )
                          }
                        >
                          <option value="auto">Auto (LLM if keyed, else Offline)</option>
                          <option value="deterministic">
                            Offline Deterministic Extractive
                          </option>
                          <option value="gemini" disabled={!health?.gemini_configured}>
                            Gemini {health?.gemini_configured ? "" : "(No API Key)"}
                          </option>
                          <option value="openai" disabled={!health?.openai_configured}>
                            OpenAI {health?.openai_configured ? "" : "(No API Key)"}
                          </option>
                        </select>
                      </div>
                    </div>

                    <div className="query-input-row">
                      <textarea
                        className="query-textarea"
                        placeholder="Ask about asset allocation caps, senior citizen lock-in rules, capital gains tax rates, NRI TDS, or product eligibility..."
                        value={query}
                        onChange={(e) => setQuery(e.target.value)}
                      />
                      <button
                        type="submit"
                        className="btn-primary"
                        disabled={loading || query.trim().length < 3}
                      >
                        <Send size={14} /> {loading ? "Verifying..." : "Get Grounded Answer"}
                      </button>
                    </div>
                  </form>

                  {examples.length > 0 && (
                    <div className="examples-wrap">
                      <div className="examples-label">
                        RM Compliance & Grounding Scenarios
                      </div>
                      <div className="examples-list">
                        {examples.map((sc) => (
                          <button
                            key={sc.label}
                            type="button"
                            className="example-chip"
                            title={sc.highlight}
                            onClick={() => handleSelectScenario(sc)}
                          >
                            {sc.label}
                          </button>
                        ))}
                      </div>
                    </div>
                  )}
                </div>
              </div>

              {error && (
                <div className="banner banner-block" style={{ marginTop: 14 }}>
                  <ShieldAlert size={16} />
                  <div>{error}</div>
                </div>
              )}

              {response && (
                <div className="card response-card">
                  <div className="card-header">
                    <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
                      <span
                        className={`status-badge ${
                          response.grounding_status === "grounded"
                            ? "status-grounded"
                            : response.grounding_status === "abstained"
                              ? "status-abstained"
                              : "status-blocked"
                        }`}
                      >
                        {response.grounding_status === "grounded" && "GROUNDED IN APPROVED MATERIAL"}
                        {response.grounding_status === "abstained" && "ABSTAINED — NO APPROVED EVIDENCE"}
                        {response.grounding_status === "compliance_blocked" &&
                          "COMPLIANCE GUARDRAIL TRIGGERED"}
                      </span>
                      <span style={{ fontSize: 12, color: "#64748b" }}>
                        Confidence: {(response.confidence_score * 100).toFixed(0)}%
                      </span>
                    </div>
                    <span style={{ fontSize: 11.5, color: "#64748b" }}>
                      {response.audit_id} • {response.synthesis_mode_used}
                    </span>
                  </div>

                  <div className="card-body">
                    {(response.compliance_flags.length > 0 ||
                      response.archive_warnings.length > 0) && (
                      <div className="banner-stack">
                        {response.compliance_flags.map((flag) => (
                          <div
                            key={flag.code}
                            className={`banner ${
                              flag.severity === "block"
                                ? "banner-block"
                                : flag.severity === "warning"
                                  ? "banner-warning"
                                  : "banner-info"
                            }`}
                          >
                            <ShieldAlert size={16} style={{ flexShrink: 0, marginTop: 2 }} />
                            <div>
                              <strong>{flag.title}</strong>
                              {flag.policy_ref ? ` (${flag.policy_ref})` : ""}: {flag.detail}
                            </div>
                          </div>
                        ))}

                        {response.archive_warnings.map((warn) => (
                          <div key={warn.doc_id} className="banner banner-warning">
                            <AlertTriangle size={16} style={{ flexShrink: 0, marginTop: 2 }} />
                            <div>
                              <strong>Excluded {warn.status.toUpperCase()} Material:</strong>{" "}
                              {warn.message}
                            </div>
                          </div>
                        ))}
                      </div>
                    )}

                    <RichAnswer
                      text={response.answer}
                      activeCiteKey={activeCiteKey}
                      onSelectCite={handleSelectCite}
                    />
                  </div>
                </div>
              )}
            </div>

            <aside className="card">
              <div className="card-header">
                <h2 className="card-title">
                  <BookOpen size={16} color="#2563eb" /> Verified Approved Citations
                </h2>
                <span style={{ fontSize: 12, color: "#64748b" }}>
                  {response ? `${response.citations.length} source(s)` : "Ready"}
                </span>
              </div>
              <div className="card-body">
                {!response ? (
                  <p style={{ margin: 0, fontSize: 13, color: "#64748b", lineHeight: 1.55 }}>
                    Run any advisory question or choose a compliance scenario on the left. Every
                    claim in the RM brief links directly to verbatim sections of currently approved,
                    in-date documents here.
                  </p>
                ) : response.citations.length === 0 ? (
                  <p style={{ margin: 0, fontSize: 13, color: "#b45309", lineHeight: 1.55 }}>
                    No currently approved citations met the grounding threshold. The assistant
                    abstained to prevent unapproved or fabricated advice.
                  </p>
                ) : (
                  response.citations.map((cite) => (
                    <div
                      key={cite.cite_key}
                      id={`cite-card-${cite.cite_key}`}
                      className={`citation-card ${
                        activeCiteKey === cite.cite_key ? "highlighted" : ""
                      }`}
                      onClick={() => setActiveCiteKey(cite.cite_key)}
                    >
                      <div className="citation-meta">
                        <div style={{ display: "flex", alignItems: "center", gap: 6 }}>
                          <span className="cite-btn active">{cite.cite_key}</span>
                          <strong style={{ fontSize: 13 }}>
                            {cite.doc_id} ({cite.version})
                          </strong>
                        </div>
                        <span style={{ fontSize: 11, color: "#047857", fontWeight: 600 }}>
                          Eff. {cite.effective_date}
                        </span>
                      </div>
                      <div className="citation-section">{cite.section_path}</div>
                      <div className="citation-excerpt">{cite.excerpt}</div>
                    </div>
                  ))
                )}
              </div>
            </aside>
          </div>
        )}

        {tab === "governance" && (
          <GovernancePanel documents={documents} onRefresh={loadWorkspaceData} />
        )}

        {tab === "audit" && (
          <AuditPanel
            entries={auditEntries}
            onRefresh={async () => {
              const aud = await api.listAudit(50);
              setAuditEntries(aud);
            }}
          />
        )}
      </main>
    </div>
  );
};

export default App;
