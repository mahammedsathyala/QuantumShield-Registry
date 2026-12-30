import React, { useEffect, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { CheckCircle2, FileJson, QrCode, Search, ShieldAlert, ShieldCheck, Upload, XCircle } from "lucide-react";
import { HashDisplay } from "../components/HashDisplay";
import { StatusBadge } from "../components/StatusBadge";
import { TabHeroBanner } from "../components/TabHeroBanner";
import { VerifiedLandDetailsCard } from "../components/VerifiedLandDetailsCard";
import { api } from "../services/api";
import type {
  LandRecord,
  OfflineProofReport,
  TamperSimulationReport,
  VerificationReport,
} from "../types/registry";
import { formatDateTime } from "../utils/format";

const TAMPER_FIELDS = [
  { key: "land_area", label: "Land Area" },
  { key: "owner_full_name", label: "Owner Full Name" },
  { key: "survey_number", label: "Survey Number" },
  { key: "district", label: "District" },
  { key: "document_reference_number", label: "Document Reference Number" },
  { key: "land_classification", label: "Land Classification" },
];

export const VerificationPage: React.FC = () => {
  const [searchParams] = useSearchParams();
  const initialId = searchParams.get("id") || "";

  const [registryId, setRegistryId] = useState(initialId);
  const [verifyTab, setVerifyTab] = useState<"code" | "qr">("code");
  const [qrPreviewUrl, setQrPreviewUrl] = useState<string | null>(null);
  const [qrDecodedText, setQrDecodedText] = useState<string | null>(null);
  const [recentRecords, setRecentRecords] = useState<LandRecord[]>([]);
  const [verifying, setVerifying] = useState(false);
  const [report, setReport] = useState<VerificationReport | null>(null);
  const [error, setError] = useState<string | null>(null);

  // Tamper sandbox state
  const [tamperField, setTamperField] = useState("land_area");
  const [tamperValue, setTamperValue] = useState("99999");
  const [corruptSig, setCorruptSig] = useState(false);
  const [simulating, setSimulating] = useState(false);
  const [simReport, setSimReport] = useState<TamperSimulationReport | null>(null);

  // Offline proof bundle verifier
  const [proofJson, setProofJson] = useState("");
  const [proofReport, setProofReport] = useState<OfflineProofReport | null>(null);
  const [proofError, setProofError] = useState<string | null>(null);
  const [verifyingProof, setVerifyingProof] = useState(false);

  useEffect(() => {
    api
      .listRecords({ per_page: 20 })
      .then((res) => setRecentRecords(res.records))
      .catch(() => {});
  }, []);

  const runVerify = async (idToCheck: string) => {
    const trimmed = idToCheck.trim();
    if (!trimmed) return;
    setVerifying(true);
    setError(null);
    setReport(null);
    setSimReport(null);
    setQrDecodedText(null);
    try {
      const res = await api.verifyRecord(trimmed, "API");
      setReport(res);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Verification request failed.");
    } finally {
      setVerifying(false);
    }
  };

  const handleQrImageUpload = async (file: File | undefined) => {
    if (!file) return;
    if (qrPreviewUrl) URL.revokeObjectURL(qrPreviewUrl);
    setQrPreviewUrl(URL.createObjectURL(file));
    setQrDecodedText(null);
    setError(null);
    setReport(null);
    setSimReport(null);
    setVerifying(true);
    try {
      const res = await api.verifyQrUpload(file);
      setQrDecodedText(res.decoded_qr_text || null);
      if (res.registry_id) setRegistryId(res.registry_id);
      setReport(res);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not decode uploaded QR code image.");
    } finally {
      setVerifying(false);
    }
  };

  useEffect(() => {
    if (initialId) {
      runVerify(initialId);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [initialId]);

  const handleTamperSimulation = async (e: React.FormEvent) => {
    e.preventDefault();
    const targetId = report?.registry_id || registryId.trim();
    if (!targetId) return;
    setSimulating(true);
    setError(null);
    try {
      const res = await api.simulateTamper(targetId, {
        field: tamperField,
        tampered_value: tamperValue,
        corrupt_signature: corruptSig,
      });
      setSimReport(res);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Tamper simulation failed.");
    } finally {
      setSimulating(false);
    }
  };

  return (
    <div className="space-y-6 max-w-5xl">
      <TabHeroBanner
        eyebrow="Integrity Engine & Tamper Sandbox"
        title="Record Integrity Verification"
        description="Recomputes the canonical SHA-256 hash directly from the live database record and verifies the ML-DSA-65 (FIPS 204) signature using the externally pinned public key."
        imageSrc="/images/tabs/tab-verification.jpg"
        imageAlt="Cryptographic document laser verification scan illustration"
        badge="Offline Proof Ready"
      />

      {/* Verification Mode Tabs: Enter Unique Code vs Upload QR Code */}
      <div className="panel overflow-hidden">
        <div
          role="tablist"
          aria-label="Verification method"
          className="grid grid-cols-2 border-b border-slate-200 bg-slate-50"
        >
          <button
            type="button"
            role="tab"
            aria-selected={verifyTab === "code"}
            onClick={() => {
              setVerifyTab("code");
              setError(null);
            }}
            className={`flex items-center justify-center gap-2 py-3.5 px-4 text-sm font-semibold border-b-2 transition-colors ${
              verifyTab === "code"
                ? "border-blue-600 bg-white text-blue-700"
                : "border-transparent text-slate-600 hover:text-slate-900"
            }`}
          >
            <Search className="h-4 w-4" />
            Enter Unique Code
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={verifyTab === "qr"}
            onClick={() => {
              setVerifyTab("qr");
              setError(null);
            }}
            className={`flex items-center justify-center gap-2 py-3.5 px-4 text-sm font-semibold border-b-2 transition-colors ${
              verifyTab === "qr"
                ? "border-blue-600 bg-white text-blue-700"
                : "border-transparent text-slate-600 hover:text-slate-900"
            }`}
          >
            <QrCode className="h-4 w-4" />
            Upload QR Code
          </button>
        </div>

        <div className="p-5 space-y-4">
          {verifyTab === "code" ? (
            <>
              <form
                onSubmit={(e) => {
                  e.preventDefault();
                  runVerify(registryId);
                }}
                className="flex flex-col sm:flex-row gap-3"
              >
                <div className="relative flex-1">
                  <Search className="h-4 w-4 text-slate-400 absolute left-3 top-2.5" />
                  <input
                    type="text"
                    className="form-input pl-9 font-mono"
                    placeholder="Enter Unique Registry ID (e.g., QS-2026-06E9DB32)"
                    value={registryId}
                    onChange={(e) => setRegistryId(e.target.value)}
                  />
                </div>
                <button
                  type="submit"
                  disabled={verifying || !registryId.trim()}
                  className="btn-primary"
                >
                  <ShieldCheck className="h-4 w-4" />
                  {verifying ? "Verifying..." : "Verify Record"}
                </button>
              </form>

              {recentRecords.length > 0 && (
                <div className="flex flex-wrap items-center gap-2 text-xs">
                  <span className="text-slate-500 font-medium">Quick select:</span>
                  {recentRecords.slice(0, 6).map((r) => (
                    <button
                      key={r.registry_id}
                      type="button"
                      onClick={() => {
                        setRegistryId(r.registry_id);
                        runVerify(r.registry_id);
                      }}
                      className="font-mono rounded border border-slate-200 bg-slate-50 px-2 py-0.5 text-slate-700 hover:border-blue-400 hover:text-blue-700 transition-colors"
                    >
                      {r.registry_id}
                    </button>
                  ))}
                </div>
              )}
            </>
          ) : (
            <div className="space-y-4">
              <label
                onDragOver={(e) => e.preventDefault()}
                onDrop={(e) => {
                  e.preventDefault();
                  handleQrImageUpload(e.dataTransfer.files?.[0]);
                }}
                className="flex flex-col items-center justify-center gap-3 rounded-xl border-2 border-dashed border-blue-300 bg-blue-50/40 px-6 py-8 text-center cursor-pointer hover:bg-blue-50 transition-colors"
              >
                <div className="h-12 w-12 rounded-full bg-white border border-blue-200 flex items-center justify-center text-blue-600 shadow-sm">
                  <Upload className="h-6 w-6" />
                </div>
                <div className="space-y-1">
                  <p className="text-sm font-semibold text-slate-900">
                    {verifying
                      ? "Decoding QR & verifying ML-DSA-65 signature..."
                      : "Click to upload QR code image or drag & drop"}
                  </p>
                  <p className="text-xs text-slate-500">
                    Supports PNG, JPG, JPEG, WEBP, BMP (max 5 MB) — zero personal data stored in QR.
                  </p>
                </div>
                <input
                  type="file"
                  accept="image/png,image/jpeg,image/webp,image/bmp"
                  className="hidden"
                  disabled={verifying}
                  onChange={(e) => {
                    handleQrImageUpload(e.target.files?.[0]);
                    e.target.value = "";
                  }}
                />
              </label>

              {qrPreviewUrl && (
                <div className="flex flex-col sm:flex-row items-center gap-4 rounded-lg border border-slate-200 bg-slate-50 p-3.5 text-xs">
                  <img
                    src={qrPreviewUrl}
                    alt="Uploaded QR code preview"
                    className="h-20 w-20 rounded border border-slate-200 bg-white object-contain p-1 shrink-0"
                  />
                  <div className="space-y-1 min-w-0 flex-1 text-center sm:text-left">
                    <p className="font-semibold text-slate-800">Uploaded QR Preview</p>
                    {qrDecodedText ? (
                      <p className="font-mono text-[11px] text-emerald-700 break-all">
                        Decoded: {qrDecodedText}
                      </p>
                    ) : (
                      <p className="text-slate-500">
                        {verifying ? "Reading QR payload..." : "Upload a clear QR image to decode."}
                      </p>
                    )}
                  </div>
                </div>
              )}
            </div>
          )}
        </div>
      </div>

      {error && (
        <div className="rounded-md border border-red-200 bg-red-50 p-4 text-sm text-red-700">
          {error}
        </div>
      )}

      {/* Verification Report */}
      {report && (
        <div
          className={`panel overflow-hidden border-2 ${
            report.final_status === "VALID"
              ? "border-emerald-300"
              : report.final_status === "NOT_FOUND"
              ? "border-slate-300"
              : "border-red-300"
          }`}
        >
          <div
            className={`px-5 py-4 flex flex-wrap items-center justify-between gap-3 border-b ${
              report.final_status === "VALID"
                ? "bg-emerald-50 border-emerald-200"
                : report.final_status === "NOT_FOUND"
                ? "bg-slate-100 border-slate-200"
                : "bg-red-50 border-red-200"
            }`}
          >
            <div className="flex items-center gap-3">
              {report.final_status === "VALID" ? (
                <CheckCircle2 className="h-6 w-6 text-emerald-600" />
              ) : (
                <XCircle
                  className={`h-6 w-6 ${
                    report.final_status === "NOT_FOUND" ? "text-slate-500" : "text-red-600"
                  }`}
                />
              )}
              <div>
                <p className="text-base font-bold text-slate-900">
                  Verification Result: {report.final_status}
                </p>
                <p className="text-xs text-slate-600 font-mono">{report.registry_id}</p>
              </div>
            </div>
            <StatusBadge status={report.final_status} size="md" />
          </div>

          <div className="panel-body space-y-4 text-sm">
            {report.is_superseded && (
              <div className="rounded-md bg-amber-50 border border-amber-200 p-3 text-xs text-amber-900">
                <strong>Superseded Version (VALID_SUPERSEDED):</strong> Version v{report.version}{" "}
                is authentic, but a newer version (v{report.latest_version}) exists.
              </div>
            )}

            <VerifiedLandDetailsCard report={report} showRecordLink />

            {report.failure_reason && (
              <div className="rounded-md bg-red-50 border border-red-200 p-3 text-xs text-red-800">
                <strong>Failure Details:</strong> {report.failure_reason}
              </div>
            )}

            {report.key_status_notice && (
              <div className="rounded-md bg-amber-50 border border-amber-200 p-3 text-xs text-amber-800">
                <strong>Key Lifecycle Notice:</strong> {report.key_status_notice}
              </div>
            )}

            <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
              <div className="p-3.5 rounded-md bg-slate-50 border border-slate-200 space-y-1">
                <p className="text-xs uppercase font-semibold text-slate-500">Original Stored Hash</p>
                <HashDisplay value={report.original_hash} full />
              </div>
              <div className="p-3.5 rounded-md bg-slate-50 border border-slate-200 space-y-1">
                <p className="text-xs uppercase font-semibold text-slate-500">
                  Calculated Live Hash (SHA-256)
                </p>
                <HashDisplay value={report.calculated_hash} full />
              </div>
            </div>

            <div className="grid grid-cols-2 md:grid-cols-4 gap-3 text-xs">
              <div className="p-3 rounded border border-slate-200">
                <p className="text-slate-500">Hash Comparison</p>
                <p
                  className={`mt-1 font-bold ${
                    report.hash_match ? "text-emerald-700" : "text-red-700"
                  }`}
                >
                  {report.hash_comparison_result}
                </p>
              </div>
              <div className="p-3 rounded border border-slate-200">
                <p className="text-slate-500">ML-DSA-65 Signature</p>
                <p
                  className={`mt-1 font-bold ${
                    report.signature_valid ? "text-emerald-700" : "text-red-700"
                  }`}
                >
                  {report.signature_verification_result}
                </p>
              </div>
              <div className="p-3 rounded border border-slate-200">
                <p className="text-slate-500">Algorithm</p>
                <p className="mt-1 font-semibold text-slate-900 font-mono">
                  {report.signing_mode === "HYBRID"
                    ? `${report.classical_algorithm || "Ed25519"} + ${report.algorithm}`
                    : `${report.algorithm} (${report.standard})`}
                </p>
                {report.signing_mode === "HYBRID" && (
                  <p
                    className={`mt-0.5 text-[11px] font-semibold ${
                      report.classical_signature_valid ? "text-emerald-700" : "text-red-700"
                    }`}
                  >
                    Ed25519: {report.classical_signature_valid ? "VALID" : "INVALID"}
                  </p>
                )}
              </div>
              <div className="p-3 rounded border border-slate-200">
                <p className="text-slate-500">Verified At</p>
                <p className="mt-1 font-medium text-slate-800">
                  {formatDateTime(report.verified_at)}
                </p>
              </div>
            </div>

            {report.legal_disclaimer && (
              <p className="text-[11px] text-slate-500 pt-2 border-t border-slate-100">
                {report.legal_disclaimer}
              </p>
            )}
          </div>
        </div>
      )}

      {/* Controlled Tamper Detection Sandbox */}
      {report && report.final_status !== "NOT_FOUND" && (
        <div className="panel border-amber-200">
          <div className="panel-header bg-amber-50/70 border-amber-200">
            <div className="flex items-center gap-2 text-amber-900">
              <ShieldAlert className="h-4 w-4 text-amber-700" />
              <div>
                <h3 className="text-sm font-semibold">
                  Controlled Tamper-Detection Sandbox (Read-Only Simulation)
                </h3>
                <p className="text-xs text-amber-800">
                  Demonstrates unauthorized modification detection WITHOUT altering the stored
                  database record. Events are logged in the audit trail.
                </p>
              </div>
            </div>
          </div>
          <form onSubmit={handleTamperSimulation} className="panel-body space-y-4">
            <div className="grid grid-cols-1 md:grid-cols-3 gap-4 items-end">
              <div>
                <label className="form-label">Target Field</label>
                <select
                  className="form-input"
                  disabled={corruptSig}
                  value={tamperField}
                  onChange={(e) => setTamperField(e.target.value)}
                >
                  {TAMPER_FIELDS.map((f) => (
                    <option key={f.key} value={f.key}>
                      {f.label}
                    </option>
                  ))}
                </select>
              </div>
              <div>
                <label className="form-label">Injected Altered Value</label>
                <input
                  type="text"
                  className="form-input"
                  disabled={corruptSig}
                  value={tamperValue}
                  onChange={(e) => setTamperValue(e.target.value)}
                />
              </div>
              <button type="submit" disabled={simulating} className="btn-danger">
                <ShieldAlert className="h-4 w-4" />
                {simulating ? "Testing Tamper..." : "Simulate Unauthorized Edit"}
              </button>
            </div>
            <label className="inline-flex items-center gap-2 text-xs text-slate-700 cursor-pointer">
              <input
                type="checkbox"
                checked={corruptSig}
                onChange={(e) => setCorruptSig(e.target.checked)}
                className="rounded border-slate-300"
              />
              Instead, flip bits in byte 16 of the ML-DSA-65 signature (leave record data untouched)
            </label>

            {simReport && (
              <div className="rounded-md border border-red-200 bg-red-50 p-4 space-y-3 text-xs">
                <div className="flex items-center justify-between">
                  <p className="font-bold text-red-900 text-sm">
                    Tamper Simulation Verdict: {simReport.final_status}
                  </p>
                  <span className="rounded bg-white border border-slate-200 px-2 py-0.5 text-slate-700 font-medium">
                    DB Record Altered: {simReport.database_record_altered ? "YES" : "NO (Sandbox)"}
                  </span>
                </div>
                <p className="text-red-800">{simReport.failure_reason}</p>
                <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
                  <div>
                    <p className="text-slate-600 font-semibold mb-1">Original Hash</p>
                    <HashDisplay value={simReport.original_hash} full />
                  </div>
                  <div>
                    <p className="text-slate-600 font-semibold mb-1">Tampered Payload Hash</p>
                    <HashDisplay value={simReport.calculated_hash} full />
                  </div>
                </div>
                <div className="flex flex-wrap gap-6 pt-1 font-semibold">
                  <span>
                    Hash Comparison:{" "}
                    <span className={simReport.hash_match ? "text-emerald-700" : "text-red-700"}>
                      {simReport.hash_comparison_result}
                    </span>
                  </span>
                  <span>
                    ML-DSA-65 Signature:{" "}
                    <span
                      className={simReport.signature_valid ? "text-emerald-700" : "text-red-700"}
                    >
                      {simReport.signature_verification_result}
                    </span>
                  </span>
                </div>
              </div>
            )}
          </form>
        </div>
      )}

      {/* Offline Stateless Proof Bundle Verifier */}
      <div className="panel">
        <div className="panel-header">
          <div className="flex items-center gap-2">
            <FileJson className="h-4 w-4 text-blue-600" />
            <div>
              <h3 className="text-sm font-semibold text-slate-900">
                Offline Portable Proof Bundle Verifier (Stateless)
              </h3>
              <p className="text-xs text-slate-500">
                Upload or paste an exported <code>-proof.json</code> bundle to verify SHA-256 +
                ML-DSA-65 (and Ed25519 if hybrid) without querying database records.
              </p>
            </div>
          </div>
        </div>
        <div className="panel-body space-y-3">
          <input
            type="file"
            accept=".json,application/json"
            className="text-xs text-slate-600 file:mr-3 file:rounded file:border file:border-slate-300 file:bg-slate-50 file:px-3 file:py-1.5 file:text-xs file:font-medium hover:file:bg-slate-100"
            onChange={(e) => {
              const file = e.target.files?.[0];
              if (!file) return;
              file.text().then((txt) => setProofJson(txt));
            }}
          />
          <textarea
            rows={4}
            className="form-input font-mono text-xs"
            placeholder='Paste exported JSON proof bundle here...'
            value={proofJson}
            onChange={(e) => setProofJson(e.target.value)}
          />
          <button
            type="button"
            disabled={!proofJson.trim() || verifyingProof}
            onClick={async () => {
              setProofError(null);
              setProofReport(null);
              setVerifyingProof(true);
              try {
                const parsed = JSON.parse(proofJson);
                const res = await api.verifyOfflineProof(parsed);
                setProofReport(res);
              } catch (err) {
                setProofError(
                  err instanceof SyntaxError
                    ? "Invalid JSON format. Upload or paste an exported proof JSON file."
                    : err instanceof Error
                    ? err.message
                    : "Offline verification failed."
                );
              } finally {
                setVerifyingProof(false);
              }
            }}
            className="btn-secondary text-xs"
          >
            <ShieldCheck className="h-3.5 w-3.5" />
            {verifyingProof ? "Verifying Bundle..." : "Verify Proof Bundle Offline"}
          </button>
          {proofError && <p className="text-xs text-red-600">{proofError}</p>}
          {proofReport && (
            <div
              className={`rounded-md border p-4 text-xs space-y-1.5 ${
                proofReport.valid
                  ? "bg-emerald-50 border-emerald-200 text-emerald-900"
                  : "bg-red-50 border-red-200 text-red-900"
              }`}
            >
              <p className="font-bold text-sm">Verdict: {proofReport.verdict}</p>
              {proofReport.error && <p>{proofReport.error}</p>}
              {proofReport.registry_id && (
                <p className="font-mono">
                  Record: {proofReport.registry_id} (v{proofReport.version}) • Mode:{" "}
                  {proofReport.signing_mode}
                </p>
              )}
              <p>
                Hash Match: <strong>{String(proofReport.hash_match)}</strong> • ML-DSA-65:{" "}
                <strong>{String(proofReport.pqc_signature_valid)}</strong>
                {proofReport.classical_signature_valid !== null &&
                  proofReport.classical_signature_valid !== undefined && (
                    <>
                      {" "}
                      • Ed25519: <strong>{String(proofReport.classical_signature_valid)}</strong>
                    </>
                  )}
              </p>
            </div>
          )}
        </div>
      </div>
    </div>
  );
};
