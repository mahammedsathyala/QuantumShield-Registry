import React, { useState } from "react";
import { Link } from "react-router-dom";
import {
  AlertTriangle,
  CheckCircle2,
  Clock,
  Download,
  ExternalLink,
  FilePlus2,
  FileText,
  History,
  ShieldCheck,
  Sparkles,
  Upload,
  X,
  XCircle,
} from "lucide-react";
import { govApi, type GovProperty, type GovUser } from "../services/govApi";
import { formatDateTime, truncateHash } from "../utils/format";

export const STATUS_META: Record<
  string,
  { label: string; className: string; icon: React.ReactNode }
> = {
  DRAFT_VRO: {
    label: "VRO Draft",
    className: "bg-slate-100 text-slate-700 border-slate-300",
    icon: <Clock className="h-3 w-3" />,
  },
  SUBMITTED_TO_MRO: {
    label: "Pending MRO",
    className: "bg-blue-50 text-blue-700 border-blue-200",
    icon: <Clock className="h-3 w-3" />,
  },
  MRO_VERIFIED: {
    label: "Pending District",
    className: "bg-indigo-50 text-indigo-700 border-indigo-200",
    icon: <ShieldCheck className="h-3 w-3" />,
  },
  ADDITIONAL_INFO_REQUESTED: {
    label: "Info Requested",
    className: "bg-amber-50 text-amber-800 border-amber-300",
    icon: <AlertTriangle className="h-3 w-3" />,
  },
  APPROVED_DISTRICT: {
    label: "Approved (District)",
    className: "bg-emerald-50 text-emerald-700 border-emerald-200",
    icon: <CheckCircle2 className="h-3 w-3" />,
  },
  REJECTED_DISTRICT: {
    label: "Rejected (District)",
    className: "bg-red-50 text-red-700 border-red-200",
    icon: <XCircle className="h-3 w-3" />,
  },
};

export const GovStatusBadge: React.FC<{ status: string; duplicate?: boolean }> = ({
  status,
  duplicate = false,
}) => {
  const meta = STATUS_META[status] || {
    label: status,
    className: "bg-slate-100 text-slate-700 border-slate-200",
    icon: <Clock className="h-3 w-3" />,
  };
  return (
    <div className="inline-flex flex-wrap items-center gap-1.5">
      <span
        className={`inline-flex items-center gap-1 rounded-full border px-2.5 py-0.5 text-[11px] font-semibold whitespace-nowrap ${meta.className}`}
      >
        {meta.icon}
        {meta.label}
      </span>
      {duplicate && (
        <span className="inline-flex items-center gap-1 rounded-full border border-red-300 bg-red-100 px-2 py-0.5 text-[10px] font-bold text-red-800 whitespace-nowrap">
          <AlertTriangle className="h-3 w-3" />
          Duplicate Suspect
        </span>
      )}
    </div>
  );
};

interface GovPropertyFormProps {
  user: GovUser;
  onCreated: (prop: GovProperty) => void;
  title?: string;
}

const LAND_UNITS = ["Sq. Yards", "Sq. Feet", "Sq. Meters", "Acres", "Hectares", "Guntas", "Cents"];
const LAND_CLASSES = [
  "Residential",
  "Agricultural",
  "Commercial",
  "Industrial",
  "Government / Public",
  "Mixed Use",
];

