import React, { useCallback, useEffect, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import {
  ArrowRight,
  CheckCircle2,
  Clock,
  FilePlus2,
  FileText,
  FolderOpen,
  XCircle,
} from "lucide-react";
import { Cell, Pie, PieChart, ResponsiveContainer, Tooltip } from "recharts";
import { ErrorAlert } from "../../components/FeedbackStates";
import { GovStatusBadge } from "../../components/GovPropertyComponents";
import {
  GovDashboardSkeleton,
  GovEmptyState,
  GovKpiCard,
  GovPageHeader,
} from "../../components/gov/GovUiKit";
import { useGovAuth } from "../../context/GovAuthContext";
import { govApi, type GovDashboardData } from "../../services/govApi";
import { formatDateTime } from "../../utils/format";

const PIE_COLORS = ["#1d4ed8", "#059669", "#d97706", "#dc2626", "#4f46e5", "#64748b"];

export const VroDashboardPage: React.FC = () => {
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
      setError(err instanceof Error ? err.message : "Failed to load VRO dashboard.");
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
        breadcrumbs={[{ label: "Portal", to: "/gov/vro" }, { label: "VRO Dashboard" }]}
        title={`${user.village || jur?.village || "Village"} Land Desk`}
        badge="Village Revenue Officer"
        subtitle={`${user.mandal || jur?.mandal || ""} Mandal, ${user.district || jur?.district || ""} District — Manage village property entries, upload supporting documents, and submit applications to MRO.`}
        actions={
          <Link to="/gov/register" className="btn-primary text-xs px-4 py-2.5">
            <FilePlus2 className="h-4 w-4" />
            Register New Property
          </Link>
        }
      />

      {error && <ErrorAlert message={error} onRetry={loadData} />}

      {dashboard && (
        <>
          {/* KPI Row */}
          <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-5 gap-4">
            <GovKpiCard
              label="Total Registrations"
              value={dashboard.summary.total_properties}
              hint="Assigned village scope"
              accent="navy"
              icon={<FileText className="h-5 w-5" />}
              onClick={() => navigate("/gov/registry")}
            />
            <GovKpiCard
              label="New Drafts"
              value={dashboard.summary.draft_vro}
              hint="Ready for field check"
              accent="blue"
              icon={<FilePlus2 className="h-5 w-5" />}
              onClick={() => navigate("/gov/registry?status=DRAFT_VRO")}
            />
            <GovKpiCard
              label="Pending Submissions"
              value={dashboard.summary.pending_mro + dashboard.summary.info_requested}
              hint={`${dashboard.summary.info_requested} info requested`}
              accent="amber"
              icon={<Clock className="h-5 w-5" />}
              onClick={() => navigate("/gov/verification")}
            />
            <GovKpiCard
              label="Verified / Approved"
              value={dashboard.summary.approved}
              hint="District approved titles"
              accent="emerald"
              icon={<CheckCircle2 className="h-5 w-5" />}
              onClick={() => navigate("/gov/registry?status=APPROVED_DISTRICT")}
            />
            <GovKpiCard
              label="Rejected Records"
              value={dashboard.summary.rejected}
              hint="Review remarks"
              accent="red"
              icon={<XCircle className="h-5 w-5" />}
              onClick={() => navigate("/gov/registry?status=REJECTED_DISTRICT")}
            />
          </div>

          <div className="grid grid-cols-1 xl:grid-cols-3 gap-5">
            {/* Quick Workflow Panel + Document Status */}
            <div className="space-y-5">
              <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm space-y-3">
                <h2 className="text-sm font-bold text-slate-900">Quick Actions</h2>
                <div className="space-y-2">
                  <Link
                    to="/gov/register"
                    className="flex items-center justify-between rounded-lg border border-blue-200 bg-blue-50/70 px-4 py-3 text-xs font-semibold text-blue-900 hover:bg-blue-100/70 transition-colors"
                  >
                    <span className="flex items-center gap-2.5">
                      <FilePlus2 className="h-4 w-4 text-blue-700" />
                      Register New Property
                    </span>
                    <ArrowRight className="h-4 w-4 text-blue-700" />
                  </Link>
                  <Link
                    to="/gov/verification"
                    className="flex items-center justify-between rounded-lg border border-slate-200 bg-slate-50 px-4 py-3 text-xs font-semibold text-slate-800 hover:bg-slate-100 transition-colors"
                  >
                    <span className="flex items-center gap-2.5">
                      <Clock className="h-4 w-4 text-amber-600" />
                      Submit Pending Drafts to MRO
                    </span>
                    <ArrowRight className="h-4 w-4 text-slate-400" />
                  </Link>
                  <Link
                    to="/gov/documents"
                    className="flex items-center justify-between rounded-lg border border-slate-200 bg-slate-50 px-4 py-3 text-xs font-semibold text-slate-800 hover:bg-slate-100 transition-colors"
                  >
                    <span className="flex items-center gap-2.5">
                      <FolderOpen className="h-4 w-4 text-slate-600" />
                      Uploaded Supporting Docs ({dashboard.summary.total_documents ?? 0})
                    </span>
                    <ArrowRight className="h-4 w-4 text-slate-400" />
                  </Link>
                </div>
              </div>

              {/* Status Donut Chart */}
              <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
                <h2 className="text-sm font-bold text-slate-900 mb-2">Application Status Mix</h2>
                {dashboard.status_breakdown.length === 0 ? (
                  <p className="text-xs text-slate-500 py-8 text-center">No records yet.</p>
                ) : (
                  <div className="h-48">
                    <ResponsiveContainer width="100%" height="100%">
                      <PieChart>
                        <Pie
                          data={dashboard.status_breakdown}
                          dataKey="count"
                          nameKey="status"
                          innerRadius={45}
                          outerRadius={72}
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
                )}
              </div>
            </div>

            {/* Submission History Table */}
            <div className="xl:col-span-2 rounded-xl border border-slate-200 bg-white shadow-sm overflow-hidden flex flex-col">
              <div className="px-5 py-4 border-b border-slate-200 flex items-center justify-between gap-3">
                <div>
                  <h2 className="text-sm font-bold text-slate-900">Property Submission History</h2>
                  <p className="text-xs text-slate-500">Latest registrations in your assigned village.</p>
                </div>
                <Link
                  to="/gov/registry"
                  className="text-xs font-semibold text-blue-700 hover:underline"
                >
                  Open full registry →
                </Link>
              </div>
              {dashboard.recent_properties.length === 0 ? (
                <div className="p-5">
                  <GovEmptyState
                    title="No village registrations yet"
                    description="Register your first property parcel to start the verification workflow."
                    action={
                      <Link to="/gov/register" className="btn-primary text-xs">
                        Register Property
                      </Link>
                    }
                  />
                </div>
              ) : (
                <div className="overflow-x-auto flex-1">
                  <table className="w-full text-xs text-left">
                    <thead className="bg-slate-50 text-slate-500 uppercase tracking-wider border-b border-slate-200">
                      <tr>
                        <th className="px-4 py-3">Application ID</th>
                        <th className="px-4 py-3">Owner</th>
                        <th className="px-4 py-3">Survey / Docs</th>
                        <th className="px-4 py-3">Status</th>
                        <th className="px-4 py-3 text-right">Details</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100">
                      {dashboard.recent_properties.map((p) => (
                        <tr key={p.id} className="hover:bg-slate-50/80 transition-colors">
                          <td className="px-4 py-3 font-mono font-semibold text-blue-700 whitespace-nowrap">
                            {p.application_id}
                          </td>
                          <td className="px-4 py-3 font-medium text-slate-900">
                            {p.owner_full_name}
                          </td>
                          <td className="px-4 py-3 text-slate-600 whitespace-nowrap">
                            <span className="font-mono">{p.survey_number}</span> •{" "}
                            <span>{p.document_count} doc(s)</span>
                          </td>
                          <td className="px-4 py-3">
                            <GovStatusBadge
                              status={p.workflow_status}
                              duplicate={p.is_duplicate_suspect}
                            />
                          </td>
                          <td className="px-4 py-3 text-right">
                            <Link
                              to={`/gov/properties/${p.id}`}
                              className="inline-flex items-center rounded-md border border-slate-200 bg-white px-2.5 py-1 text-[11px] font-semibold text-slate-700 hover:bg-slate-50"
                            >
                              View
                            </Link>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </div>
          </div>

          {/* Recent Activity Timeline */}
          <div className="rounded-xl border border-slate-200 bg-white shadow-sm overflow-hidden">
            <div className="px-5 py-4 border-b border-slate-200">
              <h2 className="text-sm font-bold text-slate-900">Recent Village Officer Activity</h2>
            </div>
            {dashboard.recent_activities.length === 0 ? (
              <p className="p-5 text-xs text-slate-500">No recent activity logged yet.</p>
            ) : (
              <div className="divide-y divide-slate-100 text-xs">
                {dashboard.recent_activities.slice(0, 6).map((a) => (
                  <div
                    key={a.id}
                    className="px-5 py-3 flex flex-wrap items-center justify-between gap-2"
                  >
                    <div className="min-w-0">
                      <span className="font-mono font-semibold text-slate-900">{a.action}</span>
                      {a.target_id && <span className="text-slate-500"> — {a.target_id}</span>}
                    </div>
                    <span className="text-[11px] text-slate-400 whitespace-nowrap">
                      {formatDateTime(a.created_at)}
                    </span>
                  </div>
                ))}
              </div>
            )}
          </div>
        </>
      )}
    </div>
  );
};
