import React, { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import {
  Activity,
  AlertTriangle,
  Database,
  FileCheck2,
  FilePlus2,
  Lock,
  QrCode,
  ShieldAlert,
  ShieldCheck,
  Sparkles,
  XCircle,
} from "lucide-react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { EmptyState, ErrorAlert, LoadingState } from "../components/FeedbackStates";
import { HashDisplay } from "../components/HashDisplay";
import { StatCard } from "../components/StatCard";
import { StatusBadge } from "../components/StatusBadge";
import { TabHeroBanner } from "../components/TabHeroBanner";
import { useGovAuth } from "../context/GovAuthContext";
import { api } from "../services/api";
import type { DashboardSummary } from "../types/registry";
import { formatDateTime } from "../utils/format";

const STATUS_COLORS: Record<string, string> = {
  VERIFIED: "#059669",
  SIGNED: "#2563EB",
  MODIFIED: "#D97706",
  FAILED: "#DC2626",
  PENDING: "#64748B",
};

export const OverviewPage: React.FC = () => {
  const { user } = useGovAuth();
  const canRegister = user?.role === "VRO";
  const canSeed = user?.role === "STATE_HQ";
  const [data, setData] = useState<DashboardSummary | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [seeding, setSeeding] = useState(false);

  const load = async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await api.getDashboard();
      setData(res);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load dashboard.");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    load();
  }, []);

  const handleSeedDemo = async () => {
    setSeeding(true);
    setError(null);
    try {
      await api.seedDemoData();
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load synthetic sample records.");
    } finally {
      setSeeding(false);
    }
  };

  if (loading) return <LoadingState label="Loading live registry metrics..." />;
  if (error) return <ErrorAlert message={error} onRetry={load} />;
  if (!data) return null;

  const { stats, crypto_summary } = data;
  const isEmpty = stats.total_records === 0;

  return (
    <div className="space-y-6">
      {/* Banner / Quick Actions */}
      <TabHeroBanner
        compact={false}
        eyebrow="Quantum-Resistant Land Title Integrity Platform"
        title="QuantumShield Registry Console"
        description={`Every registered parcel is canonicalized, hashed with SHA-256, signed with FIPS 204 ${crypto_summary.signature_algorithm}, and anchored into a hash-linked tamper-evident audit trail.`}
        imageSrc="/images/tabs/tab-dashboard.jpg"
        imageAlt="QuantumShield Registry overview dashboard cybersecurity telemetry illustration"
        badge="Live SQLite Metrics"
        actions={
          <>
            {canRegister && (
              <Link to="/register" className="btn-primary">
                <FilePlus2 className="h-4 w-4" />
                Register Record
              </Link>
            )}
            <Link
              to="/verify"
              className="inline-flex items-center gap-2 rounded-md border border-blue-400/35 bg-[#07193c]/80 px-4 py-2 text-sm font-medium text-white hover:bg-blue-900/60 transition-colors backdrop-blur-sm"
            >
              <ShieldCheck className="h-4 w-4" />
              Verify Title
            </Link>
            {canSeed && (
              <button
                type="button"
                onClick={handleSeedDemo}
                disabled={seeding}
                className="inline-flex items-center gap-2 rounded-md border border-cyan-400/40 bg-blue-950/75 px-4 py-2 text-sm font-medium text-cyan-100 hover:bg-blue-900/75 transition-colors disabled:opacity-50 backdrop-blur-sm"
              >
                <Sparkles className="h-4 w-4" />
                {seeding ? "Loading Sample Data..." : "Load Sample Data"}
              </button>
            )}
          </>
        }
      />

      {/* KPI Cards */}
      <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-5 gap-4">
        <StatCard
          label="Total Records"
          value={stats.total_records}
          hint="Stored in SQLite"
          accent="navy"
          icon={<Database className="h-5 w-5" />}
        />
        <StatCard
          label="Signed (ML-DSA-65)"
          value={stats.signed_records}
          hint="Cryptographically signed"
          accent="blue"
          icon={<FileCheck2 className="h-5 w-5" />}
        />
        <StatCard
          label="Verified Records"
          value={stats.verified_records}
          hint="Passed hash + sig check"
          accent="emerald"
          icon={<ShieldCheck className="h-5 w-5" />}
        />
        <StatCard
          label="Failed Verifications"
          value={stats.failed_verifications}
          hint="Includes sandbox tests"
          accent="red"
          icon={<XCircle className="h-5 w-5" />}
        />
        <StatCard
          label="Tamper Events"
          value={stats.tamper_events}
          hint="Logged in audit trail"
          accent="amber"
          icon={<ShieldAlert className="h-5 w-5" />}
        />
      </div>

      {isEmpty ? (
        <EmptyState
          title="No Land Records Registered Yet"
          description="Register a new synthetic land parcel or load the sample synthetic dataset to inspect live SHA-256 hashing, ML-DSA-65 signatures, charts, and audit logs."
          action={
            <div className="flex flex-wrap justify-center gap-3">
              {canRegister && (
                <Link to="/register" className="btn-primary">
                  <FilePlus2 className="h-4 w-4" />
                  Register First Record
                </Link>
              )}
              {canSeed && (
                <button type="button" onClick={handleSeedDemo} disabled={seeding} className="btn-secondary">
                  <Sparkles className="h-4 w-4" />
                  {seeding ? "Seeding..." : "Load 6 Sample Records"}
                </button>
              )}
            </div>
          }
        />
      ) : (
        <>
          {/* Charts */}
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
            <div className="panel">
              <div className="panel-header">
                <div>
                  <h3 className="text-sm font-semibold text-slate-900">
                    Verification Status Distribution
                  </h3>
                  <p className="text-xs text-slate-500">
                    Clear distinction between signed and verified records
                  </p>
                </div>
              </div>
              <div className="panel-body h-64">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={data.status_distribution} margin={{ top: 10, right: 12, left: -16, bottom: 0 }}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" />
                    <XAxis dataKey="status" tick={{ fontSize: 11, fill: "#475569" }} />
                    <YAxis allowDecimals={false} tick={{ fontSize: 11, fill: "#475569" }} />
                    <Tooltip
                      contentStyle={{
                        backgroundColor: "#0F172A",
                        border: "none",
                        borderRadius: "6px",
                        color: "#F8FAFC",
                        fontSize: "12px",
                      }}
                    />
                    <Bar dataKey="count" radius={[4, 4, 0, 0]}>
                      {data.status_distribution.map((entry) => (
                        <Cell key={entry.status} fill={STATUS_COLORS[entry.status] || "#2563EB"} />
                      ))}
                    </Bar>
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </div>

            <div className="panel">
              <div className="panel-header">
                <div>
                  <h3 className="text-sm font-semibold text-slate-900">Registration Activity</h3>
                  <p className="text-xs text-slate-500">Records grouped by registration date</p>
                </div>
              </div>
              <div className="panel-body h-64">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={data.registration_activity} margin={{ top: 10, right: 12, left: -16, bottom: 0 }}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" />
                    <XAxis dataKey="date" tick={{ fontSize: 11, fill: "#475569" }} />
                    <YAxis allowDecimals={false} tick={{ fontSize: 11, fill: "#475569" }} />
                    <Tooltip
                      contentStyle={{
                        backgroundColor: "#0F172A",
                        border: "none",
                        borderRadius: "6px",
                        color: "#F8FAFC",
                        fontSize: "12px",
                      }}
                    />
                    <Bar dataKey="registrations" fill="#1D4ED8" radius={[4, 4, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </div>
          </div>

          {/* Cryptographic Summary + Recent Records */}
          <div className="grid grid-cols-1 xl:grid-cols-3 gap-6">
            <div className="panel xl:col-span-2">
              <div className="panel-header">
                <h3 className="text-sm font-semibold text-slate-900">Recent Registry Activity</h3>
                <Link to="/records" className="text-xs font-medium text-blue-600 hover:underline">
                  View all records
                </Link>
              </div>
              <div className="overflow-x-auto">
                <table className="w-full text-sm">
                  <thead className="bg-slate-50 border-b border-slate-200 text-xs uppercase text-slate-500">
                    <tr>
                      <th className="px-4 py-2.5 text-left font-semibold">Registry ID</th>
                      <th className="px-4 py-2.5 text-left font-semibold">Owner</th>
                      <th className="px-4 py-2.5 text-left font-semibold">District</th>
                      <th className="px-4 py-2.5 text-left font-semibold">SHA-256</th>
                      <th className="px-4 py-2.5 text-left font-semibold">Status</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {data.recent_records.map((rec) => (
                      <tr key={rec.registry_id} className="hover:bg-slate-50">
                        <td className="px-4 py-3 font-mono text-xs font-semibold text-blue-700 whitespace-nowrap">
                          <Link to={`/records/${rec.registry_id}`} className="hover:underline">
                            {rec.registry_id}
                          </Link>
                        </td>
                        <td className="px-4 py-3 text-slate-800 whitespace-nowrap">
                          {rec.owner_full_name}
                        </td>
                        <td className="px-4 py-3 text-slate-600 whitespace-nowrap">{rec.district}</td>
                        <td className="px-4 py-3">
                          <HashDisplay value={rec.sha256_hash} />
                        </td>
                        <td className="px-4 py-3 whitespace-nowrap">
                          <StatusBadge status={rec.verification_status} />
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>

            <div className="panel flex flex-col">
              <div className="panel-header">
                <div className="flex items-center gap-2">
                  <Lock className="h-4 w-4 text-blue-600" />
                  <h3 className="text-sm font-semibold text-slate-900">Cryptographic Summary</h3>
                </div>
                <Link to="/crypto" className="text-xs font-medium text-blue-600 hover:underline">
                  Inspect
                </Link>
              </div>
              <div className="panel-body space-y-3.5 text-sm flex-1">
                <div className="flex items-center justify-between gap-2">
                  <span className="text-slate-500">Signature Scheme</span>
                  <span className="font-semibold text-slate-900 font-mono text-xs">
                    {crypto_summary.signature_algorithm} ({crypto_summary.signature_standard})
                  </span>
                </div>
                <div className="flex items-center justify-between gap-2">
                  <span className="text-slate-500">Hash Algorithm</span>
                  <span className="font-semibold text-slate-900 font-mono text-xs">
                    {crypto_summary.hash_algorithm}
                  </span>
                </div>
                <div className="flex items-center justify-between gap-2">
                  <span className="text-slate-500">Active Key ID</span>
                  <span className="font-mono text-xs text-slate-800">{crypto_summary.key_id}</span>
                </div>
                <div>
                  <p className="text-xs text-slate-500 mb-1">Public Key Fingerprint (SHA-256)</p>
                  <HashDisplay value={crypto_summary.public_key_fingerprint} />
                </div>
                <div className="flex items-center justify-between gap-2 pt-2 border-t border-slate-100">
                  <span className="text-slate-500">Audit Chain Integrity</span>
                  <StatusBadge status={crypto_summary.audit_chain_status} />
                </div>
                <div className="flex items-center justify-between gap-2">
                  <span className="text-slate-500">Audit Events Logged</span>
                  <span className="font-semibold text-slate-900">{crypto_summary.audit_event_count}</span>
                </div>
                <div className="pt-2 flex flex-col gap-2">
                  <Link to="/qr-verify" className="btn-secondary w-full text-xs">
                    <QrCode className="h-3.5 w-3.5" />
                    Open QR Verification Center
                  </Link>
                </div>
              </div>
            </div>
          </div>

          {/* Recent Audit Events */}
          <div className="panel">
            <div className="panel-header">
              <div className="flex items-center gap-2">
                <Activity className="h-4 w-4 text-slate-600" />
                <h3 className="text-sm font-semibold text-slate-900">Recent Audit Events</h3>
              </div>
              <Link to="/audit" className="text-xs font-medium text-blue-600 hover:underline">
                Full audit trail
              </Link>
            </div>
            <div className="divide-y divide-slate-100">
              {data.recent_audit_events.map((evt) => (
                <div
                  key={evt.event_id}
                  className="px-5 py-3 flex flex-col sm:flex-row sm:items-center justify-between gap-2 text-xs"
                >
                  <div className="flex items-center gap-3 min-w-0">
                    <span className="font-mono font-semibold text-slate-900 bg-slate-100 px-2 py-0.5 rounded border border-slate-200 shrink-0">
                      {evt.event_type}
                    </span>
                    <span className="font-mono text-blue-700 truncate">
                      {evt.registry_id || "SYSTEM"}
                    </span>
                  </div>
                  <div className="flex items-center gap-4 text-slate-500 shrink-0">
                    <HashDisplay value={evt.current_event_hash} />
                    <span>{formatDateTime(evt.timestamp)}</span>
                  </div>
                </div>
              ))}
            </div>
          </div>
        </>
      )}

      {/* Disclaimer */}
      <div className="rounded-md border border-slate-200 bg-white p-3.5 flex items-start gap-2.5 text-xs text-slate-600">
        <AlertTriangle className="h-4 w-4 text-amber-600 shrink-0 mt-0.5" />
        <p>{data.prototype_notice}</p>
      </div>
    </div>
  );
};
