import React, { useState } from "react";
import { Link } from "react-router-dom";
import {
  Activity,
  CheckCircle2,
  FilePlus2,
  Play,
  ShieldAlert,
  ShieldCheck,
  XCircle,
} from "lucide-react";
import { ErrorAlert } from "../components/FeedbackStates";
import { HashDisplay } from "../components/HashDisplay";
import { TabHeroBanner } from "../components/TabHeroBanner";
import { api } from "../services/api";

type GuidedDemoResult = Awaited<ReturnType<typeof api.runGuidedDemo>>;

export const GuidedDemoPage: React.FC = () => {
  const [tamperedArea, setTamperedArea] = useState("9999");
  const [stepReached, setStepReached] = useState(0);
  const [running, setRunning] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [data, setData] = useState<GuidedDemoResult | null>(null);

  const runDemo = async () => {
    setRunning(true);
    setError(null);
    try {
      const res = await api.runGuidedDemo(tamperedArea.trim() || "9999");
      setData(res);
      setStepReached(5);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to run sandbox demo.");
    } finally {
      setRunning(false);
    }
  };

  return (
    <div className="space-y-6 max-w-5xl">
      <TabHeroBanner
        eyebrow="Public Interactive Sandbox • Prototype Only"
        title="Try the Demo: Sign → Verify → Tamper → Catch"
        description="Runs an isolated in-memory ML-DSA-65 walkthrough without modifying real database records and without granting any officer login or write rights."
        imageSrc="/images/tabs/tab-verify.jpg"
        imageAlt="Post-quantum cryptographic sandbox verification flow"
        badge="Zero DB Writes"
        actions={
          <button type="button" onClick={runDemo} disabled={running} className="btn-primary text-xs">
            <Play className="h-4 w-4" />
            {running ? "Running ML-DSA-65 Sandbox..." : data ? "Re-run Guided Demo" : "Try the demo"}
          </button>
        }
      />

      {/* Controls */}
      <div className="panel p-5 flex flex-col sm:flex-row sm:items-end justify-between gap-4">
        <div className="space-y-1 flex-1">
          <p className="text-xs font-semibold text-slate-800">
            Simulated Attacker Edit (Sandbox Copy Only)
          </p>
          <p className="text-[11px] text-slate-500">
            Original synthetic land area is <strong className="font-mono">320 Sq. Yards</strong>.
            Choose the altered value the sandbox attacker will try to inject in Step 3.
          </p>
        </div>
        <div className="flex items-end gap-2">
          <div>
            <label htmlFor="tampered-area" className="form-label">
              Tampered Area
            </label>
            <input
              id="tampered-area"
              type="text"
              className="form-input font-mono text-xs w-36"
              value={tamperedArea}
              onChange={(e) => setTamperedArea(e.target.value)}
            />
          </div>
          <button type="button" onClick={runDemo} disabled={running} className="btn-primary text-xs py-2">
            {running ? "Running..." : "Start 5-Step Flow"}
          </button>
        </div>
      </div>

      {error && <ErrorAlert message={error} onRetry={runDemo} />}

      {data && (
        <div className="space-y-4">
          <div className="rounded-lg border border-blue-200 bg-blue-50/70 px-4 py-2.5 text-xs text-blue-900 flex flex-wrap items-center justify-between gap-2">
            <span>{data.notice}</span>
            <span className="font-mono text-[11px] font-semibold">
              DB Altered: {String(data.database_altered)} • Officer Rights:{" "}
              {String(data.officer_rights_granted)}
            </span>
          </div>

          {/* Step 1: Register */}
          {stepReached >= 1 && (
            <div className="panel p-5 space-y-2.5 text-xs">
              <div className="flex items-center justify-between gap-2">
                <h3 className="text-sm font-bold text-slate-900 flex items-center gap-2">
                  <FilePlus2 className="h-4 w-4 text-blue-600" />
                  1. Register &amp; Sign Sample Record ({data.algorithm} / {data.standard})
                </h3>
                <span className="rounded-full bg-blue-50 border border-blue-200 px-2.5 py-0.5 font-semibold text-blue-700 text-[10px]">
                  {data.steps.register.signature_status} ({data.signature_size_bytes} B)
                </span>
              </div>
              <p className="text-slate-600">
                Parcel <strong className="font-mono">{String(data.steps.register.record.registry_id)}</strong>{" "}
                — Area: <strong className="font-mono">320 Sq. Yards</strong> • Survey:{" "}
                <strong className="font-mono">{String(data.steps.register.record.survey_number)}</strong>
              </p>
              <HashDisplay value={data.steps.register.sha256_hash} label="SHA-256:" full />
            </div>
          )}

          {/* Step 2: Verify original -> PASS */}
          {stepReached >= 2 && (
            <div className="panel border-emerald-200 bg-emerald-50/40 p-5 space-y-2 text-xs">
              <div className="flex items-center justify-between gap-2">
                <h3 className="text-sm font-bold text-emerald-900 flex items-center gap-2">
                  <CheckCircle2 className="h-4 w-4 text-emerald-600" />
                  2. Verify Original Record
                </h3>
                <span className="rounded-full bg-emerald-100 border border-emerald-300 px-2.5 py-0.5 font-bold text-emerald-800 text-[10px]">
                  PASS ({data.steps.verify_original.final_status})
                </span>
              </div>
              <p className="text-emerald-800">
                Hash Match: <strong>{String(data.steps.verify_original.hash_match)}</strong> •
                ML-DSA-65 Signature Valid:{" "}
                <strong>{String(data.steps.verify_original.signature_valid)}</strong>
              </p>
            </div>
          )}

          {/* Step 3: Tamper sandbox copy */}
          {stepReached >= 3 && (
            <div className="panel border-amber-200 bg-amber-50/40 p-5 space-y-2 text-xs">
              <h3 className="text-sm font-bold text-amber-950 flex items-center gap-2">
                <ShieldAlert className="h-4 w-4 text-amber-600" />
                3. Tamper Sandbox Copy (In-Memory Only)
              </h3>
              <p className="text-amber-900">
                Modified <strong className="font-mono">{data.steps.tamper.field}</strong> from{" "}
                <strong className="font-mono">{data.steps.tamper.original_value}</strong> to{" "}
                <strong className="font-mono">{data.steps.tamper.tampered_value}</strong>.
              </p>
            </div>
          )}

          {/* Step 4: Verify tampered -> FAIL */}
          {stepReached >= 4 && (
            <div className="panel border-red-200 bg-red-50/40 p-5 space-y-2.5 text-xs">
              <div className="flex items-center justify-between gap-2">
                <h3 className="text-sm font-bold text-red-900 flex items-center gap-2">
                  <XCircle className="h-4 w-4 text-red-600" />
                  4. Verify Tampered Copy
                </h3>
                <span className="rounded-full bg-red-100 border border-red-300 px-2.5 py-0.5 font-bold text-red-800 text-[10px]">
                  FAIL ({data.steps.verify_tampered.final_status})
                </span>
              </div>
              <p className="text-red-800">
                Hash Match: <strong>{String(data.steps.verify_tampered.hash_match)}</strong> •
                ML-DSA-65 Signature Valid:{" "}
                <strong>{String(data.steps.verify_tampered.signature_valid)}</strong>
              </p>
              <HashDisplay value={data.steps.verify_tampered.calculated_hash} label="Tampered SHA-256:" full />
            </div>
          )}

          {/* Step 5: Hash-linked sandbox audit entries */}
          {stepReached >= 5 && (
            <div className="panel overflow-hidden">
              <div className="panel-header">
                <div className="flex items-center gap-2">
                  <Activity className="h-4 w-4 text-blue-600" />
                  <h3 className="text-sm font-semibold text-slate-900">
                    5. Sandbox Hash-Linked Audit Entries ({data.steps.audit_entries.length})
                  </h3>
                </div>
              </div>
              <div className="overflow-x-auto">
                <table className="w-full text-xs">
                  <thead className="bg-slate-50 border-b border-slate-200 uppercase text-slate-500">
                    <tr>
                      <th className="px-4 py-2.5 text-left font-semibold">Event ID</th>
                      <th className="px-4 py-2.5 text-left font-semibold">Type</th>
                      <th className="px-4 py-2.5 text-left font-semibold">Previous Hash</th>
                      <th className="px-4 py-2.5 text-left font-semibold">Current Hash</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {data.steps.audit_entries.map((ev) => (
                      <tr key={ev.event_id}>
                        <td className="px-4 py-2.5 font-mono text-slate-700">{ev.event_id}</td>
                        <td className="px-4 py-2.5 font-mono font-semibold text-slate-900">
                          {ev.event_type}
                        </td>
                        <td className="px-4 py-2.5">
                          <HashDisplay value={ev.previous_event_hash} />
                        </td>
                        <td className="px-4 py-2.5">
                          <HashDisplay value={ev.current_event_hash} />
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          )}

          <div className="flex flex-wrap gap-2 pt-1">
            <Link to="/verify" className="btn-secondary text-xs">
              <ShieldCheck className="h-4 w-4" /> Public Record Verification
            </Link>
            <Link to="/login" className="btn-primary text-xs">
              Officer Sign In
            </Link>
          </div>
        </div>
      )}
    </div>
  );
};
