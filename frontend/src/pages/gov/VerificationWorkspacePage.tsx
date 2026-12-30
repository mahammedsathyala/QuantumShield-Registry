import React, { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import {
  AlertTriangle,
  CheckCircle2,
  ClipboardCheck,
  Download,
  ExternalLink,
  FileText,
  Send,
  XCircle,
} from "lucide-react";
import { ErrorAlert } from "../../components/FeedbackStates";
import { GovStatusBadge } from "../../components/GovPropertyComponents";
import {
  GovConfirmModal,
  GovEmptyState,
  GovPageHeader,
  GovTableSkeleton,
  GovToastBanner,
  GovWorkflowTimeline,
} from "../../components/gov/GovUiKit";
import { useGovAuth } from "../../context/GovAuthContext";
import { getRoleDashboardPath, govApi, type GovProperty } from "../../services/govApi";

const CHECKLIST_ITEMS = [
  "Owner full name & guardian match deed reference",
  "Survey number, plot number, and extent verified",
  "Jurisdiction (village / mandal / district) confirmed",
  "No unresolved duplicate parcel conflict",
];

const API_BASE = import.meta.env.VITE_API_BASE_URL || "";

export const VerificationWorkspacePage: React.FC = () => {
  const { user, refreshSession } = useGovAuth();
  const [queue, setQueue] = useState<GovProperty[]>([]);
  const [selectedId, setSelectedId] = useState<number | null>(null);
  const [detail, setDetail] = useState<GovProperty | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [toast, setToast] = useState<{ type: "success" | "error"; message: string } | null>(null);

  const [checks, setChecks] = useState<Record<number, boolean>>({});
  const [remarks, setRemarks] = useState("");
  const [rejectReason, setRejectReason] = useState("");
  const [confirmKind, setConfirmKind] = useState<
    "SUBMIT" | "VERIFY" | "APPROVE" | "REJECT" | "REQUEST_INFO" | null
  >(null);
  const [busy, setBusy] = useState(false);

  const loadQueue = useCallback(async () => {
    if (!user) return;
    setError(null);
    setLoading(true);
    try {
      const res = await govApi.listProperties();
      const pending = res.properties.filter((p) => {
        if (user.role === "VRO")
          return ["DRAFT_VRO", "ADDITIONAL_INFO_REQUESTED"].includes(p.workflow_status);
        if (user.role === "MRO")
          return ["SUBMITTED_TO_MRO", "ADDITIONAL_INFO_REQUESTED"].includes(p.workflow_status);
        if (user.role === "DISTRICT_COLLECTOR")
          return ["MRO_VERIFIED", "ADDITIONAL_INFO_REQUESTED"].includes(p.workflow_status);
        return p.workflow_status !== "APPROVED_DISTRICT" && p.workflow_status !== "REJECTED_DISTRICT";
      });
      setQueue(pending);
      setSelectedId((prev) =>
        prev && pending.some((p) => p.id === prev) ? prev : pending[0]?.id ?? null
      );
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load verification queue.");
    } finally {
      setLoading(false);
    }
  }, [user]);

  useEffect(() => {
    loadQueue();
  }, [loadQueue]);

  useEffect(() => {
    if (!selectedId) {
      setDetail(null);
      return;
    }
    setChecks({});
    setRemarks("");
    setRejectReason("");
    govApi
      .getProperty(selectedId)
      .then((res) => setDetail(res.property))
      .catch(() => setDetail(null));
  }, [selectedId]);

  const allChecked = CHECKLIST_ITEMS.every((_, idx) => Boolean(checks[idx]));

  const runAction = async () => {
    if (!detail || !confirmKind || !user) return;
    setBusy(true);
    setToast(null);
    try {
      if (confirmKind === "SUBMIT") {
        await govApi.submitToMro(detail.id, remarks.trim() || "Checklist completed; submitted to MRO.");
        setToast({ type: "success", message: `${detail.application_id} submitted to MRO.` });
      } else if (confirmKind === "VERIFY") {
        await govApi.mroVerify(detail.id, "VERIFY", remarks.trim() || "Checklist verified by MRO.");
        setToast({ type: "success", message: `${detail.application_id} forwarded to District Collector.` });
      } else if (confirmKind === "APPROVE") {
        const res = await govApi.districtDecision(
          detail.id,
          "APPROVE",
          remarks.trim() || "Verified and approved by District Collector."
        );
        setToast({
          type: "success",
          message: res.property.linked_registry_id
            ? `Approved & signed (${res.property.linked_registry_id}).`
            : `${detail.application_id} approved.`,
        });
      } else if (confirmKind === "REJECT") {
        await govApi.districtDecision(detail.id, "REJECT", remarks.trim(), rejectReason.trim());
        setToast({ type: "success", message: `${detail.application_id} rejected.` });
      } else if (confirmKind === "REQUEST_INFO") {
        if (user.role === "MRO") {
          await govApi.mroVerify(detail.id, "REQUEST_INFO", remarks.trim());
        } else {
          await govApi.districtDecision(detail.id, "REQUEST_INFO", remarks.trim());
        }
        setToast({ type: "success", message: `Requested additional verification on ${detail.application_id}.` });
      }
      await loadQueue();
      await refreshSession();
    } catch (err) {
      setToast({ type: "error", message: err instanceof Error ? err.message : "Action failed." });
    } finally {
      setBusy(false);
      setConfirmKind(null);
    }
  };

  if (!user) return null;

  return (
    <div className="space-y-6">
      <GovPageHeader
        breadcrumbs={[
          { label: "Dashboard", to: getRoleDashboardPath(user.role) },
          { label: "Verification Management" },
        ]}
        title="Verification Workspace"
        badge={`${queue.length} pending`}
        subtitle="Structured review workspace with document downloads, mandatory verification checklist, remarks, and confirmation dialogs."
      />

      {error && <ErrorAlert message={error} onRetry={loadQueue} />}
      {toast && (
        <GovToastBanner
          type={toast.type}
          message={toast.message}
          onDismiss={() => setToast(null)}
        />
      )}

      {loading ? (
        <div className="rounded-xl border border-slate-200 bg-white">
          <GovTableSkeleton rows={6} />
        </div>
      ) : queue.length === 0 ? (
        <GovEmptyState
          title="Verification queue is clear"
          description="There are no pending applications requiring verification at your role level right now."
          action={
            <Link to="/gov/registry" className="btn-secondary text-xs">
              Browse Full Registry
            </Link>
          }
        />
      ) : (
        <div className="grid grid-cols-1 xl:grid-cols-12 gap-5">
          {/* Pending Queue List */}
          <div className="xl:col-span-4 rounded-xl border border-slate-200 bg-white shadow-sm overflow-hidden flex flex-col max-h-[75vh]">
            <div className="px-4 py-3 border-b border-slate-200 bg-slate-50 flex items-center justify-between">
              <p className="text-xs font-bold text-slate-800 flex items-center gap-1.5">
                <ClipboardCheck className="h-4 w-4 text-blue-700" />
                Pending Queue ({queue.length})
              </p>
            </div>
            <div className="overflow-y-auto divide-y divide-slate-100">
              {queue.map((item) => {
                const selected = item.id === selectedId;
                return (
                  <button
                    key={item.id}
                    type="button"
                    onClick={() => setSelectedId(item.id)}
                    className={`w-full text-left p-4 space-y-1.5 transition-colors ${
                      selected
                        ? "bg-blue-50 border-l-4 border-l-blue-600"
                        : "hover:bg-slate-50 border-l-4 border-l-transparent"
                    }`}
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="font-mono text-xs font-bold text-blue-700">
                        {item.application_id}
                      </span>
                      <span className="text-[10px] font-mono text-slate-400">
                        {item.document_count} doc(s)
                      </span>
                    </div>
                    <p className="text-xs font-semibold text-slate-900 truncate">
                      {item.owner_full_name}
                    </p>
                    <p className="text-[11px] text-slate-500 truncate">
                      {item.village}, {item.mandal} • Survey {item.survey_number}
                    </p>
                    <GovStatusBadge
                      status={item.workflow_status}
                      duplicate={item.is_duplicate_suspect}
                    />
                  </button>
                );
              })}
            </div>
          </div>

          {/* Review Workspace Pane */}
          <div className="xl:col-span-8 space-y-5">
            {detail && (
              <div className="rounded-xl border border-slate-200 bg-white p-6 shadow-sm space-y-5">
                <div className="flex flex-wrap items-start justify-between gap-3">
                  <div>
                    <h2 className="text-lg font-bold font-mono text-slate-900">
                      {detail.application_id}
                    </h2>
                    <p className="text-xs text-slate-500">
                      {detail.owner_full_name} • {detail.village}, {detail.mandal}, {detail.district}
                    </p>
                  </div>
                  <Link
                    to={`/gov/properties/${detail.id}`}
                    className="btn-secondary text-xs px-3 py-1.5"
                  >
                    Full Page <ExternalLink className="h-3.5 w-3.5" />
                  </Link>
                </div>

                <GovWorkflowTimeline
                  status={detail.workflow_status}
                  stateFlag={detail.state_monitoring_flag}
                />

                {detail.is_duplicate_suspect && (
                  <div className="rounded-lg border border-red-200 bg-red-50 p-3 text-xs text-red-800 flex items-start gap-2">
                    <AlertTriangle className="h-4 w-4 shrink-0 mt-0.5 text-red-600" />
                    <span>
                      Duplicate parcel suspect matching{" "}
                      <strong className="font-mono">{detail.duplicate_of_application_id}</strong>.
                    </span>
                  </div>
                )}

                {/* Uploaded Documents Preview */}
                <div className="space-y-2">
                  <h3 className="text-xs font-bold uppercase tracking-wider text-slate-600">
                    Supporting Documents ({detail.documents?.length || 0})
                  </h3>
                  {(detail.documents || []).length === 0 ? (
                    <p className="text-xs text-slate-500 border border-dashed border-slate-300 rounded-lg p-3">
                      No supporting documents attached.
                    </p>
                  ) : (
                    <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
                      {(detail.documents || []).map((doc) => (
                        <div
                          key={doc.id}
                          className="rounded-lg border border-slate-200 bg-slate-50 p-3 flex items-center justify-between gap-2 text-xs"
                        >
                          <div className="flex items-center gap-2 min-w-0">
                            <FileText className="h-4 w-4 text-blue-700 shrink-0" />
                            <span className="font-medium truncate">{doc.original_filename}</span>
                          </div>
                          <a
                            href={`${API_BASE}${doc.download_url}`}
                            className="text-blue-700 hover:underline shrink-0 inline-flex items-center gap-1"
                          >
                            <Download className="h-3.5 w-3.5" />
                          </a>
                        </div>
                      ))}
                    </div>
                  )}
                </div>

                {/* Verification Checklist */}
                <div className="space-y-2 rounded-xl border border-slate-200 bg-slate-50 p-4">
                  <h3 className="text-xs font-bold uppercase tracking-wider text-slate-700">
                    Verification Checklist
                  </h3>
                  <div className="space-y-2">
                    {CHECKLIST_ITEMS.map((item, idx) => (
                      <label
                        key={item}
                        className="flex items-center gap-2.5 text-xs text-slate-700 cursor-pointer"
                      >
                        <input
                          type="checkbox"
                          checked={Boolean(checks[idx])}
                          onChange={(e) =>
                            setChecks((prev) => ({ ...prev, [idx]: e.target.checked }))
                          }
                        />
                        {item}
                      </label>
                    ))}
                  </div>
                </div>

                {/* Remarks & Actions */}
                <div className="space-y-3">
                  <textarea
                    rows={2}
                    className="form-input text-xs"
                    placeholder="Verification remarks..."
                    value={remarks}
                    onChange={(e) => setRemarks(e.target.value)}
                  />
                  {user.role === "DISTRICT_COLLECTOR" && (
                    <input
                      className="form-input text-xs"
                      placeholder="Rejection reason (required if rejecting)"
                      value={rejectReason}
                      onChange={(e) => setRejectReason(e.target.value)}
                    />
                  )}
                  <div className="flex flex-wrap gap-2">
                    {user.role === "VRO" && (
                      <button
                        type="button"
                        disabled={!allChecked}
                        onClick={() => setConfirmKind("SUBMIT")}
                        className="btn-primary text-xs"
                      >
                        <Send className="h-3.5 w-3.5" /> Submit to MRO
                      </button>
                    )}
                    {user.role === "MRO" && (
                      <>
                        <button
                          type="button"
                          disabled={!allChecked}
                          onClick={() => setConfirmKind("VERIFY")}
                          className="btn-primary text-xs"
                        >
                          <CheckCircle2 className="h-3.5 w-3.5" /> Verify &amp; Forward
                        </button>
                        <button
                          type="button"
                          onClick={() => {
                            if (!remarks.trim()) {
                              setToast({ type: "error", message: "Add remarks before requesting info." });
                              return;
                            }
                            setConfirmKind("REQUEST_INFO");
                          }}
                          className="btn-secondary text-xs border-amber-300 text-amber-800"
                        >
                          Request Info
                        </button>
                      </>
                    )}
                    {user.role === "DISTRICT_COLLECTOR" && (
                      <>
                        <button
                          type="button"
                          disabled={!allChecked}
                          onClick={() => setConfirmKind("APPROVE")}
                          className="inline-flex items-center gap-1.5 rounded-md bg-emerald-600 hover:bg-emerald-700 px-3.5 py-2 text-xs font-semibold text-white disabled:opacity-50"
                        >
                          <CheckCircle2 className="h-3.5 w-3.5" /> Approve &amp; Sign
                        </button>
                        <button
                          type="button"
                          onClick={() => {
                            if (!rejectReason.trim()) {
                              setToast({ type: "error", message: "Provide a rejection reason." });
                              return;
                            }
                            setConfirmKind("REJECT");
                          }}
                          className="btn-danger text-xs"
                        >
                          <XCircle className="h-3.5 w-3.5" /> Reject
                        </button>
                        <button
                          type="button"
                          onClick={() => {
                            if (!remarks.trim()) {
                              setToast({ type: "error", message: "Add remarks first." });
                              return;
                            }
                            setConfirmKind("REQUEST_INFO");
                          }}
                          className="btn-secondary text-xs border-amber-300 text-amber-800"
                        >
                          Request Info
                        </button>
                      </>
                    )}
                    {user.role === "STATE_HQ" && (
                      <p className="text-xs text-slate-500">
                        State HQ monitors records separately from mandatory approval authority. Use{" "}
                        <Link
                          to={`/gov/properties/${detail.id}`}
                          className="text-blue-700 font-semibold hover:underline"
                        >
                          Full Record Details
                        </Link>{" "}
                        to apply monitoring flags.
                      </p>
                    )}
                  </div>
                </div>
              </div>
            )}
          </div>
        </div>
      )}

      <GovConfirmModal
        open={Boolean(confirmKind)}
        title="Confirm Verification Action"
        description={
          confirmKind === "REJECT"
            ? `Reject ${detail?.application_id} with reason: "${rejectReason.trim()}"?`
            : `Proceed with ${confirmKind} for ${detail?.application_id}? This action will be recorded in the immutable audit log.`
        }
        confirmVariant={
          confirmKind === "REJECT" ? "danger" : confirmKind === "APPROVE" ? "emerald" : "primary"
        }
        busy={busy}
        onConfirm={runAction}
        onCancel={() => setConfirmKind(null)}
      />
    </div>
  );
};
