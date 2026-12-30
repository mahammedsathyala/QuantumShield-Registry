import React, { useCallback, useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import {
  AlertTriangle,
  ArrowLeft,
  CheckCircle2,
  Download,
  ExternalLink,
  FileText,
  Flag,
  History,
  Send,
  ShieldCheck,
  Upload,
  XCircle,
} from "lucide-react";
import { ErrorAlert } from "../../components/FeedbackStates";
import { GovStatusBadge } from "../../components/GovPropertyComponents";
import {
  GovConfirmModal,
  GovDashboardSkeleton,
  GovPageHeader,
  GovToastBanner,
  GovWorkflowTimeline,
} from "../../components/gov/GovUiKit";
import { useGovAuth } from "../../context/GovAuthContext";
import { getRoleDashboardPath, govApi, type GovProperty } from "../../services/govApi";
import { formatDateTime, truncateHash } from "../../utils/format";

type TabId =
  | "overview"
  | "ownership"
  | "location"
  | "registration"
  | "documents"
  | "verification"
  | "remarks"
  | "audit";

const TABS: Array<{ id: TabId; label: string }> = [
  { id: "overview", label: "Overview" },
  { id: "ownership", label: "Ownership" },
  { id: "location", label: "Location" },
  { id: "registration", label: "Registration" },
  { id: "documents", label: "Documents" },
  { id: "verification", label: "Verification History" },
  { id: "remarks", label: "Officer Remarks" },
  { id: "audit", label: "Audit Timeline" },
];

const API_BASE = import.meta.env.VITE_API_BASE_URL || "";

export const PropertyDetailPage: React.FC = () => {
  const { id } = useParams();
  const { user, refreshSession } = useGovAuth();
  const [property, setProperty] = useState<GovProperty | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [toast, setToast] = useState<{ type: "success" | "error"; message: string } | null>(null);
  const [activeTab, setActiveTab] = useState<TabId>("overview");

  // Upload state
  const [uploading, setUploading] = useState(false);
  const [docType, setDocType] = useState("SUPPORTING_DEED");

  // Workflow action states
  const [remarks, setRemarks] = useState("");
  const [rejectReason, setRejectReason] = useState("");
  const [stateFlag, setStateFlag] = useState("MONITORED");
  const [confirmAction, setConfirmAction] = useState<{
    kind: "SUBMIT_MRO" | "MRO_VERIFY" | "MRO_INFO" | "DC_APPROVE" | "DC_REJECT" | "DC_INFO" | "STATE_FLAG";
    title: string;
    desc: string;
    variant: "primary" | "emerald" | "danger";
    label: string;
  } | null>(null);
  const [busy, setBusy] = useState(false);

  const loadProperty = useCallback(async () => {
    if (!id) return;
    setError(null);
    try {
      const res = await govApi.getProperty(Number(id));
      setProperty(res.property);
      setStateFlag(res.property.state_monitoring_flag || "MONITORED");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Unable to load property record.");
    } finally {
      setLoading(false);
    }
  }, [id]);

  useEffect(() => {
    loadProperty();
  }, [loadProperty]);

  const handleUpload = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file || !property) return;
    setUploading(true);
    setToast(null);
    try {
      await govApi.uploadDocument(property.id, file, docType);
      setToast({ type: "success", message: `Uploaded '${file.name}' with SHA-256 digest.` });
      await loadProperty();
    } catch (err) {
      setToast({ type: "error", message: err instanceof Error ? err.message : "Upload failed." });
    } finally {
      setUploading(false);
      e.target.value = "";
    }
  };

  const executeConfirm = async () => {
    if (!property || !confirmAction) return;
    setBusy(true);
    setToast(null);
    try {
      if (confirmAction.kind === "SUBMIT_MRO") {
        const res = await govApi.submitToMro(
          property.id,
          remarks.trim() || "Initial village verification completed."
        );
        setProperty(res.property);
        setToast({ type: "success", message: "Application submitted to MRO for verification." });
      } else if (confirmAction.kind === "MRO_VERIFY") {
        const res = await govApi.mroVerify(
          property.id,
          "VERIFY",
          remarks.trim() || "Mandal records verified and forwarded to District Collector."
        );
        setProperty(res.property);
        setToast({ type: "success", message: "Forwarded to District Collector." });
      } else if (confirmAction.kind === "MRO_INFO") {
        const res = await govApi.mroVerify(property.id, "REQUEST_INFO", remarks.trim());
        setProperty(res.property);
        setToast({ type: "success", message: "Returned for additional verification." });
      } else if (confirmAction.kind === "DC_APPROVE") {
        const res = await govApi.districtDecision(
          property.id,
          "APPROVE",
          remarks.trim() || "Approved by District Collector."
        );
        setProperty(res.property);
        setToast({
          type: "success",
          message: res.property.linked_registry_id
            ? `Approved and signed with ML-DSA-65 (${res.property.linked_registry_id}).`
            : "Approved at district level.",
        });
      } else if (confirmAction.kind === "DC_REJECT") {
        const res = await govApi.districtDecision(
          property.id,
          "REJECT",
          remarks.trim(),
          rejectReason.trim()
        );
        setProperty(res.property);
        setToast({ type: "success", message: "Application rejected with recorded reason." });
      } else if (confirmAction.kind === "DC_INFO") {
        const res = await govApi.districtDecision(
          property.id,
          "REQUEST_INFO",
          remarks.trim()
        );
        setProperty(res.property);
        setToast({ type: "success", message: "Additional verification requested." });
      } else if (confirmAction.kind === "STATE_FLAG") {
        const res = await govApi.stateMonitor(
          property.id,
          stateFlag,
          remarks.trim() || "Updated by State HQ monitoring."
        );
        setProperty(res.property);
        setToast({ type: "success", message: `State monitoring flag set to ${stateFlag}.` });
      }
      setRemarks("");
      setRejectReason("");
      await refreshSession();
    } catch (err) {
      setToast({ type: "error", message: err instanceof Error ? err.message : "Action failed." });
    } finally {
      setBusy(false);
      setConfirmAction(null);
    }
  };

  if (!user) return null;
  if (loading) return <GovDashboardSkeleton />;
  if (error || !property) {
    return (
      <div className="space-y-4">
        <ErrorAlert message={error || "Property record not found."} onRetry={loadProperty} />
        <Link to="/gov/registry" className="btn-secondary text-xs">
          <ArrowLeft className="h-3.5 w-3.5" /> Back to Registry
        </Link>
      </div>
    );
  }

  const canUpload =
    user.permissions.includes("document.upload") && property.workflow_status !== "APPROVED_DISTRICT";

  const renderFieldGrid = (items: Array<[string, string]>) => (
    <dl className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4 text-xs">
      {items.map(([label, val]) => (
        <div key={label} className="rounded-lg border border-slate-200 bg-slate-50/70 p-3.5">
          <dt className="text-[10px] font-semibold uppercase tracking-wider text-slate-500">
            {label}
          </dt>
          <dd className="text-sm font-semibold text-slate-900 mt-1 break-words">{val || "—"}</dd>
        </div>
      ))}
    </dl>
  );

  return (
    <div className="space-y-6">
      <GovPageHeader
        breadcrumbs={[
          { label: "Dashboard", to: getRoleDashboardPath(user.role) },
          { label: "Property Registry", to: "/gov/registry" },
          { label: property.application_id },
        ]}
        title={property.application_id}
        subtitle={`${property.owner_full_name} — Survey ${property.survey_number}, ${property.village}, ${property.mandal}, ${property.district}`}
        actions={
          <Link to="/gov/registry" className="btn-secondary text-xs px-3.5 py-2">
            <ArrowLeft className="h-3.5 w-3.5" /> Back to Registry
          </Link>
        }
      />

      {toast && (
        <GovToastBanner
          type={toast.type}
          message={toast.message}
          onDismiss={() => setToast(null)}
        />
      )}

      {/* Alerts & Status Banner */}
      <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <GovStatusBadge
            status={property.workflow_status}
            duplicate={property.is_duplicate_suspect}
          />
          {property.linked_registry_id && (
            <Link
              to={`/records/${property.linked_registry_id}`}
              className="inline-flex items-center gap-1.5 rounded-lg border border-emerald-200 bg-emerald-50 px-3 py-1.5 text-xs font-semibold text-emerald-800 hover:bg-emerald-100"
            >
              <ShieldCheck className="h-4 w-4" />
              Signed ML-DSA-65 Title: <span className="font-mono">{property.linked_registry_id}</span>
              <ExternalLink className="h-3.5 w-3.5" />
            </Link>
          )}
        </div>
        <GovWorkflowTimeline
          status={property.workflow_status}
          stateFlag={property.state_monitoring_flag}
        />
        {property.is_duplicate_suspect && (
          <div className="rounded-lg border border-red-200 bg-red-50 p-3.5 text-xs text-red-800 flex items-start gap-2.5">
            <AlertTriangle className="h-4 w-4 shrink-0 mt-0.5 text-red-600" />
            <span>
              <strong>Duplicate Suspect Warning:</strong> Matches survey record{" "}
              <span className="font-mono font-bold">{property.duplicate_of_application_id}</span>.
              Auto-signing into the ML-DSA-65 registry is blocked.
            </span>
          </div>
        )}
      </div>

      {/* Role-Based Workflow Action Panel */}
      <div className="rounded-xl border border-blue-200 bg-white p-5 shadow-sm space-y-3">
        <h2 className="text-sm font-bold text-slate-900">Officer Workflow Actions</h2>
        <div className="grid grid-cols-1 md:grid-cols-2 gap-3 text-xs">
          <textarea
            rows={2}
            className="form-input text-xs"
            placeholder="Enter official remarks..."
            value={remarks}
            onChange={(e) => setRemarks(e.target.value)}
          />
          {user.role === "DISTRICT_COLLECTOR" && (
            <input
              className="form-input text-xs self-start"
              placeholder="Mandatory rejection reason (only for Reject)"
              value={rejectReason}
              onChange={(e) => setRejectReason(e.target.value)}
            />
          )}
          {user.role === "STATE_HQ" && (
            <select
              className="form-input text-xs self-start"
              value={stateFlag}
              onChange={(e) => setStateFlag(e.target.value)}
            >
              <option value="NORMAL">NORMAL</option>
              <option value="MONITORED">MONITORED</option>
              <option value="FLAGGED_DUPLICATE">FLAGGED_DUPLICATE</option>
              <option value="FLAGGED_REVIEW">FLAGGED_REVIEW</option>
            </select>
          )}
        </div>

        <div className="flex flex-wrap gap-2">
          {user.role === "VRO" &&
            ["DRAFT_VRO", "ADDITIONAL_INFO_REQUESTED"].includes(property.workflow_status) && (
              <button
                type="button"
                onClick={() =>
                  setConfirmAction({
                    kind: "SUBMIT_MRO",
                    title: "Submit to MRO",
                    desc: `Forward ${property.application_id} to your Mandal Revenue Officer for verification?`,
                    variant: "primary",
                    label: "Confirm & Submit",
                  })
                }
                className="btn-primary text-xs"
              >
                <Send className="h-3.5 w-3.5" /> Submit to MRO
              </button>
            )}
          {user.role === "MRO" &&
            ["SUBMITTED_TO_MRO", "ADDITIONAL_INFO_REQUESTED"].includes(property.workflow_status) && (
              <>
                <button
                  type="button"
                  onClick={() =>
                    setConfirmAction({
                      kind: "MRO_VERIFY",
                      title: "Verify & Forward to District",
                      desc: `Confirm mandal records for ${property.application_id} and forward to District Collector?`,
                      variant: "primary",
                      label: "Verify & Forward",
                    })
                  }
                  className="btn-primary text-xs"
                >
                  <CheckCircle2 className="h-3.5 w-3.5" /> Verify &amp; Forward to District
                </button>
                <button
                  type="button"
                  onClick={() => {
                    if (!remarks.trim()) {
                      setToast({ type: "error", message: "Enter remarks before requesting additional info." });
                      return;
                    }
                    setConfirmAction({
                      kind: "MRO_INFO",
                      title: "Request Additional Info",
                      desc: `Return ${property.application_id} for correction/additional verification?`,
                      variant: "primary",
                      label: "Send Request",
                    });
                  }}
                  className="btn-secondary text-xs border-amber-300 text-amber-800"
                >
                  <AlertTriangle className="h-3.5 w-3.5" /> Request Additional Info
                </button>
              </>
            )}
          {user.role === "DISTRICT_COLLECTOR" &&
            !["APPROVED_DISTRICT", "REJECTED_DISTRICT"].includes(property.workflow_status) && (
              <>
                <button
                  type="button"
                  onClick={() =>
                    setConfirmAction({
                      kind: "DC_APPROVE",
                      title: "Approve Property Registration",
                      desc: property.is_duplicate_suspect
                        ? `Approve ${property.application_id}? Note: duplicate suspects are NOT auto-signed into the ML-DSA-65 registry.`
                        : `Approve ${property.application_id} and sign it into the QuantumShield ML-DSA-65 registry?`,
                      variant: "emerald",
                      label: "Approve Record",
                    })
                  }
                  className="inline-flex items-center gap-1.5 rounded-md bg-emerald-600 hover:bg-emerald-700 px-3.5 py-2 text-xs font-semibold text-white"
                >
                  <CheckCircle2 className="h-3.5 w-3.5" /> Approve &amp; Sign
                </button>
                <button
                  type="button"
                  onClick={() => {
                    if (!rejectReason.trim()) {
                      setToast({ type: "error", message: "Provide a rejection reason first." });
                      return;
                    }
                    setConfirmAction({
                      kind: "DC_REJECT",
                      title: "Reject Property Registration",
                      desc: `Permanently reject ${property.application_id} with reason: "${rejectReason.trim()}"?`,
                      variant: "danger",
                      label: "Reject Record",
                    });
                  }}
                  className="btn-danger text-xs"
                >
                  <XCircle className="h-3.5 w-3.5" /> Reject
                </button>
                <button
                  type="button"
                  onClick={() => {
                    if (!remarks.trim()) {
                      setToast({ type: "error", message: "Enter remarks before requesting verification." });
                      return;
                    }
                    setConfirmAction({
                      kind: "DC_INFO",
                      title: "Request Additional Verification",
                      desc: `Send ${property.application_id} back for further verification?`,
                      variant: "primary",
                      label: "Request Verification",
                    });
                  }}
                  className="btn-secondary text-xs border-amber-300 text-amber-800"
                >
                  Request Verification
                </button>
              </>
            )}
          {user.role === "STATE_HQ" && (
            <button
              type="button"
              onClick={() =>
                setConfirmAction({
                  kind: "STATE_FLAG",
                  title: "Update State Monitoring Flag",
                  desc: `Set monitoring flag of ${property.application_id} to ${stateFlag}? (Approval authority remains at District level.)`,
                  variant: "primary",
                  label: "Update Flag",
                })
              }
              className="btn-primary text-xs"
            >
              <Flag className="h-3.5 w-3.5" /> Update Monitoring Flag
            </button>
          )}
          {user.role !== "STATE_HQ" &&
            ["APPROVED_DISTRICT", "REJECTED_DISTRICT"].includes(property.workflow_status) && (
              <p className="text-xs text-slate-500">
                This application has been finalized and cannot be altered directly.
              </p>
            )}
        </div>
      </div>

      {/* Structured Tabbed Details */}
      <div className="rounded-xl border border-slate-200 bg-white shadow-sm overflow-hidden">
        <div
          role="tablist"
          aria-label="Property detail sections"
          className="flex overflow-x-auto border-b border-slate-200 bg-slate-50 px-2"
        >
          {TABS.map((t) => (
            <button
              key={t.id}
              type="button"
              role="tab"
              aria-selected={activeTab === t.id}
              onClick={() => setActiveTab(t.id)}
              className={`px-4 py-3 text-xs font-semibold whitespace-nowrap border-b-2 transition-colors ${
                activeTab === t.id
                  ? "border-blue-600 text-blue-700 bg-white"
                  : "border-transparent text-slate-600 hover:text-slate-900"
              }`}
            >
              {t.label}
              {t.id === "documents" && ` (${property.documents?.length ?? property.document_count})`}
            </button>
          ))}
        </div>

        <div className="p-6">
          {activeTab === "overview" &&
            renderFieldGrid([
              ["Application ID", property.application_id],
              ["Current Status", property.workflow_status],
              ["Owner Full Name", property.owner_full_name],
              ["Location", `${property.village}, ${property.mandal}, ${property.district}`],
              ["Survey / Plot", `${property.survey_number} / ${property.plot_number}`],
              ["Land Extent", `${property.land_area} ${property.land_unit}`],
              ["Classification", property.land_classification],
              ["State Monitoring Flag", property.state_monitoring_flag],
              ["ML-DSA-65 Registry ID", property.linked_registry_id || "Not signed yet"],
            ])}

          {activeTab === "ownership" &&
            renderFieldGrid([
              ["Owner Full Name", property.owner_full_name],
              ["Father / Guardian Name", property.guardian_name],
              ["Document Reference No.", property.document_reference_number],
              ["Duplicate Suspect", property.is_duplicate_suspect ? `YES (${property.duplicate_of_application_id})` : "NO"],
            ])}

          {activeTab === "location" &&
            renderFieldGrid([
              ["State", property.state],
              ["District", property.district],
              ["Mandal", property.mandal],
              ["Village", property.village],
              ["Survey Number", property.survey_number],
              ["Subdivision No.", property.subdivision_no || "None"],
              ["Plot Number", property.plot_number],
              ["Area & Unit", `${property.land_area} ${property.land_unit}`],
            ])}

          {activeTab === "registration" &&
            renderFieldGrid([
              ["Registration Date", property.registration_date],
              ["Document Ref No.", property.document_reference_number],
              ["Submitted By", `${property.submitted_by || "—"} (${property.submitted_by_role || "—"})`],
              ["Submitted At", formatDateTime(property.submitted_at)],
              ["VRO Verified By", property.vro_verified_by || "Pending"],
              ["MRO Verified By", property.mro_verified_by || "Pending"],
              ["District Reviewer", property.district_reviewer || "Pending"],
              ["Data Classification", property.is_demo_data ? "Synthetic Demo Data" : "Operational"],
            ])}

          {activeTab === "documents" && (
            <div className="space-y-4">
              {canUpload && (
                <div className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-blue-200 bg-blue-50/60 p-3.5 text-xs">
                  <p className="font-semibold text-blue-900">
                    Upload supporting document (PDF, PNG, JPG, TXT • max 5 MB)
                  </p>
                  <div className="flex items-center gap-2">
                    <select
                      className="rounded border border-slate-300 bg-white px-2.5 py-1.5 text-xs"
                      value={docType}
                      onChange={(e) => setDocType(e.target.value)}
                    >
                      <option value="SUPPORTING_DEED">Supporting Deed</option>
                      <option value="SURVEY_SKETCH">Survey Sketch</option>
                      <option value="TAX_RECEIPT">Tax Receipt</option>
                      <option value="PASSBOOK_COPY">Passbook Copy</option>
                    </select>
                    <label className="btn-primary text-xs px-3 py-1.5 cursor-pointer">
                      <Upload className="h-3.5 w-3.5" />
                      {uploading ? "Uploading..." : "Choose File"}
                      <input
                        type="file"
                        className="hidden"
                        accept=".pdf,.png,.jpg,.jpeg,.txt"
                        onChange={handleUpload}
                        disabled={uploading}
                      />
                    </label>
                  </div>
                </div>
              )}
              {(property.documents || []).length === 0 ? (
                <p className="text-xs text-slate-500 py-6 text-center border border-dashed border-slate-300 rounded-lg">
                  No supporting documents attached to this record yet.
                </p>
              ) : (
                <div className="divide-y divide-slate-200 border border-slate-200 rounded-xl overflow-hidden">
                  {(property.documents || []).map((doc) => (
                    <div
                      key={doc.id}
                      className="p-4 flex flex-wrap items-center justify-between gap-3 text-xs"
                    >
                      <div className="flex items-start gap-3 min-w-0">
                        <FileText className="h-5 w-5 text-blue-700 shrink-0 mt-0.5" />
                        <div className="min-w-0">
                          <p className="font-bold text-slate-900 truncate">{doc.original_filename}</p>
                          <p className="text-[11px] text-slate-500 font-mono">
                            {doc.document_type} • {(doc.size_bytes / 1024).toFixed(1)} KB • SHA-256:{" "}
                            {truncateHash(doc.sha256_hash, 10, 8)}
                          </p>
                        </div>
                      </div>
                      <a
                        href={`${API_BASE}${doc.download_url}`}
                        className="btn-secondary text-[11px] px-3 py-1.5"
                      >
                        <Download className="h-3.5 w-3.5" /> Download
                      </a>
                    </div>
                  ))}
                </div>
              )}
            </div>
          )}

          {activeTab === "verification" && (
            <div className="space-y-3">
              {(property.verifications || []).length === 0 ? (
                <p className="text-xs text-slate-500">No verification records yet.</p>
              ) : (
                (property.verifications || []).map((v) => (
                  <div
                    key={v.id}
                    className="rounded-lg border border-slate-200 bg-slate-50 p-4 text-xs space-y-1"
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="font-bold text-slate-900">{v.stage}</span>
                      <span className="rounded-full border border-slate-300 bg-white px-2.5 py-0.5 font-mono text-[10px] font-semibold">
                        {v.status}
                      </span>
                    </div>
                    <p className="text-slate-700">{v.remarks}</p>
                    {v.reason && <p className="text-red-700 font-semibold">Reason: {v.reason}</p>}
                    <p className="text-[11px] text-slate-400">
                      {v.reviewer || "—"} ({v.reviewer_role}) • {formatDateTime(v.timestamp)}
                    </p>
                  </div>
                ))
              )}
            </div>
          )}

          {activeTab === "remarks" && (
            <div className="space-y-4 text-xs">
              <div className="rounded-lg border border-slate-200 bg-slate-50 p-4 space-y-1">
                <p className="font-bold text-slate-800">Latest Official Remarks</p>
                <p className="text-slate-600">{property.current_remarks || "No remarks recorded."}</p>
              </div>
              {property.notes && (
                <div className="rounded-lg border border-slate-200 bg-white p-4 space-y-1">
                  <p className="font-bold text-slate-800">Field Submission Notes</p>
                  <p className="text-slate-600">{property.notes}</p>
                </div>
              )}
              {property.rejection_reason && (
                <div className="rounded-lg border border-red-200 bg-red-50 p-4 space-y-1 text-red-800">
                  <p className="font-bold">Official Rejection Reason</p>
                  <p>{property.rejection_reason}</p>
                </div>
              )}
            </div>
          )}

          {activeTab === "audit" && (
            <div className="space-y-3">
              {(property.history || []).length === 0 ? (
                <p className="text-xs text-slate-500">No approval history recorded.</p>
              ) : (
                (property.history || []).map((h) => (
                  <div
                    key={h.id}
                    className="flex items-start gap-3 rounded-lg border border-slate-200 bg-slate-50 p-3.5 text-xs"
                  >
                    <History className="h-4 w-4 text-blue-700 shrink-0 mt-0.5" />
                    <div className="min-w-0 flex-1 space-y-0.5">
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <span className="font-bold text-slate-900">{h.action}</span>
                        <span className="font-mono text-[10px] text-blue-700">{h.to_status}</span>
                      </div>
                      <p className="text-slate-600">{h.remarks}</p>
                      <p className="text-[11px] text-slate-400">
                        {h.actor_username} ({h.actor_role}) • {formatDateTime(h.created_at)}
                      </p>
                    </div>
                  </div>
                ))
              )}
            </div>
          )}
        </div>
      </div>

      <GovConfirmModal
        open={Boolean(confirmAction)}
        title={confirmAction?.title || ""}
        description={confirmAction?.desc || ""}
        confirmLabel={confirmAction?.label}
        confirmVariant={confirmAction?.variant}
        busy={busy}
        onConfirm={executeConfirm}
        onCancel={() => setConfirmAction(null)}
      />
    </div>
  );
};
