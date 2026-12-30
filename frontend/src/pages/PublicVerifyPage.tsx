import React, { useCallback, useEffect, useRef, useState } from "react";
import { Link, useParams, useSearchParams } from "react-router-dom";
import { CheckCircle2, ShieldCheck, XCircle } from "lucide-react";
import { ErrorAlert, LoadingState } from "../components/FeedbackStates";
import { HashDisplay } from "../components/HashDisplay";
import { StatusBadge } from "../components/StatusBadge";
import { api } from "../services/api";
import type { VerificationReport } from "../types/registry";
import { formatDateTime } from "../utils/format";

export const PublicVerifyPage: React.FC = () => {
  const { registryId = "" } = useParams();
  const [searchParams] = useSearchParams();
  const versionParam = searchParams.get("version");
  const versionNo = versionParam && Number(versionParam) > 0 ? Number(versionParam) : undefined;

  const [report, setReport] = useState<VerificationReport | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const verifiedRef = useRef<string | null>(null);

  const runVerify = useCallback(async (id: string, ver?: number) => {
    setLoading(true);
    setError(null);
    try {
      const res = await api.verifyRecord(id, "QR", ver);
      setReport(res);
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : "Unable to reach the verification service. Please try again."
      );
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    if (!registryId) {
      setLoading(false);
      setError("No Registry ID was supplied in the verification URL.");
      return;
    }
    const cacheKey = `${registryId}:${versionNo ?? "latest"}`;
    if (verifiedRef.current === cacheKey) return;
    verifiedRef.current = cacheKey;
    runVerify(registryId, versionNo);
  }, [registryId, versionNo, runVerify]);

  if (loading) {
    return (
      <div className="min-h-screen bg-slate-50 flex items-center justify-center p-6">
        <div className="w-full max-w-xl">
          <LoadingState label={`Verifying ${registryId} via ML-DSA-65...`} />
        </div>
      </div>
    );
  }

  return (
    <div className="min-h-screen bg-slate-50 py-10 px-4 flex flex-col items-center">
      <div className="w-full max-w-2xl space-y-5">
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-2.5">
            <div className="h-9 w-9 rounded-lg bg-navy-900 flex items-center justify-center text-white">
              <ShieldCheck className="h-5 w-5" />
            </div>
            <div>
              <p className="text-sm font-bold text-slate-900">QuantumShield Registry</p>
              <p className="text-[11px] text-slate-500">Public QR Verification Portal</p>
            </div>
          </div>
          <Link to="/dashboard" className="text-xs font-medium text-blue-600 hover:underline">
            Open Console
          </Link>
        </div>

        {error && (
          <ErrorAlert
            message={error}
            onRetry={() => {
              verifiedRef.current = null;
              runVerify(registryId, versionNo);
            }}
          />
        )}

        {!error && report && (
          <div
            className={`panel overflow-hidden border-2 ${
              report.final_status === "VALID" ? "border-emerald-300" : "border-red-300"
            }`}
          >
            <div
              className={`p-6 border-b flex items-center justify-between gap-4 ${
                report.final_status === "VALID"
                  ? "bg-emerald-50 border-emerald-200"
                  : "bg-red-50 border-red-200"
              }`}
            >
              <div className="flex items-center gap-3">
                {report.final_status === "VALID" ? (
                  <CheckCircle2 className="h-8 w-8 text-emerald-600" />
                ) : (
                  <XCircle className="h-8 w-8 text-red-600" />
                )}
                <div>
                  <h1 className="text-xl font-bold text-slate-900">{report.final_status}</h1>
                  <p className="text-xs font-mono text-slate-600">{report.registry_id}</p>
                </div>
              </div>
              <StatusBadge status={report.final_status} size="md" />
            </div>

            <div className="panel-body space-y-4 text-sm">
              {report.is_superseded && (
                <div className="rounded bg-amber-50 border border-amber-200 p-3 text-xs text-amber-900">
                  <strong>Superseded Version (VALID_SUPERSEDED):</strong> Version v{report.version}{" "}
                  is authentic, but a newer version (v{report.latest_version}) exists.{" "}
                  <Link
                    to={`/verify/${report.registry_id}`}
                    className="font-semibold underline text-blue-700"
                  >
                    View latest version
                  </Link>
                </div>
              )}

              {report.public_summary && (
                <div className="rounded bg-slate-50 border border-slate-200 p-3.5 text-xs grid grid-cols-2 gap-2">
                  <div>
                    <span className="text-slate-500">Owner (Masked):</span>{" "}
                    <strong className="font-mono">{report.public_summary.masked_owner_name}</strong>
                  </div>
                  <div>
                    <span className="text-slate-500">Location:</span>{" "}
                    <strong>
                      {report.public_summary.village}, {report.public_summary.district}
                    </strong>
                  </div>
                  <div>
                    <span className="text-slate-500">Survey No:</span>{" "}
                    <strong className="font-mono">{report.public_summary.survey_number}</strong>
                  </div>
                  <div>
                    <span className="text-slate-500">Area:</span>{" "}
                    <strong>
                      {report.public_summary.land_area} {report.public_summary.land_unit}
                    </strong>
                  </div>
                </div>
              )}

              {report.failure_reason && (
                <div className="rounded bg-red-50 border border-red-200 p-3 text-xs text-red-800">
                  {report.failure_reason}
                </div>
              )}

              <div className="grid grid-cols-2 gap-3 text-xs">
                <div className="p-3 rounded bg-slate-50 border border-slate-200">
                  <p className="text-slate-500">SHA-256 Hash Match</p>
                  <p className="font-bold mt-1">{report.hash_comparison_result}</p>
                </div>
                <div className="p-3 rounded bg-slate-50 border border-slate-200">
                  <p className="text-slate-500">ML-DSA-65 Signature</p>
                  <p className="font-bold mt-1">{report.signature_verification_result}</p>
                </div>
              </div>

              {report.original_hash && (
                <div className="space-y-2">
                  <div>
                    <p className="text-xs text-slate-500 font-semibold">Original Hash</p>
                    <HashDisplay value={report.original_hash} full />
                  </div>
                  <div>
                    <p className="text-xs text-slate-500 font-semibold">Calculated Hash</p>
                    <HashDisplay value={report.calculated_hash} full />
                  </div>
                </div>
              )}

              <p className="text-xs text-slate-500 pt-2 border-t border-slate-100">
                Verified at {formatDateTime(report.verified_at)} • Source: QR Scan •{" "}
                {report.algorithm} ({report.standard})
              </p>
              <p className="text-[11px] text-slate-500">
                Synthetic prototype notice: Cryptographic verification confirms record integrity
                since signing time only and does not represent legal title validation or government
                database endorsement.
              </p>
            </div>
          </div>
        )}
      </div>
    </div>
  );
};
