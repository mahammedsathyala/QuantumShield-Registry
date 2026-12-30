import React, { useCallback, useEffect, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import {
  CheckCircle2,
  ClipboardCheck,
  Clock,
  FilePlus2,
  FileText,
  XCircle,
} from "lucide-react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { ErrorAlert } from "../../components/FeedbackStates";
import { GovStatusBadge } from "../../components/GovPropertyComponents";
import {
  GovDashboardSkeleton,
  GovKpiCard,
  GovPageHeader,
} from "../../components/gov/GovUiKit";
import { useGovAuth } from "../../context/GovAuthContext";
import { govApi, type GovDashboardData, type GovProperty } from "../../services/govApi";
import { formatDateTime } from "../../utils/format";

export const MroDashboardPage: React.FC = () => {
  const { user } = useGovAuth();
  const navigate = useNavigate();
  const [dashboard, setDashboard] = useState<GovDashboardData | null>(null);
  const [pendingQueue, setPendingQueue] = useState<GovProperty[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadData = useCallback(async () => {
    setError(null);
    try {
      const [dash, list] = await Promise.all([
        govApi.getDashboard(),
        govApi.listProperties({ status: "SUBMITTED_TO_MRO" }),
      ]);
      setDashboard(dash);
      setPendingQueue(list.properties);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load MRO dashboard.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadData();
  }, [loadData]);

  if (!user) return null;
  if (loading && !dashboard) return <GovDashboardSkeleton />;

  const jur = user.jurisdictions[0];

  return (
    <div className="space-y-6">
      <GovPageHeader
        breadcrumbs={[{ label: "Portal", to: "/gov/mro" }, { label: "MRO Dashboard" }]}
        title={`${user.mandal || jur?.mandal || "Mandal"} Supervision Center`}
        badge="Mandal Revenue Officer"
        subtitle={`${user.district || jur?.district || ""} District — Review village submissions, supervise mandal records, and forward verified files to the District Collector.`}
        actions={
          <>
            <Link to="/gov/verification" className="btn-secondary text-xs px-3.5 py-2">
              <ClipboardCheck className="h-4 w-4 text-blue-700" />
              Verification Queue ({pendingQueue.length})
            </Link>
            <Link to="/gov/register" className="btn-primary text-xs px-4 py-2">
              <FilePlus2 className="h-4 w-4" />
              Register Mandal Record
            </Link>
          </>
        }
      />

      {error && <ErrorAlert message={error} onRetry={loadData} />}

      {dashboard && (
        <>
          <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-4">
            <GovKpiCard
              label="Total Mandal Records"
              value={dashboard.summary.total_properties}
              hint="Authorized mandal scope"
              accent="navy"
              icon={<FileText className="h-5 w-5" />}
              onClick={() => navigate("/gov/registry")}
            />
            <GovKpiCard
              label="Pending VRO Submissions"
              value={dashboard.summary.pending_mro}
              hint={`${dashboard.summary.info_requested} awaiting correction`}
              accent="amber"
              icon={<Clock className="h-5 w-5" />}
              onClick={() => navigate("/gov/verification")}
            />
            <GovKpiCard
              label="Approved Records"
              value={dashboard.summary.approved}
              hint={`${dashboard.summary.pending_district} in district review`}
              accent="emerald"
              icon={<CheckCircle2 className="h-5 w-5" />}
              onClick={() => navigate("/gov/registry?status=APPROVED_DISTRICT")}
            />
            <GovKpiCard
              label="Rejected Records"
              value={dashboard.summary.rejected}
              hint={`${dashboard.summary.duplicate_suspects} duplicate suspect(s)`}
              accent="red"
              icon={<XCircle className="h-5 w-5" />}
              onClick={() => navigate("/gov/registry?status=REJECTED_DISTRICT")}
            />
          </div>

          <div className="grid grid-cols-1 xl:grid-cols-2 gap-5">
            {/* Village-wise Chart */}
            <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
              <h2 className="text-sm font-bold text-slate-900 mb-3">
                Village-Wise Property Statistics
              </h2>
              <div className="h-60">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={dashboard.village_breakdown || []}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                    <XAxis dataKey="village" tick={{ fontSize: 11 }} />
                    <YAxis allowDecimals={false} tick={{ fontSize: 11 }} />
                    <Tooltip />
                    <Bar dataKey="count" fill="#1d4ed8" radius={[6, 6, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </div>

            {/* Priority Verification Queue */}
            <div className="rounded-xl border border-slate-200 bg-white shadow-sm overflow-hidden flex flex-col">
              <div className="px-5 py-4 border-b border-slate-200 flex items-center justify-between gap-2">
                <div>
                  <h2 className="text-sm font-bold text-slate-900">Pending Verification Queue</h2>
                  <p className="text-xs text-slate-500">VRO submissions awaiting MRO review.</p>
                </div>
                <Link
                  to="/gov/verification"
                  className="text-xs font-semibold text-blue-700 hover:underline"
                >
                  Open workspace →
                </Link>
              </div>
              <div className="divide-y divide-slate-100 flex-1">
                {pendingQueue.length === 0 ? (
                  <p className="p-6 text-xs text-slate-500 text-center">
                    All VRO submissions have been reviewed.
                  </p>
                ) : (
                  pendingQueue.slice(0, 5).map((p) => (
                    <div
                      key={p.id}
                      className="px-5 py-3.5 flex flex-wrap items-center justify-between gap-3 hover:bg-slate-50"
                    >
                      <div className="min-w-0 text-xs">
                        <p className="font-mono font-bold text-blue-700">{p.application_id}</p>
                        <p className="text-slate-700 truncate">
                          {p.owner_full_name} • {p.village} (Survey {p.survey_number})
                        </p>
                      </div>
                      <Link
                        to={`/gov/properties/${p.id}`}
                        className="btn-primary text-[11px] px-3 py-1.5"
                      >
                        Verify Now
                      </Link>
                    </div>
                  ))
                )}
              </div>
            </div>
          </div>

          {/* Recent Submissions Table + Officer Activity */}
          <div className="grid grid-cols-1 xl:grid-cols-3 gap-5">
            <div className="xl:col-span-2 rounded-xl border border-slate-200 bg-white shadow-sm overflow-hidden">
              <div className="px-5 py-4 border-b border-slate-200 flex items-center justify-between">
                <h2 className="text-sm font-bold text-slate-900">Recent Mandal Submissions</h2>
                <Link to="/gov/registry" className="text-xs font-semibold text-blue-700 hover:underline">
                  View all →
                </Link>
              </div>
              <div className="overflow-x-auto">
                <table className="w-full text-xs text-left">
                  <thead className="bg-slate-50 text-slate-500 uppercase tracking-wider border-b border-slate-200">
                    <tr>
                      <th className="px-4 py-3">ID</th>
                      <th className="px-4 py-3">Village</th>
                      <th className="px-4 py-3">Owner</th>
                      <th className="px-4 py-3">Status</th>
                      <th className="px-4 py-3 text-right">Details</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {dashboard.recent_properties.slice(0, 6).map((p) => (
                      <tr key={p.id} className="hover:bg-slate-50">
                        <td className="px-4 py-3 font-mono font-semibold text-blue-700 whitespace-nowrap">
                          {p.application_id}
                        </td>
                        <td className="px-4 py-3 text-slate-700">{p.village}</td>
                        <td className="px-4 py-3 font-medium text-slate-900">{p.owner_full_name}</td>
                        <td className="px-4 py-3">
                          <GovStatusBadge
                            status={p.workflow_status}
                            duplicate={p.is_duplicate_suspect}
                          />
                        </td>
                        <td className="px-4 py-3 text-right">
                          <Link
                            to={`/gov/properties/${p.id}`}
                            className="inline-flex rounded-md border border-slate-200 px-2.5 py-1 text-[11px] font-semibold text-slate-700 hover:bg-slate-50"
                          >
                            Open
                          </Link>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>

            <div className="rounded-xl border border-slate-200 bg-white shadow-sm overflow-hidden">
              <div className="px-5 py-4 border-b border-slate-200">
                <h2 className="text-sm font-bold text-slate-900">Officer Activity</h2>
              </div>
              <div className="divide-y divide-slate-100 text-xs">
                {dashboard.recent_activities.slice(0, 6).map((ev) => (
                  <div key={ev.id} className="px-5 py-3 space-y-0.5">
                    <p className="font-mono font-semibold text-slate-800">{ev.action}</p>
                    <p className="text-[11px] text-slate-500">
                      {ev.target_id || "—"} • {formatDateTime(ev.created_at)}
                    </p>
                  </div>
                ))}
              </div>
            </div>
          </div>
        </>
      )}
    </div>
  );
};
