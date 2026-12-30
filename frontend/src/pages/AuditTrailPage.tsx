import React, { useEffect, useState } from "react";
import { Activity, Download, ShieldAlert, ShieldCheck, Upload } from "lucide-react";
import { EmptyState, ErrorAlert, LoadingState } from "../components/FeedbackStates";
import { HashDisplay } from "../components/HashDisplay";
import { StatusBadge } from "../components/StatusBadge";
import { TabHeroBanner } from "../components/TabHeroBanner";
import { useGovAuth } from "../context/GovAuthContext";
import { api } from "../services/api";
import type {
  AuditChainIntegrity,
  AuditCheckpoint,
  AuditEvent,
  Pagination,
  RewriteSimulationReport,
} from "../types/registry";
import { downloadJsonFile, formatDateTime } from "../utils/format";

export const AuditTrailPage: React.FC = () => {
  const { user } = useGovAuth();
  const isStateHq = user?.role === "STATE_HQ";
  const [events, setEvents] = useState<AuditEvent[]>([]);
  const [checkpoints, setCheckpoints] = useState<AuditCheckpoint[]>([]);
  const [integrity, setIntegrity] = useState<AuditChainIntegrity | null>(null);
  const [eventTypes, setEventTypes] = useState<string[]>([]);
  const [pagination, setPagination] = useState<Pagination>({
    page: 1,
    per_page: 25,
    total: 0,
    pages: 0,
    has_next: false,
    has_prev: false,
  });

  const [filterType, setFilterType] = useState("");
  const [filterRegistryId, setFilterRegistryId] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [checkpointing, setCheckpointing] = useState(false);

  // External checkpoint verifier
  const [externalJson, setExternalJson] = useState("");
  const [externalResult, setExternalResult] = useState<{
    valid: boolean;
    verdict: string;
    signature_valid: boolean;
    head_matches_database: boolean;
  } | null>(null);
  const [externalError, setExternalError] = useState<string | null>(null);
  const [simulatingRewrite, setSimulatingRewrite] = useState(false);
  const [rewriteSim, setRewriteSim] = useState<RewriteSimulationReport | null>(null);

  const load = async (page = 1) => {
    setLoading(true);
    setError(null);
    try {
      const res = await api.listAudit({
        event_type: filterType || undefined,
        registry_id: filterRegistryId || undefined,
        page,
        per_page: 25,
      });
      setEvents(res.events);
      setCheckpoints(res.checkpoints);
      setIntegrity(res.chain_integrity);
      setEventTypes(res.event_types);
      setPagination(res.pagination);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load audit trail.");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    load(1);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [filterType]);

  const handleCreateCheckpoint = async () => {
    setCheckpointing(true);
    setError(null);
    try {
      await api.createCheckpoint();
      await load(1);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to create checkpoint.");
    } finally {
      setCheckpointing(false);
    }
  };

  const handleVerifyExternalCheckpoint = async () => {
    setExternalError(null);
    setExternalResult(null);
    try {
      const parsed = JSON.parse(externalJson);
      const res = await api.verifyExternalCheckpoint(parsed);
      setExternalResult(res);
    } catch (err) {
      setExternalError(
        err instanceof SyntaxError
          ? "Invalid JSON format. Paste an exported checkpoint JSON."
          : err instanceof Error
          ? err.message
          : "Verification failed."
      );
    }
  };

  return (
    <div className="space-y-6">
      <TabHeroBanner
        eyebrow="Tamper-Evident Ledger • SHA-256 Chain"
        title="Tamper-Evident Audit Trail"
        description="Hash-linked SHA-256 event log anchored by exportable ML-DSA-65 signed chain-head checkpoints to detect full-database history rewrites."
        imageSrc="/images/tabs/tab-audit.jpg"
        imageAlt="Hash-linked ledger blocks and cryptographic checkpoint seal illustration"
        badge="Append-Only Triggers"
        actions={
          isStateHq ? (
            <>
              <button
                type="button"
                onClick={async () => {
                  setSimulatingRewrite(true);
                  setError(null);
                  try {
                    const res = await api.simulateAuditRewrite();
                    setRewriteSim(res);
                  } catch (err) {
                    setError(err instanceof Error ? err.message : "Rewrite simulation failed.");
                  } finally {
                    setSimulatingRewrite(false);
                  }
                }}
                disabled={simulatingRewrite || checkpoints.length === 0}
                className="btn-danger text-xs"
                title="Simulates full DB history rewrite in memory without altering the audit log"
              >
                <ShieldAlert className="h-4 w-4" />
                {simulatingRewrite ? "Simulating..." : "Simulate DB Rewrite Attack"}
              </button>
              <button
                type="button"
                onClick={handleCreateCheckpoint}
                disabled={checkpointing || !integrity || integrity.total_events === 0}
                className="btn-primary text-xs"
              >
                <ShieldCheck className="h-4 w-4" />
                {checkpointing ? "Signing Head..." : "Create Signed Checkpoint"}
              </button>
            </>
          ) : undefined
        }
      />

      {rewriteSim && (
        <div className="panel border-amber-300 bg-amber-50/50 p-5 space-y-2.5 text-xs">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <p className="font-bold text-amber-950 text-sm">
              Sandbox Attack Result: {rewriteSim.verdict}
            </p>
            <span className="rounded bg-white border border-amber-200 px-2 py-0.5 font-medium text-slate-700">
              Main DB Altered: {rewriteSim.database_altered ? "YES" : "NO (In-Memory Clone)"}
            </span>
          </div>
          <p className="text-amber-900 leading-relaxed">{rewriteSim.explanation}</p>
          <div className="grid grid-cols-1 md:grid-cols-2 gap-3 pt-1">
            <div className="p-2.5 rounded bg-white border border-amber-200">
              <p className="text-slate-500">Original Signed Checkpoint Head</p>
              <HashDisplay value={rewriteSim.original_signed_head_hash} full />
            </div>
            <div className="p-2.5 rounded bg-white border border-red-200">
              <p className="text-slate-500">Rewritten Chain Head (Forged)</p>
              <HashDisplay value={rewriteSim.rewritten_head_hash} full />
            </div>
          </div>
          <p className="font-semibold text-slate-800">
            Hash Chain Alone Detects:{" "}
            <span className="text-red-700">
              {rewriteSim.hash_chain_alone_detects_rewrite ? "YES" : "NO (Bypassed by full rewrite)"}
            </span>{" "}
            • ML-DSA-65 Checkpoint Detects:{" "}
            <span className="text-emerald-700">
              {rewriteSim.checkpoint_detects_rewrite ? "YES (Caught!)" : "NO"}
            </span>
          </p>
        </div>
      )}

      {/* Integrity Banner */}
      {integrity && (
        <div
          className={`panel p-5 border-2 ${
            integrity.chain_valid
              ? "border-emerald-200 bg-emerald-50/40"
              : "border-red-300 bg-red-50/50"
          }`}
        >
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="flex items-center gap-3">
              {integrity.chain_valid ? (
                <ShieldCheck className="h-6 w-6 text-emerald-600" />
              ) : (
                <ShieldAlert className="h-6 w-6 text-red-600" />
              )}
              <div>
                <p className="text-sm font-bold text-slate-900">
                  Audit Chain Integrity: {integrity.status} ({integrity.total_events} events)
                </p>
                {integrity.chain_head_hash && (
                  <div className="mt-1 flex items-center gap-2 text-xs text-slate-600">
                    <span>Chain Head:</span>
                    <HashDisplay value={integrity.chain_head_hash} />
                  </div>
                )}
              </div>
            </div>
            <StatusBadge status={integrity.status} size="md" />
          </div>
          {integrity.security_limitation && (
            <p className="mt-3 pt-3 border-t border-slate-200/80 text-xs text-slate-600 leading-relaxed">
              <strong>Security Boundary Note:</strong> {integrity.security_limitation}
            </p>
          )}
        </div>
      )}

      {/* Checkpoints + External Verify */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <div className="panel">
          <div className="panel-header">
            <h3 className="text-sm font-semibold text-slate-900">Signed Chain-Head Checkpoints</h3>
          </div>
          {checkpoints.length === 0 ? (
            <p className="p-5 text-xs text-slate-500">
              No checkpoints created yet. Click &ldquo;Create Signed Checkpoint&rdquo; to anchor the
              current chain head with ML-DSA-65.
            </p>
          ) : (
            <div className="divide-y divide-slate-100 max-h-64 overflow-y-auto">
              {checkpoints.map((cp) => (
                <div
                  key={cp.checkpoint_id}
                  className="px-5 py-3 flex items-center justify-between gap-3 text-xs"
                >
                  <div className="space-y-1 min-w-0">
                    <p className="font-mono font-semibold text-slate-900">
                      {cp.checkpoint_id} (seq #{cp.sequence_number}, {cp.event_count} events)
                    </p>
                    <HashDisplay value={cp.chain_head_hash} label="Head:" />
                    <p className="text-slate-500">{formatDateTime(cp.created_at)}</p>
                  </div>
                  <button
                    type="button"
                    onClick={() => downloadJsonFile(cp, `${cp.checkpoint_id}.json`)}
                    className="btn-secondary px-2.5 py-1 text-xs shrink-0"
                  >
                    <Download className="h-3.5 w-3.5" /> Export
                  </button>
                </div>
              ))}
            </div>
          )}
        </div>

        <div className="panel">
          <div className="panel-header">
            <div className="flex items-center gap-2">
              <Upload className="h-4 w-4 text-blue-600" />
              <h3 className="text-sm font-semibold text-slate-900">
                Verify External Checkpoint JSON
              </h3>
            </div>
          </div>
          <div className="panel-body space-y-3">
            <textarea
              rows={4}
              className="form-input font-mono text-xs"
              placeholder='Paste exported checkpoint JSON to detect database-level history rewriting...'
              value={externalJson}
              onChange={(e) => setExternalJson(e.target.value)}
            />
            <button
              type="button"
              onClick={handleVerifyExternalCheckpoint}
              disabled={!externalJson.trim()}
              className="btn-secondary text-xs"
            >
              Verify Against Live Audit Log
            </button>
            {externalError && <p className="text-xs text-red-600">{externalError}</p>}
            {externalResult && (
              <div
                className={`rounded p-3 text-xs border ${
                  externalResult.valid
                    ? "bg-emerald-50 border-emerald-200 text-emerald-800"
                    : "bg-red-50 border-red-200 text-red-800"
                }`}
              >
                <strong>Verdict: {externalResult.verdict}</strong> • Signature Valid:{" "}
                {String(externalResult.signature_valid)} • Head Matches DB:{" "}
                {String(externalResult.head_matches_database)}
              </div>
            )}
          </div>
        </div>
      </div>

      {/* Filters */}
      <form
        onSubmit={(e) => {
          e.preventDefault();
          load(1);
        }}
        className="panel p-4 flex flex-wrap gap-3 items-center"
      >
        <input
          type="text"
          className="form-input w-full sm:w-64 font-mono text-xs"
          placeholder="Filter by Registry ID..."
          value={filterRegistryId}
          onChange={(e) => setFilterRegistryId(e.target.value)}
        />
        <select
          className="form-input w-full sm:w-64 text-xs"
          value={filterType}
          onChange={(e) => setFilterType(e.target.value)}
        >
          <option value="">All Event Types</option>
          {eventTypes.map((et) => (
            <option key={et} value={et}>
              {et}
            </option>
          ))}
        </select>
        <button type="submit" className="btn-primary text-xs">
          Apply Filter
        </button>
        <button
          type="button"
          onClick={() => {
            setFilterRegistryId("");
            setFilterType("");
          }}
          className="btn-secondary text-xs"
        >
          Clear
        </button>
      </form>

      {error && <ErrorAlert message={error} onRetry={() => load(1)} />}

      {loading ? (
        <LoadingState label="Verifying hash-linked audit entries..." />
      ) : events.length === 0 ? (
        <EmptyState
          title="No Audit Events Recorded"
          description="Register or verify a land record to generate hash-linked audit entries."
        />
      ) : (
        <div className="panel overflow-hidden">
          <div className="panel-header">
            <div className="flex items-center gap-2">
              <Activity className="h-4 w-4 text-slate-600" />
              <h3 className="text-sm font-semibold text-slate-900">
                Audit Log ({pagination.total} total)
              </h3>
            </div>
          </div>
          <div className="overflow-x-auto">
            <table className="w-full text-xs">
              <thead className="bg-slate-50 border-b border-slate-200 uppercase text-slate-500">
                <tr>
                  <th className="px-4 py-2.5 text-left font-semibold">Event ID</th>
                  <th className="px-4 py-2.5 text-left font-semibold">Type</th>
                  <th className="px-4 py-2.5 text-left font-semibold">Registry ID</th>
                  <th className="px-4 py-2.5 text-left font-semibold">Previous Hash</th>
                  <th className="px-4 py-2.5 text-left font-semibold">Current Hash</th>
                  <th className="px-4 py-2.5 text-left font-semibold">Timestamp</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {events.map((evt) => (
                  <tr key={evt.event_id} className="hover:bg-slate-50">
                    <td className="px-4 py-3 font-mono text-slate-700 whitespace-nowrap">
                      {evt.event_id}
                    </td>
                    <td className="px-4 py-3 whitespace-nowrap">
                      <span className="font-mono font-semibold bg-slate-100 border border-slate-200 px-2 py-0.5 rounded text-slate-800">
                        {evt.event_type}
                      </span>
                    </td>
                    <td className="px-4 py-3 font-mono text-blue-700 whitespace-nowrap">
                      {evt.registry_id || "—"}
                    </td>
                    <td className="px-4 py-3">
                      <HashDisplay value={evt.previous_event_hash} />
                    </td>
                    <td className="px-4 py-3">
                      <HashDisplay value={evt.current_event_hash} />
                    </td>
                    <td className="px-4 py-3 text-slate-500 whitespace-nowrap">
                      {formatDateTime(evt.timestamp)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          {pagination.pages > 1 && (
            <div className="px-4 py-3 bg-slate-50 border-t border-slate-200 flex justify-between text-xs">
              <span>
                Page {pagination.page} of {pagination.pages}
              </span>
              <div className="flex gap-2">
                <button
                  type="button"
                  disabled={!pagination.has_prev}
                  onClick={() => load(pagination.page - 1)}
                  className="btn-secondary px-2.5 py-1 text-xs"
                >
                  Prev
                </button>
                <button
                  type="button"
                  disabled={!pagination.has_next}
                  onClick={() => load(pagination.page + 1)}
                  className="btn-secondary px-2.5 py-1 text-xs"
                >
                  Next
                </button>
              </div>
            </div>
          )}
        </div>
      )}
    </div>
  );
};
