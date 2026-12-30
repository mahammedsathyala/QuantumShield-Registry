import React, { useEffect, useState } from "react";
import { AlertTriangle, CheckCircle2, Settings, Shield, Sparkles } from "lucide-react";
import { ErrorAlert, LoadingState } from "../components/FeedbackStates";
import { HashDisplay } from "../components/HashDisplay";
import { TabHeroBanner } from "../components/TabHeroBanner";
import { useGovAuth } from "../context/GovAuthContext";
import { api } from "../services/api";

export const SettingsPage: React.FC = () => {
  const { user } = useGovAuth();
  const isStateHq = user?.role === "STATE_HQ";
  const [settings, setSettings] = useState<Awaited<ReturnType<typeof api.getSettings>> | null>(null);
  const [roleState, setRoleState] = useState<Awaited<ReturnType<typeof api.getAuthRoles>> | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [seedMsg, setSeedMsg] = useState<string | null>(null);
  const [seeding, setSeeding] = useState(false);

  const load = async () => {
    setLoading(true);
    setError(null);
    try {
      const [s, r] = await Promise.all([api.getSettings(), api.getAuthRoles()]);
      setSettings(s);
      setRoleState(r);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load settings.");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    load();
  }, []);

  const handleSeed = async () => {
    setSeeding(true);
    setSeedMsg(null);
    try {
      const res = await api.seedDemoData();
      setSeedMsg(`Created ${res.created_count} synthetic record(s), skipped ${res.skipped_existing}.`);
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Seeding failed.");
    } finally {
      setSeeding(false);
    }
  };

  if (loading) return <LoadingState label="Loading system configuration..." />;
  if (error) return <ErrorAlert message={error} onRetry={load} />;
  if (!settings) return null;

  return (
    <div className="space-y-6 max-w-5xl">
      <TabHeroBanner
        eyebrow="Governance Roles & Key Storage"
        title="System Configuration & Boundaries"
        description="Read-only runtime configuration, encrypted local keystore policy, RBAC governance role session controls, and synthetic sample dataset tools."
        imageSrc="/images/tabs/tab-settings.jpg"
        imageAlt="Secure hardware vault and key-storage configuration illustration"
        badge="RBAC Controls"
      />

      <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
        <div className="panel">
          <div className="panel-header">
            <div className="flex items-center gap-2">
              <Settings className="h-4 w-4 text-blue-600" />
              <h3 className="text-sm font-semibold text-slate-900">Application Runtime</h3>
            </div>
          </div>
          <div className="panel-body space-y-2.5 text-xs">
            <div className="flex justify-between border-b border-slate-100 pb-2">
              <span className="text-slate-500">Application</span>
              <span className="font-semibold text-slate-900">
                {settings.app_name} v{settings.version}
              </span>
            </div>
            <div className="flex justify-between border-b border-slate-100 pb-2">
              <span className="text-slate-500">Environment</span>
              <span className="font-mono text-slate-800">{settings.environment}</span>
            </div>
            <div className="flex justify-between border-b border-slate-100 pb-2">
              <span className="text-slate-500">Database Engine</span>
              <span className="text-slate-800">{settings.database_engine}</span>
            </div>
            <div className="flex justify-between border-b border-slate-100 pb-2">
              <span className="text-slate-500">Registered Records</span>
              <span className="font-bold text-slate-900">{settings.record_count}</span>
            </div>
            <div className="flex justify-between border-b border-slate-100 pb-2">
              <span className="text-slate-500">Hash / Signature</span>
              <span className="font-mono font-semibold text-blue-700">
                {settings.hash_algorithm} / {settings.signature_algorithm} ({settings.signature_standard})
              </span>
            </div>
            <div className="flex justify-between">
              <span className="text-slate-500">QR Base URL</span>
              <span className="font-mono text-slate-800">{settings.frontend_base_url}</span>
            </div>
          </div>
        </div>

        <div className="panel">
          <div className="panel-header">
            <h3 className="text-sm font-semibold text-slate-900">Key Storage Configuration</h3>
          </div>
          <div className="panel-body space-y-2.5 text-xs">
            <div className="flex justify-between border-b border-slate-100 pb-2">
              <span className="text-slate-500">Key ID</span>
              <span className="font-mono font-semibold text-blue-700">
                {settings.key_storage.key_id}
              </span>
            </div>
            <div className="border-b border-slate-100 pb-2">
              <p className="text-slate-500 mb-1">Public Key Fingerprint</p>
              <HashDisplay value={settings.key_storage.fingerprint_sha256} full />
            </div>
            <div className="flex justify-between border-b border-slate-100 pb-2">
              <span className="text-slate-500">Storage Mode</span>
              <span className="text-slate-800">{settings.key_storage.storage_mode}</span>
            </div>
            <div className="flex justify-between">
              <span className="text-slate-500">Private Key in SQLite</span>
              <span className="font-semibold text-emerald-700">FALSE (Protected)</span>
            </div>
          </div>
        </div>
      </div>

      {/* Authenticated Session & Role Matrix */}
      {roleState && (
        <div className="panel p-5 space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-2">
              <Shield className="h-4 w-4 text-blue-600" />
              <h3 className="text-sm font-semibold text-slate-900">
                Authenticated Session &amp; Role Permissions
              </h3>
            </div>
            <span className="rounded-full px-2.5 py-0.5 text-[10px] font-semibold border bg-blue-50 text-blue-700 border-blue-200">
              SERVER-ENFORCED (DB SESSIONS + CSRF)
            </span>
          </div>
          <p className="text-xs text-slate-500">
            Signed in as <strong className="font-mono text-slate-800">{user?.username}</strong> (
            <strong className="font-mono text-blue-700">{user?.role}</strong>
            {user?.is_judge_account ? " • Judge Account — key rotation/revocation disabled" : ""}
            ). Direct self-issued role tokens are disabled; sign out and sign in via{" "}
            <code>/login</code> to switch roles.
          </p>
          <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
            {roleState.roles.map((r) => {
              const active = user?.role === r.role;
              return (
                <div
                  key={r.role}
                  className={`text-left p-3 rounded-md border text-xs ${
                    active ? "border-blue-500 bg-blue-50" : "border-slate-200 bg-slate-50/50"
                  }`}
                >
                  <p className="font-mono font-bold text-slate-900">
                    {r.role} {active && "(Current Session)"}
                  </p>
                  <p className="text-slate-600 mt-1">{r.description}</p>
                </div>
              );
            })}
          </div>
        </div>
      )}

      {/* Sample Data Utility (STATE_HQ only) */}
      <div className="panel p-5 flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <h3 className="text-sm font-semibold text-slate-900">Synthetic Sample Dataset</h3>
          <p className="text-xs text-slate-500 mt-0.5">
            Idempotently loads 6 clearly labeled synthetic land records (3 signed, 3 verified) and
            creates a signed ML-DSA-65 audit checkpoint.
          </p>
          {seedMsg && (
            <p className="mt-2 text-xs text-emerald-700 flex items-center gap-1.5 font-medium">
              <CheckCircle2 className="h-3.5 w-3.5" /> {seedMsg}
            </p>
          )}
        </div>
        {isStateHq ? (
          <button type="button" onClick={handleSeed} disabled={seeding} className="btn-primary text-xs shrink-0">
            <Sparkles className="h-4 w-4" />
            {seeding ? "Seeding..." : "Load Sample Data"}
          </button>
        ) : (
          <span className="rounded-full bg-slate-100 border border-slate-200 px-3 py-1 text-[11px] font-medium text-slate-600 shrink-0">
            State HQ only
          </span>
        )}
      </div>

      {/* Limitations */}
      <div className="panel border-amber-200 bg-amber-50/40 p-5 space-y-2.5">
        <div className="flex items-center gap-2 text-amber-900 font-semibold text-sm">
          <AlertTriangle className="h-4 w-4 text-amber-600" />
          Known Prototype Limitations
        </div>
        <ul className="list-disc pl-5 space-y-1.5 text-xs text-amber-950">
          {settings.limitations.map((lim, i) => (
            <li key={i}>{lim}</li>
          ))}
        </ul>
      </div>
    </div>
  );
};
