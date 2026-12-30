import React, { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { ArrowLeft, Download, FileJson, History, Printer, QrCode, ShieldCheck } from "lucide-react";
import { ErrorAlert, LoadingState } from "../components/FeedbackStates";
import { HashDisplay } from "../components/HashDisplay";
import { StatusBadge } from "../components/StatusBadge";
import { api } from "../services/api";
import { useGovAuth } from "../context/GovAuthContext";
import type { LandRecord, RecordVersion, VerificationLog } from "../types/registry";
import { downloadJsonFile, formatDateTime } from "../utils/format";

export const RecordDetailPage: React.FC = () => {
  const { user } = useGovAuth();
  const { registryId = "" } = useParams();
  const [record, setRecord] = useState<LandRecord | null>(null);
  const [versions, setVersions] = useState<RecordVersion[]>([]);
  const [verifications, setVerifications] = useState<VerificationLog[]>([]);
  const [qrUrl, setQrUrl] = useState<string>("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const load = async () => {
    setLoading(true);
    setError(null);
    try {
      const [recRes, histRes, qrRes] = await Promise.all([
        api.getRecord(registryId),
        api.getRecordHistory(registryId),
        api.getQrMeta(registryId),
      ]);
      setRecord(recRes.record);
      setVersions(histRes.versions);
      setVerifications(histRes.verifications);
      setQrUrl(qrRes.verification_url);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load record details.");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    if (registryId) load();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [registryId]);

  if (loading) return <LoadingState label="Loading record and cryptographic proofs..." />;
  if (error) return <ErrorAlert message={error} onRetry={load} />;
  if (!record) return null;

  const detailRows = [
    ["Owner Full Name", record.owner_full_name],
    ["Father / Guardian Name", record.guardian_name],
    ["District", record.district],
    ["Mandal", record.mandal],
    ["Village", record.village],
    ["Survey Number", record.survey_number],
    ["Plot Number", record.plot_number],
    ["Land Area", `${record.land_area} ${record.land_unit}`],
    ["Land Classification", record.land_classification],
    ["Registration Date", record.registration_date],
    ["Document Reference No.", record.document_reference_number],
    ["Current Version", `v${record.current_version}`],
  ];

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-3">
          <Link to="/records" className="btn-secondary px-2.5 py-1.5 text-xs">
            <ArrowLeft className="h-3.5 w-3.5" /> Back
          </Link>
          <div>
            <div className="flex items-center gap-2.5">
              <h2 className="text-lg font-bold font-mono text-slate-900">{record.registry_id}</h2>
              <StatusBadge status={record.verification_status} size="md" />
            </div>
            <p className="text-xs text-slate-500">
              Registered {formatDateTime(record.created_at)} •{" "}
              {record.is_demo_data ? "Synthetic Sample Record" : "Prototype Record"}
            </p>
          </div>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            onClick={async () => {
              const bundle = await api.exportProofBundle(record.registry_id);
              downloadJsonFile(bundle, `${record.registry_id}-proof.json`);
            }}
            className="btn-secondary text-xs"
          >
            <FileJson className="h-4 w-4" />
            Export Proof JSON
          </button>
          <button
            type="button"
            onClick={() => window.print()}
            className="btn-secondary text-xs print:hidden"
          >
            <Printer className="h-4 w-4" />
            Print Certificate
          </button>
          {user?.role === "VRO" && (
            <Link to={`/transfers?id=${record.registry_id}`} className="btn-secondary text-xs print:hidden">
              Transfer Ownership
            </Link>
          )}
          <Link to={`/verify?id=${record.registry_id}`} className="btn-primary text-xs print:hidden">
            <ShieldCheck className="h-4 w-4" />
            Run Live Verification
          </Link>
        </div>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        {/* Metadata */}
        <div className="panel lg:col-span-2">
          <div className="panel-header">
            <h3 className="text-sm font-semibold text-slate-900">Parcel & Ownership Record</h3>
            <span className="text-xs text-slate-500">Signed Status: {record.signature_status}</span>
          </div>
          <div className="panel-body">
            <dl className="grid grid-cols-1 sm:grid-cols-2 gap-x-6 gap-y-4 text-sm">
              {detailRows.map(([label, val]) => (
                <div key={label} className="border-b border-slate-100 pb-2">
                  <dt className="text-xs font-medium uppercase tracking-wide text-slate-500">
                    {label}
                  </dt>
                  <dd className="mt-0.5 font-medium text-slate-900">{val}</dd>
                </div>
              ))}
            </dl>
            {record.additional_notes && (
              <div className="mt-4 pt-3 border-t border-slate-100">
                <p className="text-xs font-medium uppercase tracking-wide text-slate-500">Notes</p>
                <p className="text-sm text-slate-700 mt-1">{record.additional_notes}</p>
              </div>
            )}
          </div>
        </div>

        {/* QR Code */}
        <div className="panel flex flex-col">
          <div className="panel-header">
            <div className="flex items-center gap-2">
              <QrCode className="h-4 w-4 text-blue-600" />
              <h3 className="text-sm font-semibold text-slate-900">Verification QR Code</h3>
            </div>
          </div>
          <div className="panel-body flex flex-col items-center text-center space-y-3 flex-1 justify-center">
            <div className="border border-slate-200 rounded-lg p-3 bg-white">
              <img
                src={api.getQrImageUrl(record.registry_id)}
                alt={`QR for ${record.registry_id}`}
                className="h-44 w-44 object-contain"
              />
            </div>
            <p className="text-[11px] font-mono text-slate-600 break-all">{qrUrl}</p>
            <p className="text-xs text-slate-500">
              Contains only the public verification URL — no private keys or personal data.
            </p>
            <a
              href={api.getQrImageUrl(record.registry_id)}
              download={`${record.registry_id}-qr.png`}
              className="btn-secondary text-xs w-full"
            >
              <Download className="h-3.5 w-3.5" /> Download QR PNG
            </a>
          </div>
        </div>
      </div>

      {/* Cryptographic Proof Details */}
      <div className="panel">
        <div className="panel-header">
          <h3 className="text-sm font-semibold text-slate-900">
            Cryptographic Integrity & ML-DSA-65 Signature
          </h3>
          <span className="font-mono text-xs text-blue-700 font-semibold">
            {record.signature?.algorithm || "ML-DSA-65"} ({record.signature?.standard || "FIPS 204"})
          </span>
        </div>
        <div className="panel-body space-y-4 text-sm">
          <div>
            <p className="text-xs font-medium uppercase text-slate-500 mb-1">
              Stored Canonical SHA-256 Digest
            </p>
            <HashDisplay value={record.sha256_hash} full />
          </div>
          {record.signature && (
            <div className="grid grid-cols-1 md:grid-cols-2 gap-4 text-xs">
              <div className="p-3 rounded-md bg-slate-50 border border-slate-200 space-y-1.5">
                <p>
                  <span className="text-slate-500">Public Key ID:</span>{" "}
                  <strong className="font-mono">{record.signature.public_key_id}</strong>
                  {record.signature.public_key_status && (
                    <span className="ml-2 rounded border border-slate-200 bg-white px-1.5 py-0.5 text-[10px] font-semibold text-slate-700">
                      {record.signature.public_key_status}
                    </span>
                  )}
                </p>
                <p>
                  <span className="text-slate-500">Signing Mode:</span>{" "}
                  <strong className="font-mono">
                    {record.signature.signing_mode === "HYBRID"
                      ? `HYBRID (${record.signature.classical_algorithm || "Ed25519"} + ${record.signature.algorithm})`
                      : record.signature.algorithm}
                  </strong>
                </p>
                <p>
                  <span className="text-slate-500">Context Label:</span>{" "}
                  <strong className="font-mono">{record.signature.context_label}</strong>
                </p>
                <p>
                  <span className="text-slate-500">Signature Size:</span>{" "}
                  <strong>{record.signature.signature_size_bytes} bytes</strong>
                </p>
                <p>
                  <span className="text-slate-500">Signed At:</span>{" "}
                  {formatDateTime(record.signature.signed_at)}
                </p>
              </div>
              <div className="p-3 rounded-md bg-slate-50 border border-slate-200 space-y-1.5">
                <p className="text-slate-500">Signature Preview (Base64)</p>
                <code className="block font-mono text-[11px] break-all text-slate-800">
                  {record.signature.signature_preview}
                </code>
              </div>
            </div>
          )}
          {record.canonical_payload && (
            <div>
              <p className="text-xs font-medium uppercase text-slate-500 mb-1">
                Canonical JSON Payload Signed
              </p>
              <pre className="rounded-md bg-navy-900 text-slate-100 p-3 text-xs font-mono overflow-x-auto">
                {record.canonical_payload}
              </pre>
            </div>
          )}
        </div>
      </div>

      {/* History */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <div className="panel">
          <div className="panel-header">
            <div className="flex items-center gap-2">
              <History className="h-4 w-4 text-slate-600" />
              <h3 className="text-sm font-semibold text-slate-900">Version History</h3>
            </div>
          </div>
          <div className="divide-y divide-slate-100 text-xs">
            {versions.map((v) => (
              <div key={v.version} className="px-5 py-3 space-y-1">
                <div className="flex items-center justify-between gap-2">
                  <span className="font-semibold text-slate-900">
                    Version v{v.version}{" "}
                    {v.version === record.current_version ? (
                      <span className="text-[10px] text-emerald-700 font-normal">(Current)</span>
                    ) : (
                      <span className="text-[10px] text-amber-700 font-normal">(Superseded)</span>
                    )}
                  </span>
                  <div className="flex items-center gap-3">
                    <Link
                      to={`/verify/${record.registry_id}?version=${v.version}`}
                      className="text-blue-600 hover:underline font-medium"
                    >
                      Verify v{v.version}
                    </Link>
                    <span className="text-slate-500">{formatDateTime(v.created_at)}</span>
                  </div>
                </div>
                <p className="text-slate-600">{v.change_summary}</p>
                <HashDisplay value={v.sha256_hash} />
              </div>
            ))}
          </div>
        </div>

        <div className="panel">
          <div className="panel-header">
            <h3 className="text-sm font-semibold text-slate-900">Verification History</h3>
          </div>
          {verifications.length === 0 ? (
            <p className="p-5 text-xs text-slate-500">
              No verification checks executed yet for this record.
            </p>
          ) : (
            <div className="divide-y divide-slate-100 text-xs">
              {verifications.map((vl) => (
                <div key={vl.id} className="px-5 py-3 flex items-center justify-between gap-3">
                  <div className="space-y-0.5">
                    <div className="flex items-center gap-2">
                      <StatusBadge status={vl.final_status} />
                      <span className="font-mono text-[10px] text-slate-500">{vl.source}</span>
                    </div>
                    {vl.failure_reason && (
                      <p className="text-red-600 max-w-sm">{vl.failure_reason}</p>
                    )}
                  </div>
                  <span className="text-slate-500 whitespace-nowrap">
                    {formatDateTime(vl.verified_at)}
                  </span>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>
    </div>
  );
};
