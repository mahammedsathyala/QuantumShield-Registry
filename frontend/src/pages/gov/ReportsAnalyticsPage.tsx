import React, { useCallback, useEffect, useState } from "react";
import {
  AlertTriangle,
  BarChart3,
  CheckCircle2,
  Clock,
  Download,
  FileText,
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
import { getRoleDashboardPath, govApi, type GovDashboardData } from "../../services/govApi";

const COLORS = ["#0b1f44", "#1d4ed8", "#059669", "#d97706", "#dc2626", "#64748b"];

export const ReportsAnalyticsPage: React.FC = () => {
  const { user } = useGovAuth();
  const [data, setData] = useState<GovDashboardData | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    setError(null);
    try {
      const res = await govApi.getDashboard();
      setData(res);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load analytics.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  if (!user) return null;
  if (loading && !data) return <GovDashboardSkeleton />;

  const canExport =
    user.permissions.includes("reports.district") || user.permissions.includes("reports.state");

  const approvalRate =
    data && data.summary.total_properties > 0
      ? Math.round((data.summary.approved / data.summary.total_properties) * 100)
      : 0;

  return (
    <div className="space-y-6">
      <GovPageHeader
        breadcrumbs={[
          { label: "Dashboard", to: getRoleDashboardPath(user.role) },
          { label: "Reports & Analytics" },
        ]}
        title="Reports & Analytics"
        badge={data?.jurisdiction_label}
        subtitle="Live statistics computed strictly from database records within your authorized jurisdiction."
        actions={
          canExport ? (
            <a href={govApi.getExportReportUrl()} className="btn-primary text-xs px-4 py-2">
              <Download className="h-4 w-4" />
              Export CSV Report
            </a>
          ) : undefined
        }
      />

      {error && <ErrorAlert message={error} onRetry={load} />}

      {data && (
        <>
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
            <GovKpiCard
              label="Total Applications"
              value={data.summary.total_properties}
              hint="Scoped live database count"
              accent="navy"
              icon={<FileText className="h-5 w-5" />}
            />
            <GovKpiCard
              label="Approval Rate"
              value={`${approvalRate}%`}
              hint={`${data.summary.approved} approved total`}
              accent="emerald"
              icon={<CheckCircle2 className="h-5 w-5" />}
            />
            <GovKpiCard
              label="Pending Queue"
              value={data.summary.pending_verification}
              hint="Across active workflow stages"
              accent="amber"
              icon={<Clock className="h-5 w-5" />}
            />
            <GovKpiCard
              label="Duplicate Suspects"
              value={data.summary.duplicate_suspects}
              hint="Flagged for manual review"
              accent="red"
              icon={<AlertTriangle className="h-5 w-5" />}
            />
          </div>

          <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
            <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
              <h2 className="text-sm font-bold text-slate-900 mb-3 flex items-center gap-2">
                <BarChart3 className="h-4 w-4 text-blue-700" />
                {data.district_breakdown.length > 1
                  ? "District-Wise Comparison"
                  : data.mandal_breakdown.length > 1
                  ? "Mandal-Wise Comparison"
                  : "Village-Wise Comparison"}
              </h2>
              <div className="h-64">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart
                    data={
                      data.district_breakdown.length > 1
                        ? data.district_breakdown.map((d) => ({ name: d.district, count: d.count }))
                        : data.mandal_breakdown.length > 1
                        ? data.mandal_breakdown.map((m) => ({ name: m.mandal, count: m.count }))
                        : (data.village_breakdown || []).map((v) => ({ name: v.village, count: v.count }))
                    }
                  >
                    <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                    <XAxis dataKey="name" tick={{ fontSize: 11 }} />
                    <YAxis allowDecimals={false} tick={{ fontSize: 11 }} />
                    <Tooltip />
                    <Bar dataKey="count" fill="#1d4ed8" radius={[6, 6, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </div>

            <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
              <h2 className="text-sm font-bold text-slate-900 mb-3">
                Status Distribution (Donut)
              </h2>
              <div className="h-64 flex items-center">
                <ResponsiveContainer width="100%" height="100%">
                  <PieChart>
                    <Pie
                      data={data.status_breakdown}
                      dataKey="count"
                      nameKey="status"
                      innerRadius={56}
                      outerRadius={88}
                      paddingAngle={3}
                    >
                      {data.status_breakdown.map((s, i) => (
                        <Cell key={s.status} fill={COLORS[i % COLORS.length]} />
                      ))}
                    </Pie>
                    <Tooltip />
                  </PieChart>
                </ResponsiveContainer>
              </div>
            </div>
          </div>

          <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
            <h2 className="text-sm font-bold text-slate-900 mb-3">
              Registration Trend (by Record Date)
            </h2>
            <div className="h-64">
              <ResponsiveContainer width="100%" height="100%">
                <LineChart data={data.trend_breakdown || []}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                  <XAxis dataKey="date" tick={{ fontSize: 11 }} />
                  <YAxis allowDecimals={false} tick={{ fontSize: 11 }} />
                  <Tooltip />
                  <Line
                    type="monotone"
                    dataKey="count"
                    stroke="#0b1f44"
                    strokeWidth={2.5}
                    dot={{ r: 4 }}
                  />
                </LineChart>
              </ResponsiveContainer>
            </div>
          </div>

          <p className="text-[11px] text-amber-800 bg-amber-50 border border-amber-200 rounded-lg px-4 py-2.5">
            {data.demo_notice}
          </p>
        </>
      )}
    </div>
  );
};
