import React, { useEffect, useState } from "react";
import { CheckCircle2, KeyRound, Lock, Play, ShieldCheck } from "lucide-react";
import { ErrorAlert, LoadingState } from "../components/FeedbackStates";
import { HashDisplay } from "../components/HashDisplay";
import { api } from "../services/api";

export const CryptoSecurityPage: React.FC = () => {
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
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div>
          <h2 className="text-lg font-semibold text-slate-900">Cryptographic Security Module</h2>
          <p className="text-sm text-slate-500">
            Live status of the backend FIPS 204 ML-DSA-65 and SHA-256 implementation. Private keys
            are never exposed.
          </p>
        </div>
        <button type="button" onClick={handleSelfTest} className="btn-primary text-xs shrink-0">
          <Play className="h-3.5 w-3.5" />
          Run FIPS 204 Self-Test
        </button>
      </div>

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

      {/* Interactive Demo */}
      <form onSubmit={handleInteractiveDemo} className="panel">
        <div className="panel-header">
          <div className="flex items-center gap-2">
            <Lock className="h-4 w-4 text-blue-600" />
            <h3 className="text-sm font-semibold text-slate-900">
              Interactive SHA-256 + ML-DSA-65 Demonstration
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
