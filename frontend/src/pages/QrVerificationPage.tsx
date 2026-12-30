import React, { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { Download, ExternalLink, QrCode, ShieldCheck } from "lucide-react";
import { EmptyState, ErrorAlert, LoadingState } from "../components/FeedbackStates";
import { StatusBadge } from "../components/StatusBadge";
import { TabHeroBanner } from "../components/TabHeroBanner";
import { api } from "../services/api";
import type { LandRecord } from "../types/registry";

export const QrVerificationPage: React.FC = () => {
  const [records, setRecords] = useState<LandRecord[]>([]);
  const [selectedId, setSelectedId] = useState<string>("");
  const [qrUrl, setQrUrl] = useState<string>("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api
      .listRecords({ per_page: 50 })
      .then((res) => {
        setRecords(res.records);
        if (res.records.length > 0) {
          setSelectedId(res.records[0].registry_id);
        }
      })
      .catch((err) => setError(err instanceof Error ? err.message : "Failed to load records."))
      .finally(() => setLoading(false));
  }, []);

  useEffect(() => {
    if (!selectedId) return;
    api
      .getQrMeta(selectedId)
      .then((res) => setQrUrl(res.verification_url))
      .catch(() => setQrUrl(""));
  }, [selectedId]);

  if (loading) return <LoadingState label="Loading QR verification center..." />;
  if (error) return <ErrorAlert message={error} />;

  if (records.length === 0) {
    return (
      <EmptyState
        title="No Registered Records for QR Generation"
        description="Register a synthetic land record first to generate its public verification QR code."
        action={
          <Link to="/register" className="btn-primary text-xs">
            Register Land Record
          </Link>
        }
      />
    );
  }

  const selected = records.find((r) => r.registry_id === selectedId) || records[0];

  return (
    <div className="space-y-6 max-w-5xl">
      <TabHeroBanner
        eyebrow="Public Verification Portal • Privacy Masked"
        title="QR Code Verification Center"
        description="Each QR code encodes ONLY the public verification URL containing the Registry ID — never private signing keys or personal owner data."
        imageSrc="/images/tabs/tab-qr-verify.jpg"
        imageAlt="Smartphone scanning holographic QR code for instant land record verification"
        badge="Zero PII in QR"
      />

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <div className="panel lg:col-span-1 overflow-hidden">
          <div className="panel-header">
            <h3 className="text-sm font-semibold text-slate-900">Select Record</h3>
          </div>
          <div className="divide-y divide-slate-100 max-h-[420px] overflow-y-auto">
            {records.map((rec) => (
              <button
                key={rec.registry_id}
                type="button"
                onClick={() => setSelectedId(rec.registry_id)}
                className={`w-full px-4 py-3 text-left hover:bg-slate-50 transition-colors ${
                  rec.registry_id === selected.registry_id ? "bg-blue-50 border-l-2 border-blue-600" : ""
                }`}
              >
                <div className="flex items-center justify-between gap-2">
                  <span className="font-mono text-xs font-semibold text-blue-700">
                    {rec.registry_id}
                  </span>
                  <StatusBadge status={rec.verification_status} />
                </div>
                <p className="text-xs text-slate-600 mt-1 truncate">{rec.owner_full_name}</p>
              </button>
            ))}
          </div>
        </div>

        <div className="panel lg:col-span-2">
          <div className="panel-header">
            <div className="flex items-center gap-2">
              <QrCode className="h-4 w-4 text-blue-600" />
              <h3 className="text-sm font-semibold text-slate-900">
                Verification QR — <span className="font-mono">{selected.registry_id}</span>
              </h3>
            </div>
            <StatusBadge status={selected.verification_status} />
          </div>
          <div className="panel-body flex flex-col md:flex-row items-center gap-8">
            <div className="p-4 border border-slate-200 rounded-lg bg-white shadow-sm shrink-0">
              <img
                src={api.getQrImageUrl(selected.registry_id)}
                alt={`Verification QR code for ${selected.registry_id}`}
                className="h-52 w-52 object-contain"
              />
            </div>
            <div className="space-y-3 text-sm flex-1 min-w-0">
              <div>
                <p className="text-xs font-semibold uppercase text-slate-500">
                  Embedded Verification URL
                </p>
                <code className="block mt-1 font-mono text-xs bg-slate-100 border border-slate-200 rounded p-2 break-all text-slate-800">
                  {qrUrl || `${window.location.origin}/verify/${selected.registry_id}`}
                </code>
              </div>
              <div className="rounded-md bg-blue-50 border border-blue-200 p-3 text-xs text-blue-900 space-y-1">
                <p>
                  <strong>Privacy-by-design check:</strong>
                </p>
                <ul className="list-disc pl-4 space-y-0.5">
                  <li>Private key included: <strong>NO</strong></li>
                  <li>Owner personal details embedded: <strong>NO</strong></li>
                  <li>Action on scan: Opens public verification route and validates live DB record</li>
                </ul>
              </div>
              <div className="flex flex-wrap gap-2.5 pt-2">
                <Link to={`/verify/${selected.registry_id}`} className="btn-primary text-xs">
                  <ShieldCheck className="h-3.5 w-3.5" />
                  Simulate QR Scan
                </Link>
                <a
                  href={api.getQrImageUrl(selected.registry_id)}
                  download={`${selected.registry_id}-qr.png`}
                  className="btn-secondary text-xs"
                >
                  <Download className="h-3.5 w-3.5" />
                  Download PNG
                </a>
                <Link to={`/records/${selected.registry_id}`} className="btn-secondary text-xs">
                  <ExternalLink className="h-3.5 w-3.5" />
                  Record Details
                </Link>
              </div>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
};