export const GovPropertyForm: React.FC<GovPropertyFormProps> = ({
  user,
  onCreated,
  title = "Register New Property / Land Application",
}) => {
  const jur = user.jurisdictions[0];
  const [form, setForm] = useState({
    state: jur?.state || "Telangana",
    district: jur?.district || "Hyderabad",
    mandal: jur?.mandal || "",
    village: jur?.village || "",
    survey_number: "",
    subdivision_no: "",
    plot_number: "",
    land_area: "",
    land_unit: "Sq. Yards",
    land_classification: "Residential",
    owner_full_name: "",
    guardian_name: "",
    document_reference_number: "",
    registration_date: new Date().toISOString().slice(0, 10),
    notes: "",
  });
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [success, setSuccess] = useState<string | null>(null);

  const lockVillage = user.role === "VRO";
  const lockMandal = user.role === "VRO" || user.role === "MRO";

  const handleSampleFill = () => {
    const suffix = Math.floor(100 + Math.random() * 899);
    setForm((prev) => ({
      ...prev,
      village: lockVillage ? jur?.village || prev.village : prev.village || "Gachibowli",
      survey_number: `${suffix}/A`,
      subdivision_no: "1",
      plot_number: `P-${suffix % 99}`,
      land_area: "360",
      land_unit: "Sq. Yards",
      land_classification: "Residential",
      owner_full_name: "Sample Citizen Rao",
      guardian_name: "Sample Guardian Rao",
      document_reference_number: `SAMPLE-DOC-2026-${suffix}`,
      notes: "Synthetic property application created for role workflow review.",
    }));
    setError(null);
    setSuccess(null);
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setSuccess(null);
    setSubmitting(true);
    try {
      const res = await govApi.createProperty(form);
      setSuccess(
        `Created ${res.property.application_id} (${res.property.workflow_status})${
          res.property.is_duplicate_suspect ? " — flagged as duplicate suspect!" : ""
        }`
      );
      onCreated(res.property);
      setForm((prev) => ({
        ...prev,
        survey_number: "",
        subdivision_no: "",
        plot_number: "",
        land_area: "",
        owner_full_name: "",
        guardian_name: "",
        document_reference_number: "",
        notes: "",
      }));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to create property record.");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="panel">
      <div className="panel-header flex-wrap">
        <div className="flex items-center gap-2">
          <FilePlus2 className="h-4 w-4 text-blue-600" />
          <h2 className="text-sm font-bold text-slate-900">{title}</h2>
        </div>
        <button
          type="button"
          onClick={handleSampleFill}
          className="btn-secondary text-xs px-3 py-1.5"
        >
          <Sparkles className="h-3.5 w-3.5 text-blue-600" />
          Fill Sample Data
        </button>
      </div>
      <form onSubmit={handleSubmit} className="panel-body space-y-4">
        {error && (
          <div className="rounded-lg border border-red-200 bg-red-50 px-3.5 py-2.5 text-xs text-red-700">
            {error}
          </div>
        )}
        {success && (
          <div className="rounded-lg border border-emerald-200 bg-emerald-50 px-3.5 py-2.5 text-xs text-emerald-800">
            {success}
          </div>
        )}

        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3.5">
          <div>
            <label className="form-label">State</label>
            <input className="form-input bg-slate-50" value={form.state} readOnly />
          </div>
          <div>
            <label className="form-label">District</label>
            <input
              className="form-input bg-slate-50"
              value={form.district}
              readOnly={lockMandal}
              onChange={(e) => setForm({ ...form, district: e.target.value })}
              required
            />
          </div>
          <div>
            <label className="form-label">Mandal</label>
            <input
              className={`form-input ${lockMandal ? "bg-slate-50" : ""}`}
              value={form.mandal}
              readOnly={lockMandal}
              onChange={(e) => setForm({ ...form, mandal: e.target.value })}
              required
            />
          </div>
          <div>
            <label className="form-label">Village</label>
            <input
              className={`form-input ${lockVillage ? "bg-slate-50" : ""}`}
              value={form.village}
              readOnly={lockVillage}
              placeholder="e.g., Gachibowli"
              onChange={(e) => setForm({ ...form, village: e.target.value })}
              required
            />
          </div>

          <div>
            <label className="form-label">Survey Number</label>
            <input
              className="form-input font-mono"
              placeholder="e.g., 325/A"
              value={form.survey_number}
              onChange={(e) => setForm({ ...form, survey_number: e.target.value })}
              required
            />
          </div>
          <div>
            <label className="form-label">Subdivision No.</label>
            <input
              className="form-input font-mono"
              placeholder="Optional"
              value={form.subdivision_no}
              onChange={(e) => setForm({ ...form, subdivision_no: e.target.value })}
            />
          </div>
          <div>
            <label className="form-label">Plot Number</label>
            <input
              className="form-input font-mono"
              placeholder="e.g., P-18"
              value={form.plot_number}
              onChange={(e) => setForm({ ...form, plot_number: e.target.value })}
              required
            />
          </div>
          <div>
            <label className="form-label">Registration Date</label>
            <input
              type="date"
              className="form-input"
              value={form.registration_date}
              onChange={(e) => setForm({ ...form, registration_date: e.target.value })}
              required
            />
          </div>

          <div>
            <label className="form-label">Land Area</label>
            <input
              type="number"
              step="0.01"
              min="0.01"
              className="form-input"
              placeholder="e.g., 320"
              value={form.land_area}
              onChange={(e) => setForm({ ...form, land_area: e.target.value })}
              required
            />
          </div>
          <div>
            <label className="form-label">Land Unit</label>
            <select
              className="form-input"
              value={form.land_unit}
              onChange={(e) => setForm({ ...form, land_unit: e.target.value })}
            >
              {LAND_UNITS.map((u) => (
                <option key={u} value={u}>
                  {u}
                </option>
              ))}
            </select>
          </div>
          <div>
            <label className="form-label">Classification</label>
            <select
              className="form-input"
              value={form.land_classification}
              onChange={(e) => setForm({ ...form, land_classification: e.target.value })}
            >
              {LAND_CLASSES.map((c) => (
                <option key={c} value={c}>
                  {c}
                </option>
              ))}
            </select>
          </div>
          <div>
            <label className="form-label">Doc Reference No.</label>
            <input
              className="form-input font-mono"
              placeholder="e.g., DOC-2026-009"
              value={form.document_reference_number}
              onChange={(e) => setForm({ ...form, document_reference_number: e.target.value })}
              required
            />
          </div>

          <div className="sm:col-span-2">
            <label className="form-label">Owner Full Name</label>
            <input
              className="form-input"
              placeholder="Full name as on title deed"
              value={form.owner_full_name}
              onChange={(e) => setForm({ ...form, owner_full_name: e.target.value })}
              required
            />
          </div>
          <div className="sm:col-span-2">
            <label className="form-label">Father / Guardian Name</label>
            <input
              className="form-input"
              placeholder="Guardian full name"
              value={form.guardian_name}
              onChange={(e) => setForm({ ...form, guardian_name: e.target.value })}
              required
            />
          </div>
        </div>

        <div>
          <label className="form-label">Remarks / Field Notes</label>
          <textarea
            rows={2}
            className="form-input"
            placeholder="Optional field verification notes..."
            value={form.notes}
            onChange={(e) => setForm({ ...form, notes: e.target.value })}
          />
        </div>

        <div className="flex items-center justify-between gap-3 pt-1">
          <p className="text-[11px] text-slate-500">
            Jurisdiction fields are strictly enforced on the backend API.
          </p>
          <button type="submit" disabled={submitting} className="btn-primary text-xs">
            <FilePlus2 className="h-3.5 w-3.5" />
            {submitting ? "Submitting..." : user.role === "VRO" ? "Save Village Draft" : "Submit to Mandal Queue"}
          </button>
        </div>
      </form>
    </div>
  );
};

interface GovPropertyDetailModalProps {
  property: GovProperty | null;
  user: GovUser;
  onClose: () => void;
  onUpdated: (updated: GovProperty) => void;
  actionSlot?: (prop: GovProperty, refresh: (p: GovProperty) => void) => React.ReactNode;
}

const API_BASE = import.meta.env.VITE_API_BASE_URL || "";

export const GovPropertyDetailModal: React.FC<GovPropertyDetailModalProps> = ({
  property,
  user,
  onClose,
  onUpdated,
  actionSlot,
}) => {
  const [uploading, setUploading] = useState(false);
  const [docType, setDocType] = useState("SUPPORTING_DEED");
  const [uploadMsg, setUploadMsg] = useState<string | null>(null);
  const [uploadErr, setUploadErr] = useState<string | null>(null);
  const [editing, setEditing] = useState(false);
  const [editNotes, setEditNotes] = useState(property?.notes || "");
  const [editOwner, setEditOwner] = useState(property?.owner_full_name || "");
  const [editSaving, setEditSaving] = useState(false);

  if (!property) return null;

  const canUpload =
    user.permissions.includes("document.upload") && property.workflow_status !== "APPROVED_DISTRICT";
  const canEdit =
    user.permissions.includes("property.update_own_scope") &&
    !["APPROVED_DISTRICT", "REJECTED_DISTRICT"].includes(property.workflow_status);

  const handleUpload = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    setUploading(true);
    setUploadMsg(null);
    setUploadErr(null);
    try {
      const res = await govApi.uploadDocument(property.id, file, docType);
      setUploadMsg(`Uploaded ${res.document.original_filename} (SHA-256 recorded).`);
      const detail = await govApi.getProperty(property.id);
      onUpdated(detail.property);
    } catch (err) {
      setUploadErr(err instanceof Error ? err.message : "Upload failed.");
    } finally {
      setUploading(false);
      e.target.value = "";
    }
  };

  const handleSaveEdit = async () => {
    setEditSaving(true);
    setUploadErr(null);
    try {
      const res = await govApi.updateProperty(property.id, {
        owner_full_name: editOwner,
        notes: editNotes,
      });
      onUpdated(res.property);
      setEditing(false);
      setUploadMsg("Permitted record fields updated and logged.");
    } catch (err) {
      setUploadErr(err instanceof Error ? err.message : "Update failed.");
    } finally {
      setEditSaving(false);
    }
  };

  return (
    <div
      className="fixed inset-0 z-50 bg-slate-950/70 backdrop-blur-sm flex items-center justify-center p-4 overflow-y-auto"
      onClick={(e) => {
        if (e.target === e.currentTarget) onClose();
      }}
    >
      <div className="w-full max-w-4xl bg-white rounded-2xl border border-slate-200 shadow-2xl overflow-hidden max-h-[92vh] flex flex-col">
        {/* Header */}
        <div className="px-6 py-4 bg-[#031029] text-white flex items-center justify-between gap-4 shrink-0">
          <div className="min-w-0">
            <div className="flex flex-wrap items-center gap-2.5">
              <span className="font-mono text-sm font-bold text-cyan-300">
                {property.application_id}
              </span>
              <GovStatusBadge
                status={property.workflow_status}
                duplicate={property.is_duplicate_suspect}
              />
            </div>
            <p className="text-xs text-slate-300 mt-1 truncate">
              {property.state} / {property.district} / {property.mandal} / {property.village} — Survey{" "}
              <span className="font-mono">{property.survey_number}</span>
            </p>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close detail modal"
            className="p-1.5 rounded-lg text-slate-300 hover:bg-white/10 hover:text-white"
          >
            <X className="h-5 w-5" />
          </button>
        </div>

        {/* Scrollable Body */}
        <div className="flex-1 overflow-y-auto p-6 space-y-5 text-sm">
          {property.is_duplicate_suspect && (
            <div className="rounded-lg border border-red-200 bg-red-50 p-3.5 text-xs text-red-800 flex items-start gap-2">
              <AlertTriangle className="h-4 w-4 shrink-0 mt-0.5 text-red-600" />
              <div>
                <p className="font-bold">Duplicate Parcel Suspect Detected</p>
                <p className="mt-0.5">
                  Matches survey number in{" "}
                  <span className="font-mono font-semibold">
                    {property.duplicate_of_application_id || "existing record"}
                  </span>
                  . Duplicate records are not automatically promoted into the signed ML-DSA-65
                  registry.
                </p>
              </div>
            </div>
          )}

          {property.linked_registry_id && (
            <div className="rounded-lg border border-emerald-200 bg-emerald-50 p-3.5 text-xs text-emerald-900 flex flex-wrap items-center justify-between gap-2">
              <div className="flex items-center gap-2">
                <ShieldCheck className="h-4 w-4 text-emerald-600 shrink-0" />
                <span>
                  Signed into QuantumShield ML-DSA-65 Registry as{" "}
                  <strong className="font-mono">{property.linked_registry_id}</strong>
                </span>
              </div>
              <Link
                to={`/records/${property.linked_registry_id}`}
                className="inline-flex items-center gap-1 font-semibold text-emerald-800 hover:underline"
              >
                Inspect Signed Title <ExternalLink className="h-3.5 w-3.5" />
              </Link>
            </div>
          )}

          {uploadErr && (
            <div className="rounded-lg border border-red-200 bg-red-50 px-3.5 py-2 text-xs text-red-700">
              {uploadErr}
            </div>
          )}
          {uploadMsg && (
            <div className="rounded-lg border border-emerald-200 bg-emerald-50 px-3.5 py-2 text-xs text-emerald-800">
              {uploadMsg}
            </div>
          )}

          {/* Metadata Grid */}
          <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 text-xs">
            {[
              ["Owner Name", property.owner_full_name],
              ["Guardian", property.guardian_name],
              ["Area", `${property.land_area} ${property.land_unit}`],
              ["Classification", property.land_classification],
              ["Survey / Subdiv", `${property.survey_number}${property.subdivision_no ? ` / ${property.subdivision_no}` : ""}`],
              ["Plot No.", property.plot_number],
              ["Doc Ref", property.document_reference_number],
              ["State Monitoring", property.state_monitoring_flag],
              ["Submitted By", `${property.submitted_by || "—"} (${property.submitted_by_role || "—"})`],
              ["VRO Verified", property.vro_verified_by || "Pending"],
              ["MRO Verified", property.mro_verified_by || "Pending"],
              ["District Reviewer", property.district_reviewer || "Pending"],
            ].map(([label, val]) => (
              <div key={label} className="rounded-lg border border-slate-200 bg-slate-50 p-2.5">
                <p className="text-[10px] font-semibold uppercase tracking-wide text-slate-500">
                  {label}
                </p>
                <p className="font-semibold text-slate-900 mt-0.5 break-words">{val}</p>
              </div>
            ))}
          </div>

          {/* Current Remarks / Rejection Reason */}
          {(property.current_remarks || property.rejection_reason) && (
            <div className="rounded-lg border border-slate-200 bg-slate-50 p-3 text-xs space-y-1">
              <p className="font-semibold text-slate-700">Latest Remarks</p>
              <p className="text-slate-600">{property.current_remarks}</p>
              {property.rejection_reason && (
                <p className="text-red-700 font-semibold pt-1">
                  Rejection Reason: {property.rejection_reason}
                </p>
              )}
            </div>
          )}

          {/* Permitted Field Edit (VRO / MRO only on non-finalized records) */}
          {canEdit && (
            <div className="rounded-lg border border-slate-200 p-3.5 space-y-2.5">
              <div className="flex items-center justify-between">
                <p className="text-xs font-bold text-slate-800">Update Permitted Fields</p>
                <button
                  type="button"
                  onClick={() => {
                    setEditOwner(property.owner_full_name);
                    setEditNotes(property.notes);
                    setEditing((prev) => !prev);
                  }}
                  className="text-xs font-medium text-blue-600 hover:underline"
                >
                  {editing ? "Cancel" : "Edit Record"}
                </button>
              </div>
              {editing && (
                <div className="space-y-2.5 pt-1">
                  <input
                    className="form-input text-xs"
                    value={editOwner}
                    onChange={(e) => setEditOwner(e.target.value)}
                    placeholder="Owner full name"
                  />
                  <textarea
                    rows={2}
                    className="form-input text-xs"
                    value={editNotes}
                    onChange={(e) => setEditNotes(e.target.value)}
                    placeholder="Field notes"
                  />
                  <button
                    type="button"
                    disabled={editSaving}
                    onClick={handleSaveEdit}
                    className="btn-primary text-xs px-3 py-1.5"
                  >
                    {editSaving ? "Saving..." : "Save Audited Update"}
                  </button>
                </div>
              )}
            </div>
          )}

          {/* Role-Specific Workflow Action Slot */}
          {actionSlot && (
            <div className="rounded-xl border border-blue-200 bg-blue-50/60 p-4">
              {actionSlot(property, onUpdated)}
            </div>
          )}

          {/* Supporting Documents */}
          <div className="space-y-2.5">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h3 className="text-xs font-bold uppercase tracking-wider text-slate-700 flex items-center gap-1.5">
                <FileText className="h-3.5 w-3.5 text-blue-600" />
                Supporting Documents ({property.documents?.length ?? property.document_count})
              </h3>
              {canUpload && (
                <div className="flex items-center gap-2">
                  <select
                    className="rounded-md border border-slate-300 bg-white px-2 py-1 text-[11px]"
                    value={docType}
                    onChange={(e) => setDocType(e.target.value)}
                  >
                    <option value="SUPPORTING_DEED">Supporting Deed</option>
                    <option value="SURVEY_SKETCH">Survey Sketch</option>
                    <option value="TAX_RECEIPT">Tax Receipt</option>
                    <option value="PASSBOOK_COPY">Passbook Copy</option>
                  </select>
                  <label className="btn-secondary text-[11px] px-2.5 py-1 cursor-pointer">
                    <Upload className="h-3 w-3" />
                    {uploading ? "Uploading..." : "Upload File"}
                    <input
                      type="file"
                      className="hidden"
                      accept=".pdf,.png,.jpg,.jpeg,.txt"
                      onChange={handleUpload}
                      disabled={uploading}
                    />
                  </label>
                </div>
              )}
            </div>

            {(!property.documents || property.documents.length === 0) ? (
              <p className="text-xs text-slate-500 border border-dashed border-slate-300 rounded-lg p-3">
                No supporting documents uploaded yet. Allowed types: PDF, PNG, JPG, TXT (max 5 MB).
              </p>
            ) : (
              <div className="divide-y divide-slate-200 border border-slate-200 rounded-lg overflow-hidden">
                {property.documents.map((doc) => (
                  <div
                    key={doc.id}
                    className="px-3.5 py-2.5 bg-white flex flex-wrap items-center justify-between gap-2 text-xs"
                  >
                    <div className="min-w-0">
                      <p className="font-semibold text-slate-900 truncate">{doc.original_filename}</p>
                      <p className="text-[11px] text-slate-500 font-mono">
                        {doc.document_type} • {(doc.size_bytes / 1024).toFixed(1)} KB • SHA-256:{" "}
                        {truncateHash(doc.sha256_hash, 8, 6)}
                      </p>
                    </div>
                    <a
                      href={`${API_BASE}${doc.download_url}`}
                      className="inline-flex items-center gap-1 rounded-md border border-slate-300 px-2.5 py-1 text-[11px] font-medium text-slate-700 hover:bg-slate-50"
                    >
                      <Download className="h-3 w-3" /> Download
                    </a>
                  </div>
                ))}
              </div>
            )}
          </div>

          {/* Workflow & Approval History Timeline */}
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            <div className="space-y-2">
              <h3 className="text-xs font-bold uppercase tracking-wider text-slate-700 flex items-center gap-1.5">
                <ShieldCheck className="h-3.5 w-3.5 text-blue-600" />
                Verification Stages
              </h3>
              <div className="space-y-2">
                {(property.verifications || []).length === 0 ? (
                  <p className="text-xs text-slate-500">No verification entries recorded.</p>
                ) : (
                  (property.verifications || []).map((v) => (
                    <div key={v.id} className="rounded-lg border border-slate-200 bg-slate-50 p-2.5 text-xs">
                      <div className="flex items-center justify-between gap-2">
                        <span className="font-bold text-slate-800">{v.stage}</span>
                        <span className="font-mono text-[10px] px-1.5 py-0.5 rounded bg-white border border-slate-200">
                          {v.status}
                        </span>
                      </div>
                      <p className="text-slate-600 mt-1">{v.remarks}</p>
                      <p className="text-[10px] text-slate-400 mt-1">
                        {v.reviewer || "—"} ({v.reviewer_role}) • {formatDateTime(v.timestamp)}
                      </p>
                    </div>
                  ))
                )}
              </div>
            </div>

            <div className="space-y-2">
              <h3 className="text-xs font-bold uppercase tracking-wider text-slate-700 flex items-center gap-1.5">
                <History className="h-3.5 w-3.5 text-blue-600" />
                Approval History
              </h3>
              <div className="space-y-2">
                {(property.history || []).length === 0 ? (
                  <p className="text-xs text-slate-500">No history entries recorded.</p>
                ) : (
                  (property.history || []).map((h) => (
                    <div key={h.id} className="rounded-lg border border-slate-200 bg-slate-50 p-2.5 text-xs">
                      <div className="flex items-center justify-between gap-2">
                        <span className="font-bold text-slate-800">{h.action}</span>
                        <span className="font-mono text-[10px] text-blue-700">{h.to_status}</span>
                      </div>
                      <p className="text-slate-600 mt-1">{h.remarks}</p>
                      <p className="text-[10px] text-slate-400 mt-1">
                        {h.actor_username} ({h.actor_role}) • {formatDateTime(h.created_at)}
                      </p>
                    </div>
                  ))
                )}
              </div>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
};
