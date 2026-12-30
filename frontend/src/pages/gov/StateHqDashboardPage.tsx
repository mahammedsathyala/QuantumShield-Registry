import React, { useCallback, useEffect, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import {
  Activity,
  AlertTriangle,
  CheckCircle2,
  Download,
  FileText,
  ShieldCheck,
  Users,
  XCircle,
} from "lucide-react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Line,
  LineChart,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { ErrorAlert } from "../../components/FeedbackStates";
import {
  GovDashboardSkeleton,
  GovKpiCard,
  GovPageHeader,
} from "../../components/gov/GovUiKit";
import { useGovAuth } from "../../context/GovAuthContext";
import { govApi, type GovDashboardData } from "../../services/govApi";
import { formatDateTime } from "../../utils/format";

const PIE_COLORS = ["#1d4ed8", "#059669", "#d97706", "#dc2626", "#4f46e5", "#64748b"];

export const StateHqDashboardPage: React.FC = () => {
  const { user } = useGovAuth();
  const navigate = useNavigate();
  const [dashboard, setDashboard] = useState<GovDashboardData | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadData = useCallback(async () => {
    setError(null);
    try {
      const dash = await govApi.getDashboard();
      setDashboard(dash);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load State HQ dashboard.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadData();
  }, [loadData]);

  if (!user) return null;
  if (loading && !dashboard) return <GovDashboardSkeleton />;

  return (
    <div className="space-y-6">
      <GovPageHeader
        breadcrumbs={[{ label: "Portal", to: "/gov/state-hq" }, { label: "State HQ Dashboard" }]}
        title="Statewide Governance & Monitoring"
        badge="State Headquarters"
        subtitle="Consolidated oversight across authorized districts. State monitoring is independent of mandatory district approval authority; every administrative action is audit-logged."
        actions={
          <>
            <Link to="/gov/admin/users" className="btn-secondary text-xs px-3.5 py-2">
              <Users className="h-4 w-4 text-blue-700" />
              User Management
            </Link>
            <a href={govApi.getExportReportUrl()} className="btn-primary text-xs px-4 py-2">
              <Download className="h-4 w-4" />
              Statewide CSV Report
            </a>
          </>
        }
      />

      {error && <ErrorAlert message={error} onRetry={loadData} />}

      {dashboard && (
        <>
          <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-5 gap-4">
            <GovKpiCard
              label="Statewide Records"
              value={dashboard.summary.total_properties}
              hint={`${dashboard.district_breakdown.length} active district(s)`}
              accent="navy"
              icon={<FileText className="h-5 w-5" />}
              onClick={() => navigate("/gov/registry")}
            />
            <GovKpiCard
              label="Pending Verifications"
              value={dashboard.summary.pending_verification}
              hint={`${dashboard.summary.pending_district} awaiting collector`}
              accent="blue"
              icon={<Activity className="h-5 w-5" />}
              onClick={() => navigate("/gov/verification")}
            />
            <GovKpiCard
              label="Approved Registrations"
              value={dashboard.summary.approved}
              hint="Signed title eligible"
              accent="emerald"
              icon={<CheckCircle2 className="h-5 w-5" />}
              onClick={() => navigate("/gov/registry?status=APPROVED_DISTRICT")}
            />
            <GovKpiCard
              label="Rejected"
              value={dashboard.summary.rejected}
              hint="With documented reason"
              accent="red"
              icon={<XCircle className="h-5 w-5" />}
              onClick={() => navigate("/gov/registry?status=REJECTED_DISTRICT")}
            />
            <GovKpiCard
              label="Duplicate Suspects"
              value={dashboard.summary.duplicate_suspects}
              hint="Statewide risk tracker"
              accent="amber"
              icon={<AlertTriangle className="h-5 w-5" />}
              onClick={() => navigate("/gov/registry?duplicates=true")}
            />
          </div>

          {/* Analytics Charts Row */}
          <div className="grid grid-cols-1 lg:grid-cols-3 gap-5">
            <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
              <h2 className="text-sm font-bold text-slate-900 mb-3">District Comparison</h2>
              <div className="h-56">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={dashboard.district_breakdown}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                    <XAxis dataKey="district" tick={{ fontSize: 12 }} />
                    <YAxis allowDecimals={false} tick={{ fontSize: 11 }} />
                    <Tooltip />
                    <Bar dataKey="count" fill="#1d4ed8" radius={[6, 6, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </div>

            <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
              <h2 className="text-sm font-bold text-slate-900 mb-3">Statewide Registration Trend</h2>
              <div className="h-56">
                <ResponsiveContainer width="100%" height="100%">
                  <LineChart data={dashboard.trend_breakdown || []}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                    <XAxis dataKey="date" tick={{ fontSize: 10 }} />
                    <YAxis allowDecimals={false} tick={{ fontSize: 11 }} />
                    <Tooltip />
                    <Line
                      type="monotone"
                      dataKey="count"
                      stroke="#0b1f44"
                      strokeWidth={2.5}
                      dot={{ r: 3.5 }}
                    />
                  </LineChart>
                </ResponsiveContainer>
              </div>
            </div>

            <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
              <h2 className="text-sm font-bold text-slate-900 mb-3">Statewide Status Mix</h2>
              <div className="h-56">
                <ResponsiveContainer width="100%" height="100%">
                  <PieChart>
                    <Pie
                      data={dashboard.status_breakdown}
                      dataKey="count"
                      nameKey="status"
                      innerRadius={48}
                      outerRadius={78}
                      paddingAngle={3}
                    >
                      {dashboard.status_breakdown.map((entry, idx) => (
                        <Cell key={entry.status} fill={PIE_COLORS[idx % PIE_COLORS.length]} />
                      ))}
                    </Pie>
                    <Tooltip />
                  </PieChart>
                </ResponsiveContainer>
              </div>
            </div>
          </div>

          {/* System Monitoring + Administrative Activity */}
          <div className="grid grid-cols-1 xl:grid-cols-3 gap-5">
            {dashboard.system_monitoring && (
              <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm space-y-4">
                <h2 className="text-sm font-bold text-slate-900 flex items-center gap-2">
                  <ShieldCheck className="h-4 w-4 text-blue-700" />
                  Officer Accounts &amp; Sessions
                </h2>
                <div className="grid grid-cols-3 gap-2.5 text-center text-xs">
                  <div className="rounded-lg bg-slate-50 border border-slate-200 p-3">
                    <p className="text-[10px] text-slate-500 uppercase font-semibold">Total</p>
                    <p className="text-lg font-bold text-slate-900 mt-0.5">
                      {dashboard.system_monitoring.total_users}
                    </p>
                  </div>
                  <div className="rounded-lg bg-emerald-50 border border-emerald-200 p-3">
                    <p className="text-[10px] text-emerald-700 uppercase font-semibold">Active</p>
                    <p className="text-lg font-bold text-emerald-800 mt-0.5">
                      {dashboard.system_monitoring.active_users}
                    </p>
                  </div>
                  <div className="rounded-lg bg-blue-50 border border-blue-200 p-3">
                    <p className="text-[10px] text-blue-700 uppercase font-semibold">Sessions</p>
                    <p className="text-lg font-bold text-blue-800 mt-0.5">
                      {dashboard.system_monitoring.active_sessions}
                    </p>
                  </div>
                </div>
                <div className="space-y-1.5 text-xs">
                  {Object.entries(dashboard.system_monitoring.role_counts).map(([role, count]) => (
                    <div
                      key={role}
                      className="flex items-center justify-between py-1.5 border-b border-slate-100 last:border-0"
                    >
                      <span className="font-mono text-slate-700">{role}</span>
                      <span className="font-bold text-slate-900 tabular-nums">{count}</span>
                    </div>
                  ))}
                </div>
                <Link
                  to="/gov/admin/users"
                  className="block text-center rounded-lg border border-blue-200 bg-blue-50 py-2 text-xs font-semibold text-blue-800 hover:bg-blue-100 transition-colors"
                >
                  Open Officer Identity Management
                </Link>
              </div>
            )}

            <div className="xl:col-span-2 rounded-xl border border-slate-200 bg-white shadow-sm overflow-hidden">
              <div className="px-5 py-4 border-b border-slate-200 flex items-center justify-between">
                <h2 className="text-sm font-bold text-slate-900">
                  Administrative &amp; Audit Activity
                </h2>
                <Link to="/gov/audit" className="text-xs font-semibold text-blue-700 hover:underline">
                  View all audit logs →
                </Link>
              </div>
              <div className="overflow-x-auto">
                <table className="w-full text-xs text-left">
                  <thead className="bg-slate-50 text-slate-500 uppercase tracking-wider border-b border-slate-200">
                    <tr>
                      <th className="px-4 py-2.5">Actor</th>
                      <th className="px-4 py-2.5">Action</th>
                      <th className="px-4 py-2.5">Target</th>
                      <th className="px-4 py-2.5">Outcome</th>
                      <th className="px-4 py-2.5 text-right">Time</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {dashboard.recent_activities.slice(0, 8).map((ev) => (
                      <tr key={ev.id}>
                        <td className="px-4 py-2.5 font-mono text-slate-800 whitespace-nowrap">
                          {ev.actor_username}
                        </td>
                        <td className="px-4 py-2.5 font-mono font-semibold text-slate-900">
                          {ev.action}
                        </td>
                        <td className="px-4 py-2.5 font-mono text-slate-500">
                          {ev.target_id || "—"}
                        </td>
                        <td className="px-4 py-2.5">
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
                        <td className="px-4 py-2.5 text-right text-slate-400 whitespace-nowrap">
                          {formatDateTime(ev.created_at)}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          </div>
        </>
      )}
    </div>
  );
};
