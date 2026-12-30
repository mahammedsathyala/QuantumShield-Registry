import React, { useEffect, useState } from "react";
import { CheckCircle2, KeyRound, Lock, Play, RefreshCw, ShieldCheck } from "lucide-react";
import { ErrorAlert, LoadingState } from "../components/FeedbackStates";
import { HashDisplay } from "../components/HashDisplay";
import { TabHeroBanner } from "../components/TabHeroBanner";
import { useGovAuth } from "../context/GovAuthContext";
import { api } from "../services/api";

export const CryptoSecurityPage: React.FC = () => {
  const { user } = useGovAuth();
  const canManageKeys = user?.role === "STATE_HQ" && !user?.is_judge_account;
  const [status, setStatus] = useState<Awaited<ReturnType<typeof api.getCryptoStatus>> | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [selfTestRes, setSelfTestRes] = useState<Record<string, unknown> | null>(null);

  // Interactive demo
  const [demoText, setDemoText] = useState(
    '{"owner":"Ananya Rao","survey":"142/A","area":"320 Sq. Yards"}'
  );
  const [tamperText, setTamperText] = useState(
    '{"owner":"Ananya Rao","survey":"142/A","area":"920 Sq. Yards"}'
  );
  const [demoRes, setDemoRes] = useState<Awaited<ReturnType<typeof api.demoSignVerify>> | null>(null);
  const [runningDemo, setRunningDemo] = useState(false);
  const [rotating, setRotating] = useState(false);
  const [lifecycleMsg, setLifecycleMsg] = useState<string | null>(null);

  const load = async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await api.getCryptoStatus();
      setStatus(res);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load crypto status.");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    load();
  }, []);

  const handleSelfTest = async () => {
    const res = await api.runSelfTest();
    setSelfTestRes(res);
  };

  const handleInteractiveDemo = async (e: React.FormEvent) => {
    e.preventDefault();
    setRunningDemo(true);
    try {
      const res = await api.demoSignVerify(demoText, tamperText);
      setDemoRes(res);
    } finally {
      setRunningDemo(false);
    }
  };

  if (loading) return <LoadingState label="Inspecting ML-DSA-65 runtime backend..." />;
  if (error) return <ErrorAlert message={error} onRetry={load} />;
  if (!status) return null;

  const { capabilities, active_key, runtime_metrics } = status;

  return (
    <div className="space-y-6 max-w-6xl">
      <TabHeroBanner
        eyebrow="Post-Quantum Security Core • FIPS 204"
        title="Cryptographic Security Module"
        description="Live status of the backend FIPS 204 ML-DSA-65, optional Hybrid Ed25519 companion key, and SHA-256 implementation. Private keys are never exposed."
        imageSrc="/images/tabs/tab-crypto.jpg"
        imageAlt="3D glowing module-lattice post-quantum cryptography matrix illustration"
        badge="Key Rotation Ready"
        actions={
          <button type="button" onClick={handleSelfTest} className="btn-primary text-xs shrink-0">
            <Play className="h-3.5 w-3.5" />
            Run FIPS 204 Self-Test
          </button>
        }
      />

      {/* Live Status Grid */}
      <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
        <div className="panel">
          <div className="panel-header">
            <div className="flex items-center gap-2">
              <ShieldCheck className="h-4 w-4 text-emerald-600" />
              <h3 className="text-sm font-semibold text-slate-900">
                Active Post-Quantum Algorithm
              </h3>
            </div>
            <span className="rounded-full bg-emerald-50 border border-emerald-200 px-2.5 py-0.5 text-[11px] font-semibold text-emerald-700">
              {capabilities.mldsa65_supported ? "VERIFIED ACTIVE" : "UNAVAILABLE"}
            </span>
          </div>
          <div className="panel-body space-y-3 text-xs">
            <div className="flex justify-between border-b border-slate-100 pb-2">
              <span className="text-slate-500">Algorithm</span>
              <span className="font-mono font-bold text-slate-900">{capabilities.algorithm}</span>
            </div>
            <div className="flex justify-between border-b border-slate-100 pb-2">
              <span className="text-slate-500">Standard</span>
              <span className="font-mono font-semibold text-slate-900">
                {capabilities.standard} (NIST Category {capabilities.nist_security_level})
              </span>
            </div>
            <div className="flex justify-between border-b border-slate-100 pb-2">
              <span className="text-slate-500">Crypto Library</span>
              <span className="font-mono text-slate-800">{capabilities.library}</span>
            </div>
            <div className="flex justify-between border-b border-slate-100 pb-2">
              <span className="text-slate-500">OpenSSL Backend</span>
              <span className="font-mono text-slate-800">{capabilities.openssl_backend}</span>
            </div>
            <div className="flex justify-between border-b border-slate-100 pb-2">
              <span className="text-slate-500">Key / Signature Sizes</span>
              <span className="font-mono text-slate-800">
                PK {capabilities.public_key_size_bytes}B • Seed {capabilities.private_seed_size_bytes}B • Sig{" "}
                {capabilities.signature_size_bytes}B
              </span>
            </div>
            <div className="flex justify-between">
              <span className="text-slate-500">Domain Context</span>
              <span className="font-mono text-slate-800">{status.signature_context}</span>
            </div>
          </div>
        </div>

        <div className="panel">
          <div className="panel-header">
            <div className="flex items-center gap-2">
              <KeyRound className="h-4 w-4 text-blue-600" />
              <h3 className="text-sm font-semibold text-slate-900">
                Active Key & Runtime Status
              </h3>
            </div>
          </div>
          <div className="panel-body space-y-3 text-xs">
            <div className="flex justify-between border-b border-slate-100 pb-2">
              <span className="text-slate-500">Public Key ID</span>
              <span className="font-mono font-semibold text-blue-700">{active_key.key_id}</span>
            </div>
            <div className="border-b border-slate-100 pb-2">
              <p className="text-slate-500 mb-1">Public Key Fingerprint (SHA-256)</p>
              <HashDisplay value={active_key.fingerprint_sha256} full />
            </div>
            <div className="flex justify-between border-b border-slate-100 pb-2">
              <span className="text-slate-500">Private Key Storage</span>
              <span className="font-medium text-slate-800">{active_key.storage_mode}</span>
            </div>
            <div className="flex justify-between border-b border-slate-100 pb-2">
              <span className="text-slate-500">Stored in SQLite / Exposed</span>
              <span className="font-semibold text-emerald-700">NO / NEVER</span>
            </div>
            <div className="grid grid-cols-3 gap-2 pt-1 text-center">
              <div className="rounded bg-slate-50 border border-slate-200 p-2">
                <p className="text-lg font-bold text-slate-900">
                  {runtime_metrics.signatures_generated}
                </p>
                <p className="text-[10px] text-slate-500 uppercase">Signatures</p>
              </div>
              <div className="rounded bg-emerald-50 border border-emerald-200 p-2">
                <p className="text-lg font-bold text-emerald-700">
                  {runtime_metrics.verifications_passed}
                </p>
                <p className="text-[10px] text-emerald-700 uppercase">Passed</p>
              </div>
              <div className="rounded bg-red-50 border border-red-200 p-2">
                <p className="text-lg font-bold text-red-700">
                  {runtime_metrics.verifications_failed}
                </p>
                <p className="text-[10px] text-red-700 uppercase">Failed</p>
              </div>
            </div>
          </div>
        </div>
      </div>

      {selfTestRes && (
        <div className="panel border-emerald-200 bg-emerald-50/40 p-4 text-xs">
          <div className="flex items-center gap-2 font-bold text-emerald-800 mb-2">
            <CheckCircle2 className="h-4 w-4" />
            FIPS 204 Runtime Self-Test Passed: {String(selfTestRes.passed)}
          </div>
          <pre className="font-mono text-[11px] text-slate-800 overflow-x-auto">
            {JSON.stringify(selfTestRes, null, 2)}
          </pre>
        </div>
      )}

      {/* Key Rotation & Lifecycle Management */}
      <div className="panel overflow-hidden">
        <div className="panel-header">
          <div className="flex items-center gap-2">
            <RefreshCw className="h-4 w-4 text-blue-600" />
            <div>
              <h3 className="text-sm font-semibold text-slate-900">
                ML-DSA-65 Key Rotation & Public Key Registry
              </h3>
              <p className="text-xs text-slate-500">
                Old keys move to RETIRED so historical signatures keep verifying. Marking a key
                REVOKED immediately rejects records signed by it.
              </p>
            </div>
          </div>
          {canManageKeys ? (
            <button
              type="button"
              disabled={rotating}
              onClick={async () => {
                setRotating(true);
                setLifecycleMsg(null);
                try {
                  const res = await api.rotateSigningKey("Operator-initiated key rotation");
                  setLifecycleMsg(
                    `Rotated ${res.previous_key_id || "none"} → ${res.active_key.key_id}`
                  );
                  await load();
                } catch (err) {
                  setError(err instanceof Error ? err.message : "Key rotation failed.");
                } finally {
                  setRotating(false);
                }
              }}
              className="btn-secondary text-xs shrink-0"
            >
              <RefreshCw className={`h-3.5 w-3.5 ${rotating ? "animate-spin" : ""}`} />
              {rotating ? "Rotating..." : "Rotate Active Key"}
            </button>
          ) : (
            <span className="rounded-full bg-slate-100 border border-slate-200 px-3 py-1 text-[11px] font-medium text-slate-600 shrink-0">
              {user?.is_judge_account
                ? "Judge account: key rotation/revocation disabled"
                : "Read-only (State HQ only)"}
            </span>
          )}
        </div>
        {lifecycleMsg && (
          <div className="px-5 py-2.5 bg-emerald-50 border-b border-emerald-200 text-xs text-emerald-800 font-medium">
            {lifecycleMsg}
          </div>
        )}
        <div className="overflow-x-auto">
          <table className="w-full text-xs">
            <thead className="bg-slate-50 border-b border-slate-200 uppercase text-slate-500">
              <tr>
                <th className="px-4 py-2.5 text-left font-semibold">Key ID</th>
                <th className="px-4 py-2.5 text-left font-semibold">Algorithm</th>
                <th className="px-4 py-2.5 text-left font-semibold">Status</th>
                <th className="px-4 py-2.5 text-left font-semibold">Fingerprint</th>
                <th className="px-4 py-2.5 text-right font-semibold">Lifecycle Action</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {status.public_keys.map((pk) => (
                <tr key={pk.key_id} className="hover:bg-slate-50">
                  <td className="px-4 py-2.5 font-mono font-semibold text-slate-900">
                    {pk.key_id}
                  </td>
                  <td className="px-4 py-2.5 font-mono text-slate-600">{pk.algorithm}</td>
                  <td className="px-4 py-2.5">
                    <span
                      className={`rounded-full px-2 py-0.5 text-[10px] font-semibold border ${
                        pk.status === "ACTIVE"
                          ? "bg-emerald-50 text-emerald-700 border-emerald-200"
                          : pk.status === "REVOKED"
                          ? "bg-red-50 text-red-700 border-red-200"
                          : "bg-slate-100 text-slate-700 border-slate-200"
                      }`}
                    >
                      {pk.status}
                    </span>
                  </td>
                  <td className="px-4 py-2.5">
                    <HashDisplay value={pk.fingerprint_sha256} />
                  </td>
                  <td className="px-4 py-2.5 text-right">
                    {!canManageKeys ? (
                      <span className="text-[11px] text-slate-400">Restricted</span>
                    ) : pk.status === "ACTIVE" ? (
                      <span className="text-[11px] text-slate-400">Current signer</span>
                    ) : pk.status === "RETIRED" ? (
                      <button
                        type="button"
                        onClick={async () => {
                          try {
                            await api.updateKeyStatus(
                              pk.key_id,
                              "REVOKED",
                              "Marked compromised from security console"
                            );
                            setLifecycleMsg(`Key ${pk.key_id} marked REVOKED.`);
                            await load();
                          } catch (err) {
                            setError(err instanceof Error ? err.message : "Status update failed.");
                          }
                        }}
                        className="text-red-600 hover:underline font-medium"
                      >
                        Mark Revoked
                      </button>
                    ) : (
                      <button
                        type="button"
                        onClick={async () => {
                          try {
                            await api.updateKeyStatus(
                              pk.key_id,
                              "RETIRED",
                              "Restored to historical RETIRED verification state"
                            );
                            setLifecycleMsg(`Key ${pk.key_id} restored to RETIRED.`);
                            await load();
                          } catch (err) {
                            setError(err instanceof Error ? err.message : "Status update failed.");
                          }
                        }}
                        className="text-blue-600 hover:underline font-medium"
                      >
                        Restore Retired
                      </button>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        {status.hybrid_companion_key && (
          <div className="px-5 py-3 bg-slate-50 border-t border-slate-200 text-xs flex flex-wrap items-center justify-between gap-2">
            <span className="text-slate-600">
              Hybrid Companion Key (<strong className="font-mono">Ed25519</strong>):{" "}
              <strong className="font-mono text-slate-900">
                {status.hybrid_companion_key.key_id}
              </strong>
            </span>
            <HashDisplay value={status.hybrid_companion_key.fingerprint_sha256} />
          </div>
        )}
      </div>

      {/* Interactive Lab */}
      <form onSubmit={handleInteractiveDemo} className="panel">
        <div className="panel-header">
          <div className="flex items-center gap-2">
            <Lock className="h-4 w-4 text-blue-600" />
            <h3 className="text-sm font-semibold text-slate-900">
              Interactive SHA-256 + ML-DSA-65 Lab
            </h3>
          </div>
        </div>
        <div className="panel-body space-y-4">
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            <div>
              <label className="form-label">Original Record Text</label>
              <textarea
                rows={3}
                className="form-input font-mono text-xs"
                value={demoText}
                onChange={(e) => setDemoText(e.target.value)}
              />
            </div>
            <div>
              <label className="form-label">Tampered Comparison Text</label>
              <textarea
                rows={3}
                className="form-input font-mono text-xs"
                value={tamperText}
                onChange={(e) => setTamperText(e.target.value)}
              />
            </div>
          </div>
          <button type="submit" disabled={runningDemo} className="btn-primary text-xs">
            {runningDemo ? "Signing & Verifying..." : "Hash, Sign (ML-DSA-65) & Compare"}
          </button>

          {demoRes && (
            <div className="grid grid-cols-1 md:grid-cols-2 gap-4 text-xs pt-2">
              <div className="p-4 rounded border border-emerald-200 bg-emerald-50/50 space-y-2">
                <p className="font-bold text-emerald-900">Original Payload Verification</p>
                <p className="text-slate-600">SHA-256 Digest:</p>
                <HashDisplay value={demoRes.sha256_hash} full />
                <p>
                  ML-DSA-65 Verify:{" "}
                  <strong className="text-emerald-700">
                    {demoRes.original_verification_valid ? "VALID" : "FAILED"}
                  </strong>{" "}
                  ({demoRes.signature_size_bytes} bytes)
                </p>
              </div>
              {demoRes.tamper_check && (
                <div className="p-4 rounded border border-red-200 bg-red-50/50 space-y-2">
                  <p className="font-bold text-red-900">Tampered Payload Verification</p>
                  <p className="text-slate-600">SHA-256 Digest:</p>
                  <HashDisplay value={demoRes.tamper_check.tampered_sha256} full />
                  <p>
                    Hash Match:{" "}
                    <strong className={demoRes.tamper_check.hash_match ? "text-emerald-700" : "text-red-700"}>
                      {demoRes.tamper_check.hash_match ? "MATCH" : "MISMATCH"}
                    </strong>{" "}
                    • ML-DSA-65 Verify:{" "}
                    <strong className={demoRes.tamper_check.signature_valid ? "text-emerald-700" : "text-red-700"}>
                      {demoRes.tamper_check.signature_valid ? "VALID" : "FAILED"}
                    </strong>
                  </p>
                </div>
              )}
            </div>
          )}
        </div>
      </form>

      {/* Educational Section */}
      <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
        <div className="panel p-5 space-y-2 text-sm text-slate-700">
          <h3 className="font-semibold text-slate-900">Why SHA-256 + ML-DSA-65?</h3>
          <p className="text-xs leading-relaxed">
            <strong>SHA-256</strong> produces a fixed 256-bit cryptographic fingerprint of the
            canonicalized land record. Any single-character change completely transforms the hash
            (avalanche effect).
          </p>
          <p className="text-xs leading-relaxed">
            <strong>ML-DSA-65 (FIPS 204)</strong> — formerly CRYSTALS-Dilithium — binds that record
            to an issuer key using the hardness of Module-LWE / Module-SIS lattice problems. Unlike
            SHA-256 alone, an attacker who rewrites both the record and its stored hash cannot forge
            a valid signature without the private signing key.
          </p>
        </div>
        <div className="panel p-5 space-y-2 text-sm text-slate-700">
          <h3 className="font-semibold text-slate-900">
            Relevance to Long-Term Government Records
          </h3>
          <p className="text-xs leading-relaxed">
            Land deeds often remain legally relied upon for <strong>50–100+ years</strong>. Classical
            public-key signatures (RSA-2048, ECDSA P-256) depend on integer factorization or
            elliptic curve discrete logarithms, both broken by Shor&rsquo;s algorithm on a
            sufficiently large cryptographically relevant quantum computer (CRQC).
          </p>
          <p className="text-xs leading-relaxed">
            Migrating registries to NIST-standardized post-quantum signatures early protects
            long-lived public records against future signature forgery risks — while honestly
            noting no algorithm is claimed to be unconditionally &ldquo;quantum-proof&rdquo;.
          </p>
        </div>
      </div>
    </div>
  );
};
