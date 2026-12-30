import React from "react";
import { Link } from "react-router-dom";
import {
  Calendar,
  ExternalLink,
  FileText,
  Landmark,
  MapPin,
  Maximize2,
  Printer,
  ShieldCheck,
  User,
} from "lucide-react";
import type { VerificationReport } from "../types/registry";

interface VerifiedLandDetailsCardProps {
  report: VerificationReport;
  showRecordLink?: boolean;
}

export const VerifiedLandDetailsCard: React.FC<VerifiedLandDetailsCardProps> = ({
  report,
  showRecordLink = false,
}) => {
  if (report.final_status !== "VALID") return null;

  const rec = report.record;
  const pub = report.public_summary;
  if (!rec && !pub) return null;

  const isMasked = !rec && Boolean(pub);
  const ownerDisplay = rec ? rec.owner_full_name : pub?.masked_owner_name || "—";
  const guardianDisplay = rec?.guardian_name;
  const state = rec?.state || pub?.state || "—";
  const district = rec?.district || pub?.district || "—";
  const mandal = rec?.mandal || pub?.mandal || "—";
  const village = rec?.village || pub?.village || "—";
  const survey = rec?.survey_number || pub?.survey_number || "—";
  const subdivision = rec?.subdivision_no || pub?.subdivision_no || "";
  const plot = rec?.plot_number || pub?.plot_number || "—";
  const area = rec?.land_area || pub?.land_area || "—";
  const unit = rec?.land_unit || pub?.land_unit || "";
  const classification = rec?.land_classification || pub?.land_classification || "—";
  const regDate = rec?.registration_date || pub?.registration_date || "—";
  const docRef = rec?.document_reference_number || pub?.document_reference_number || null;
  const verifiedVer = report.version ?? pub?.verified_version ?? rec?.current_version ?? 1;
  const latestVer = report.latest_version ?? pub?.current_version ?? rec?.current_version ?? 1;

  return (
    <div className="rounded-xl border border-emerald-200 bg-white overflow-hidden shadow-sm">
      {/* Header */}
      <div className="px-4 py-3 bg-[#071834] text-white flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2 min-w-0">
          <ShieldCheck className="h-4 w-4 text-emerald-400 shrink-0" />
          <p className="text-xs sm:text-sm font-bold truncate">Verified Land Record Details</p>
          <span className="rounded bg-white/10 px-2 py-0.5 font-mono text-[10px] text-cyan-200">
            v{verifiedVer}
            {report.is_superseded ? ` (Latest: v${latestVer})` : " • Current"}
          </span>
        </div>
        <span
          className={`inline-flex items-center rounded-full px-2.5 py-0.5 text-[10px] font-bold ${
            isMasked
              ? "bg-amber-400/20 text-amber-200 border border-amber-300/30"
              : "bg-emerald-400/20 text-emerald-200 border border-emerald-300/30"
          }`}
        >
          {isMasked ? "Public QR • Owner Masked" : "Full Record Details"}
        </span>
      </div>

      {/* Prominent Highlight Strip */}
      <div className="grid grid-cols-1 sm:grid-cols-3 divide-y sm:divide-y-0 sm:divide-x divide-emerald-100 bg-emerald-50/60 border-b border-emerald-100 text-xs">
        <div className="p-3.5 flex items-center gap-3">
          <div className="h-9 w-9 rounded-lg bg-white border border-emerald-200 text-emerald-700 flex items-center justify-center shrink-0">
            <User className="h-4 w-4" />
          </div>
          <div className="min-w-0">
            <p className="text-[10px] font-semibold uppercase tracking-wide text-slate-500">
              {isMasked ? "Owner (Privacy Masked)" : "Registered Owner"}
            </p>
            <p className="text-sm font-bold text-slate-900 truncate">{ownerDisplay}</p>
            {guardianDisplay && (
              <p className="text-[11px] text-slate-500 truncate">S/o, D/o: {guardianDisplay}</p>
            )}
          </div>
        </div>

        <div className="p-3.5 flex items-center gap-3">
          <div className="h-9 w-9 rounded-lg bg-white border border-emerald-200 text-blue-700 flex items-center justify-center shrink-0">
            <Maximize2 className="h-4 w-4" />
          </div>
          <div className="min-w-0">
            <p className="text-[10px] font-semibold uppercase tracking-wide text-slate-500">
              Total Land Extent
            </p>
            <p className="text-sm font-bold text-slate-900">
              {area} {unit}
            </p>
            <p className="text-[11px] text-slate-500 truncate">{classification}</p>
          </div>
        </div>

        <div className="p-3.5 flex items-center gap-3">
          <div className="h-9 w-9 rounded-lg bg-white border border-emerald-200 text-indigo-700 flex items-center justify-center shrink-0">
            <MapPin className="h-4 w-4" />
          </div>
          <div className="min-w-0">
            <p className="text-[10px] font-semibold uppercase tracking-wide text-slate-500">
              Location
            </p>
            <p className="text-sm font-bold text-slate-900 truncate">{village}</p>
            <p className="text-[11px] text-slate-500 truncate">
              {mandal}, {district}
            </p>
          </div>
        </div>
      </div>

      {/* Detailed Metadata Grid */}
      <div className="p-4 grid grid-cols-2 sm:grid-cols-3 gap-3 text-xs">
        <div className="rounded-lg border border-slate-200 bg-slate-50 p-2.5">
          <p className="text-[10px] font-semibold uppercase text-slate-500 flex items-center gap-1">
            <Landmark className="h-3 w-3" /> State / District
          </p>
          <p className="font-semibold text-slate-900 mt-0.5 truncate">
            {state} / {district}
          </p>
        </div>

        <div className="rounded-lg border border-slate-200 bg-slate-50 p-2.5">
          <p className="text-[10px] font-semibold uppercase text-slate-500">Survey / Subdiv</p>
          <p className="font-mono font-semibold text-slate-900 mt-0.5">
            {survey}
            {subdivision ? ` / ${subdivision}` : ""}
          </p>
        </div>

        <div className="rounded-lg border border-slate-200 bg-slate-50 p-2.5">
          <p className="text-[10px] font-semibold uppercase text-slate-500">Plot Number</p>
          <p className="font-mono font-semibold text-slate-900 mt-0.5">{plot}</p>
        </div>

        <div className="rounded-lg border border-slate-200 bg-slate-50 p-2.5">
          <p className="text-[10px] font-semibold uppercase text-slate-500 flex items-center gap-1">
            <Calendar className="h-3 w-3" /> Registration Date
          </p>
          <p className="font-mono font-semibold text-slate-900 mt-0.5">{regDate}</p>
        </div>

        {docRef && (
          <div className="rounded-lg border border-slate-200 bg-slate-50 p-2.5 col-span-2">
            <p className="text-[10px] font-semibold uppercase text-slate-500 flex items-center gap-1">
              <FileText className="h-3 w-3" /> Document Reference Number
            </p>
            <p className="font-mono font-semibold text-slate-900 mt-0.5 truncate">{docRef}</p>
          </div>
        )}
      </div>

      {/* Action Footer */}
      <div className="px-4 py-3 bg-slate-50 border-t border-slate-200 flex flex-wrap items-center justify-between gap-2 print:hidden">
        <p className="text-[11px] text-slate-500">
          {isMasked
            ? "Owner name is masked for public QR privacy. Sign in as authorized officer for full PII."
            : "Cryptographically matched against stored ML-DSA-65 signed payload."}
        </p>
        <div className="flex flex-wrap gap-2">
          <button
            type="button"
            onClick={() => window.print()}
            className="btn-secondary text-[11px] px-3 py-1.5"
          >
            <Printer className="h-3.5 w-3.5" />
            Print Slip
          </button>
          {showRecordLink && (
            <Link
              to={`/records/${report.registry_id}`}
              className="btn-primary text-[11px] px-3 py-1.5"
            >
              Full Record <ExternalLink className="h-3.5 w-3.5" />
            </Link>
          )}
        </div>
      </div>
    </div>
  );
};
