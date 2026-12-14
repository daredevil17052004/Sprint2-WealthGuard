import React from "react";
import { RefreshCw } from "lucide-react";
import type { AuditLogEntry } from "../types";

interface AuditPanelProps {
  entries: AuditLogEntry[];
  onRefresh: () => Promise<void>;
}

export const AuditPanel: React.FC<AuditPanelProps> = ({ entries, onRefresh }) => {
  return (
    <div className="card">
      <div className="card-header">
        <h2 className="card-title">
          Compliance Audit Trail ({entries.length} recent queries)
        </h2>
        <button type="button" className="btn-secondary" onClick={onRefresh}>
          <RefreshCw size={13} /> Refresh Log
        </button>
      </div>
      <div className="card-body">
        {entries.length === 0 ? (
          <p style={{ margin: 0, fontSize: 13, color: "#64748b" }}>
            No RM advisory queries logged yet. Run a query in the Advisory Desk to record an
            auditable entry.
          </p>
        ) : (
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Audit ID</th>
                  <th>Timestamp</th>
                  <th>RM Query</th>
                  <th>Client Tier</th>
                  <th>Grounding Outcome</th>
                  <th>Cited Approved Versions</th>
                  <th>Flags / Warnings</th>
                </tr>
              </thead>
              <tbody>
                {entries.map((row) => (
                  <tr key={row.audit_id}>
                    <td>
                      <strong>{row.audit_id}</strong>
                    </td>
                    <td style={{ fontSize: 12, whiteSpace: "nowrap" }}>
                      {new Date(row.timestamp).toLocaleString()}
                    </td>
                    <td style={{ maxWidth: 320 }}>{row.query}</td>
                    <td>{row.client_risk_profile || "—"}</td>
                    <td>
                      <span
                        className={`status-badge ${
                          row.grounding_status === "grounded"
                            ? "status-grounded"
                            : row.grounding_status === "abstained"
                              ? "status-abstained"
                              : "status-blocked"
                        }`}
                      >
                        {row.grounding_status.toUpperCase()}
                      </span>
                    </td>
                    <td style={{ fontSize: 12 }}>
                      {row.cited_docs.length > 0 ? row.cited_docs.join(", ") : "None"}
                    </td>
                    <td style={{ fontSize: 12 }}>
                      {row.archive_warning_count > 0 && (
                        <div style={{ color: "#b45309", fontWeight: 600 }}>
                          {row.archive_warning_count} archive/draft warning(s)
                        </div>
                      )}
                      {row.compliance_flag_codes.length > 0
                        ? row.compliance_flag_codes.join(", ")
                        : "—"}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
};
