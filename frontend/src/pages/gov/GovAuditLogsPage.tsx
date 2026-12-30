import React, { useCallback, useEffect, useMemo, useState } from "react";
import { History, Search } from "lucide-react";
import { ErrorAlert } from "../../components/FeedbackStates";
import {
  GovEmptyState,
  GovPageHeader,
  GovTableSkeleton,
} from "../../components/gov/GovUiKit";
import { useGovAuth } from "../../context/GovAuthContext";
import { getRoleDashboardPath, govApi, type GovAuditEvent } from "../../services/govApi";
import { formatDateTime, truncateHash } from "../../utils/format";

export const GovAuditLogsPage: React.FC = () => {
  const { user } = useGovAuth();
  const [events, setEvents] = useState<GovAuditEvent[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [search, setSearch] = useState("");
  const [outcome, setOutcome] = useState("");

  const load = useCallback(async () => {
    setError(null);
    setLoading(true);
    try {
      const res = await govApi.listAudit();
      setEvents(res.events);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load audit logs.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  const filtered = useMemo(() => {
    const q = search.trim().toLowerCase();
    return events.filter((ev) => {
      if (outcome && ev.outcome !== outcome) return false;
      if (q) {
        const hay = `${ev.event_id} ${ev.actor_username} ${ev.actor_role} ${ev.action} ${ev.target_id || ""} ${ev.jurisdiction_scope || ""}`.toLowerCase();
        if (!hay.includes(q)) return false;
      }
      return true;
    });
  }, [events, search, outcome]);

  if (!user) return null;

  return (
    <div className="space-y-6">
      <GovPageHeader
        breadcrumbs={[
          { label: "Dashboard", to: getRoleDashboardPath(user.role) },
          { label: "Audit Logs" },
        ]}
        title="Government Audit Trail"
        badge={`${filtered.length} event${filtered.length === 1 ? "" : "s"}`}
        subtitle="Hash-linked, tamper-evident log of authentication, officer identity creation, access denials, and property approval actions."
      />

      {error && <ErrorAlert message={error} onRetry={load} />}

      <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm flex flex-wrap gap-3">
        <div className="relative flex-1 min-w-[220px]">
          <Search className="h-4 w-4 text-slate-400 absolute left-3 top-2.5" />
          <input
            className="form-input pl-9 py-2 text-xs"
            placeholder="Search actor, action, target ID, jurisdiction..."
            value={search}
            onChange={(e) => setSearch(e.target.value)}
          />
        </div>
        <select
          className="form-input py-2 text-xs w-40"
          value={outcome}
          onChange={(e) => setOutcome(e.target.value)}
        >
          <option value="">All Outcomes</option>
          <option value="SUCCESS">SUCCESS</option>
          <option value="DENIED">DENIED</option>
          <option value="FAILED">FAILED</option>
        </select>
      </div>

      <div className="rounded-xl border border-slate-200 bg-white shadow-sm overflow-hidden">
        {loading ? (
          <GovTableSkeleton rows={8} />
        ) : filtered.length === 0 ? (
          <div className="p-6">
            <GovEmptyState
              title="No audit events match"
              description="Try clearing your search or outcome filter."
            />
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-xs text-left">
              <thead className="bg-slate-50 text-slate-500 uppercase tracking-wider border-b border-slate-200">
                <tr>
                  <th className="px-4 py-3">Timestamp</th>
                  <th className="px-4 py-3">Actor / Role</th>
                  <th className="px-4 py-3">Action</th>
                  <th className="px-4 py-3">Target</th>
                  <th className="px-4 py-3">Outcome</th>
                  <th className="px-4 py-3">Event Hash</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {filtered.map((ev) => (
                  <tr key={ev.id} className="hover:bg-slate-50">
                    <td className="px-4 py-3 text-slate-500 whitespace-nowrap">
                      {formatDateTime(ev.created_at)}
                    </td>
                    <td className="px-4 py-3">
                      <p className="font-mono font-semibold text-slate-900">{ev.actor_username}</p>
                      <p className="text-[10px] text-slate-500">{ev.actor_role}</p>
                    </td>
                    <td className="px-4 py-3 font-mono font-semibold text-slate-900">
                      <span className="inline-flex items-center gap-1.5">
                        <History className="h-3.5 w-3.5 text-blue-600 shrink-0" />
                        {ev.action}
                      </span>
                    </td>
                    <td className="px-4 py-3 font-mono text-slate-600">
                      {ev.target_id || "—"}
                    </td>
                    <td className="px-4 py-3">
                      <span
                        className={`inline-block rounded-full px-2 py-0.5 text-[10px] font-bold ${
                          ev.outcome === "SUCCESS"
                            ? "bg-emerald-50 text-emerald-700"
                            : "bg-red-50 text-red-700"
                        }`}
                      >
                        {ev.outcome}
                      </span>
                    </td>
                    <td className="px-4 py-3 font-mono text-[11px] text-slate-500 whitespace-nowrap">
                      {truncateHash(ev.current_event_hash, 8, 6)}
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
