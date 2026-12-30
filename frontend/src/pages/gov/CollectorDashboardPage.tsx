import React, { useCallback, useEffect, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import {
  AlertTriangle,
  CheckCircle2,
  ClipboardCheck,
  Clock,
  Download,
  FileText,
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
import { GovStatusBadge } from "../../components/GovPropertyComponents";
import {
  GovDashboardSkeleton,
  GovKpiCard,
  GovPageHeader,
} from "../../components/gov/GovUiKit";
import { useGovAuth } from "../../context/GovAuthContext";
import { govApi, type GovDashboardData, type GovProperty } from "../../services/govApi";
import { formatDateTime } from "../../utils/format";

const PIE_COLORS = ["#1d4ed8", "#059669", "#d97706", "#dc2626", "#4f46e5", "#64748b"];

export const CollectorDashboardPage: React.FC = () => {
  const { user } = useGovAuth();
  const navigate = useNavigate();
  const [dashboard, setDashboard] = useState<GovDashboardData | null>(null);
  const [alerts, setAlerts] = useState<GovProperty[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadData = useCallback(async () => {
    setError(null);
    try {
      const [dash, dups] = await Promise.all([
        govApi.getDashboard(),
        govApi.listProperties({ duplicates_only: true }),
      ]);
      setDashboard(dash);
      setAlerts(dups.properties);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load District Collector dashboard.");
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
        breadcrumbs={[{ label: "Portal", to: "/gov/collector" }, { label: "District Dashboard" }]}
        title={`${user.district || jur?.district || "District"} Governance Overview`}
        badge="District Collector"
        subtitle="Monitor mandal-wise registrations, resolve suspicious/duplicate alerts, approve verified land titles into the ML-DSA-65 registry, and download district reports."
        actions={
          <>
            <Link to="/gov/verification" className="btn-secondary text-xs px-3.5 py-2">
              <ClipboardCheck className="h-4 w-4 text-blue-700" />
              Review Approvals ({dashboard?.summary.pending_district ?? 0})
            </Link>
            <a href={govApi.getExportReportUrl()} className="btn-primary text-xs px-4 py-2">
              <Download className="h-4 w-4" />
              Download District CSV
            </a>
          </>
        }
      />

      {error && <ErrorAlert message={error} onRetry={loadData} />}

      {dashboard && (
        <>
          <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-5 gap-4">
            <GovKpiCard
              label="District Registrations"
              value={dashboard.summary.total_properties}
              hint={`${user.district || jur?.district} scope`}
              accent="navy"
              icon={<FileText className="h-5 w-5" />}
              onClick={() => navigate("/gov/registry")}
            />
            <GovKpiCard
              label="Pending Approvals"
              value={dashboard.summary.pending_district}
              hint="MRO-verified queue"
              accent="blue"
              icon={<Clock className="h-5 w-5" />}
              onClick={() => navigate("/gov/verification")}
            />
            <GovKpiCard
              label="Approved Titles"
              value={dashboard.summary.approved}
              hint="ML-DSA-65 eligible"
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
              label="Suspicious Alerts"
              value={dashboard.summary.duplicate_suspects}
              hint="Duplicate survey flags"
              accent="amber"
              icon={<AlertTriangle className="h-5 w-5" />}
              onClick={() => navigate("/gov/registry?duplicates=true")}
            />
          </div>

          {/* Analytics Charts Row */}
          <div className="grid grid-cols-1 lg:grid-cols-3 gap-5">
            <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
              <h2 className="text-sm font-bold text-slate-900 mb-3">Mandal-Wise Registrations</h2>
              <div className="h-56">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={dashboard.mandal_breakdown}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                    <XAxis dataKey="mandal" tick={{ fontSize: 11 }} />
                    <YAxis allowDecimals={false} tick={{ fontSize: 11 }} />
                    <Tooltip />
                    <Bar dataKey="count" fill="#0b1f44" radius={[6, 6, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </div>

            <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
              <h2 className="text-sm font-bold text-slate-900 mb-3">Verification Progress</h2>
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

            <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
              <h2 className="text-sm font-bold text-slate-900 mb-3">Registration Trend</h2>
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
                      stroke="#1d4ed8"
                      strokeWidth={2.5}
                      dot={{ r: 3.5 }}
                    />
                  </LineChart>
                </ResponsiveContainer>
              </div>
            </div>
          </div>

          {/* Alerts + Recent Officer Activity */}
          <div className="grid grid-cols-1 xl:grid-cols-2 gap-5">
            <div className="rounded-xl border border-amber-200 bg-white shadow-sm overflow-hidden">
              <div className="px-5 py-4 bg-amber-50/70 border-b border-amber-200 flex items-center justify-between gap-2">
                <h2 className="text-sm font-bold text-amber-950 flex items-center gap-2">
                  <AlertTriangle className="h-4 w-4 text-amber-600" />
                  Suspicious / Duplicate Registration Alerts ({alerts.length})
                </h2>
                <Link
                  to="/gov/registry?duplicates=true"
                  className="text-xs font-semibold text-amber-800 hover:underline"
                >
                  Inspect all
                </Link>
              </div>
              <div className="divide-y divide-slate-100">
                {alerts.length === 0 ? (
                  <p className="p-5 text-xs text-slate-500">No duplicate suspects in your district.</p>
                ) : (
                  alerts.map((a) => (
                    <div
                      key={a.id}
                      className="px-5 py-3.5 flex flex-wrap items-center justify-between gap-3 text-xs"
                    >
                      <div className="min-w-0">
                        <div className="flex flex-wrap items-center gap-2">
                          <span className="font-mono font-bold text-red-700">{a.application_id}</span>
                          <GovStatusBadge status={a.workflow_status} duplicate />
                        </div>
                        <p className="text-slate-600 mt-1">
                          Survey <span className="font-mono">{a.survey_number}</span> ({a.village}) —
                          matches{" "}
                          <span className="font-mono font-semibold">
                            {a.duplicate_of_application_id}
                          </span>
                        </p>
                      </div>
                      <Link
                        to={`/gov/properties/${a.id}`}
                        className="btn-secondary text-[11px] px-3 py-1.5"
                      >
                        Review
                      </Link>
                    </div>
                  ))
                )}
              </div>
            </div>

            <div className="rounded-xl border border-slate-200 bg-white shadow-sm overflow-hidden">
              <div className="px-5 py-4 border-b border-slate-200 flex items-center justify-between">
                <h2 className="text-sm font-bold text-slate-900">Recent Officer Activities</h2>
                <Link to="/gov/audit" className="text-xs font-semibold text-blue-700 hover:underline">
                  Full audit log →
                </Link>
              </div>
              <div className="divide-y divide-slate-100 text-xs">
                {dashboard.recent_activities.slice(0, 6).map((ev) => (
                  <div
                    key={ev.id}
                    className="px-5 py-3 flex flex-wrap items-center justify-between gap-2"
                  >
                    <div className="min-w-0">
                      <span className="font-mono font-semibold text-slate-900">{ev.action}</span>
                      <span className="text-slate-500">
                        {" "}
                        • {ev.actor_username} ({ev.actor_role})
                      </span>
                    </div>
                    <span className="text-[11px] text-slate-400">
                      {formatDateTime(ev.created_at)}
                    </span>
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
