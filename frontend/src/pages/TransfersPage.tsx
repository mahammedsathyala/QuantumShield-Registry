import React, { useEffect, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { ArrowRightLeft, CheckCircle2, Clock, XCircle } from "lucide-react";
import { EmptyState, ErrorAlert, LoadingState } from "../components/FeedbackStates";
import { TabHeroBanner } from "../components/TabHeroBanner";
import { useGovAuth } from "../context/GovAuthContext";
import { api, ApiError } from "../services/api";
import type { LandRecord, OwnershipTransfer } from "../types/registry";
import { formatDateTime } from "../utils/format";

export const TransfersPage: React.FC = () => {
  const { user } = useGovAuth();
  const canRequest = user?.role === "VRO";
  const canDecide = user?.role === "MRO";
  const [searchParams] = useSearchParams();
  const initialId = searchParams.get("id") || "";

  const [records, setRecords] = useState<LandRecord[]>([]);
  const [transfers, setTransfers] = useState<OwnershipTransfer[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [feedback, setFeedback] = useState<string | null>(null);

  // Request form
  const [registryId, setRegistryId] = useState(initialId);
  const [previousOwner, setPreviousOwner] = useState("");
  const [newOwner, setNewOwner] = useState("");
  const [txnId, setTxnId] = useState(() => `TXN-${new Date().getFullYear()}-${Math.floor(1000 + Math.random() * 9000)}`);
  const [transferDate, setTransferDate] = useState(new Date().toISOString().slice(0, 10));
  const [approvalRef, setApprovalRef] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [rejectReasons, setRejectReasons] = useState<Record<string, string>>({});

  const load = async () => {
    setLoading(true);
    setError(null);
    try {
      const [recRes, trRes] = await Promise.all([
        api.listRecords({ per_page: 50 }),
        api.listTransfers(),
      ]);
      setRecords(recRes.records);
      setTransfers(trRes.transfers);
      if (initialId) {
        const match = recRes.records.find((r) => r.registry_id === initialId);
        if (match) setPreviousOwner(match.owner_full_name);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load ownership transfers.");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    load();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const handleSelectRecord = (id: string) => {
    setRegistryId(id);
    const match = records.find((r) => r.registry_id === id);
    if (match) setPreviousOwner(match.owner_full_name);
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setSubmitting(true);
    setError(null);
    setFeedback(null);
    try {
      const res = await api.createTransferRequest({
        registry_id: registryId.trim(),
        previous_owner_name: previousOwner.trim(),
        new_owner_name: newOwner.trim(),
        transaction_id: txnId.trim(),
        transfer_date: transferDate,
        approval_ref: approvalRef.trim(),
      });
      setFeedback(res.message);
      setNewOwner("");
      setApprovalRef("");
      setTxnId(`TXN-${new Date().getFullYear()}-${Math.floor(1000 + Math.random() * 9000)}`);
      await load();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to submit transfer request.");
    } finally {
      setSubmitting(false);
    }
  };

  const handleDecision = async (transactionId: string, decision: "APPROVED" | "REJECTED") => {
    setError(null);
    setFeedback(null);
    const reason = (rejectReasons[transactionId] || "").trim();
    if (decision === "REJECTED" && !reason) {
      setError("Enter a rejection reason before rejecting a pending transfer.");
      return;
    }
    try {
      const res = await api.decideTransfer(transactionId, { decision, reason });
      setFeedback(res.message);
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Transfer decision failed.");
    }
  };

  const pending = transfers.filter((t) => t.status === "PENDING");
  const decided = transfers.filter((t) => t.status !== "PENDING");

  return (
    <div className="space-y-6 max-w-6xl">
      <TabHeroBanner
        eyebrow="Two-Step Governance Flow • SRS FR-13 / FR-14"
        title="Ownership Transfer Workflow"
        description="Registration Officer creates a PENDING request; Approving Officer approves (creating a hash-chained ML-DSA-65 signed version) or rejects with a recorded reason."
        imageSrc="/images/tabs/tab-transfers.jpg"
        imageAlt="Dual-officer verified digital land ownership transfer illustration"
        badge="Dual Authorization"
      />

      {error && <ErrorAlert message={error} />}
      {feedback && (
        <div className="rounded-md border border-emerald-200 bg-emerald-50 px-4 py-3 text-xs font-medium text-emerald-800 flex items-center gap-2">
          <CheckCircle2 className="h-4 w-4 text-emerald-600" />
          {feedback}
        </div>
      )}

      {/* Initiate Transfer Form (VRO only) */}
      {canRequest ? (
      <form onSubmit={handleSubmit} className="panel">
        <div className="panel-header">
          <div className="flex items-center gap-2">
            <ArrowRightLeft className="h-4 w-4 text-blue-600" />
            <h3 className="text-sm font-semibold text-slate-900">
              1. Initiate Ownership Transfer Request (PENDING)
            </h3>
          </div>
          <span className="text-xs text-slate-500">Current record must verify VALID first</span>
        </div>
        <div className="panel-body space-y-4">
          <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
            <div>
              <label className="form-label">Select Registry ID *</label>
              <select
                className="form-input font-mono text-xs"
                value={registryId}
                onChange={(e) => handleSelectRecord(e.target.value)}
                required
              >
                <option value="">Choose a record...</option>
                {records.map((r) => (
                  <option key={r.registry_id} value={r.registry_id}>
                    {r.registry_id} — {r.owner_full_name} (v{r.current_version})
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label className="form-label">Previous Owner (Current) *</label>
              <input
                type="text"
                className="form-input"
                value={previousOwner}
                onChange={(e) => setPreviousOwner(e.target.value)}
                required
              />
            </div>
            <div>
              <label className="form-label">Proposed New Owner *</label>
              <input
                type="text"
                className="form-input"
                placeholder="e.g., Suresh Kumar"
                value={newOwner}
                onChange={(e) => setNewOwner(e.target.value)}
                required
              />
            </div>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
            <div>
              <label className="form-label">Transaction ID *</label>
              <input
                type="text"
                className="form-input font-mono text-xs"
                value={txnId}
                onChange={(e) => setTxnId(e.target.value)}
                required
              />
            </div>
            <div>
              <label className="form-label">Transfer Date *</label>
              <input
                type="date"
                className="form-input"
                value={transferDate}
                onChange={(e) => setTransferDate(e.target.value)}
                required
              />
            </div>
            <div>
              <label className="form-label">Synthetic Approval Reference *</label>
              <input
                type="text"
                className="form-input"
                placeholder="e.g., SYN-APPR-2026-01"
                value={approvalRef}
                onChange={(e) => setApprovalRef(e.target.value)}
                required
              />
            </div>
          </div>

          <div className="flex justify-end">
            <button type="submit" disabled={submitting} className="btn-primary text-xs">
              {submitting ? "Verifying & Submitting..." : "Submit PENDING Transfer Request"}
            </button>
          </div>
        </div>
      </form>
      ) : (
        <div className="panel px-5 py-4 text-xs text-slate-600 bg-slate-50/70">
          Only <strong>VRO</strong> accounts can initiate ownership transfer requests. Your role (
          <strong className="font-mono">{user?.role}</strong>) has{" "}
          {canDecide ? "approval/rejection" : "read-only monitoring"} access on this page.
        </div>
      )}

      {/* Pending Queue */}
      <div className="panel overflow-hidden">
        <div className="panel-header">
          <div className="flex items-center gap-2">
            <Clock className="h-4 w-4 text-amber-600" />
            <h3 className="text-sm font-semibold text-slate-900">
              2. Pending Approvals ({pending.length})
            </h3>
          </div>
        </div>
        {loading ? (
          <LoadingState label="Loading pending ownership transfers..." />
        ) : pending.length === 0 ? (
          <p className="p-5 text-xs text-slate-500">
            No pending transfer requests awaiting approval.
          </p>
        ) : (
          <div className="divide-y divide-slate-100">
            {pending.map((t) => (
              <div key={t.transaction_id} className="p-5 space-y-3 text-xs">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div>
                    <span className="font-mono font-bold text-slate-900">{t.transaction_id}</span>{" "}
                    <span className="text-slate-500">•</span>{" "}
                    <span className="font-mono text-blue-700">{t.registry_id}</span>{" "}
                    <span className="rounded bg-amber-50 border border-amber-200 px-2 py-0.5 text-[10px] font-semibold text-amber-800 ml-2">
                      PENDING (Base v{t.base_version_no})
                    </span>
                  </div>
                  <span className="text-slate-500">Ref: {t.approval_ref}</span>
                </div>
                <p className="text-sm font-medium text-slate-800">
                  {t.previous_owner_name} → <strong>{t.new_owner_name}</strong>{" "}
                  <span className="text-xs text-slate-500 font-normal">
                    (Transfer Date: {t.transfer_date} • Requested by: {t.requested_by})
                  </span>
                </p>
                {canDecide ? (
                  <div className="flex flex-col sm:flex-row gap-2 items-stretch sm:items-center">
                    <input
                      type="text"
                      className="form-input flex-1 text-xs"
                      placeholder="Reason / remarks (required when rejecting)..."
                      value={rejectReasons[t.transaction_id] || ""}
                      onChange={(e) =>
                        setRejectReasons((prev) => ({ ...prev, [t.transaction_id]: e.target.value }))
                      }
                    />
                    <button
                      type="button"
                      onClick={() => handleDecision(t.transaction_id, "APPROVED")}
                      className="btn-primary text-xs"
                    >
                      <CheckCircle2 className="h-3.5 w-3.5" /> Approve & Sign New Version
                    </button>
                    <button
                      type="button"
                      onClick={() => handleDecision(t.transaction_id, "REJECTED")}
                      className="btn-danger text-xs"
                    >
                      <XCircle className="h-3.5 w-3.5" /> Reject
                    </button>
                  </div>
                ) : (
                  <p className="text-[11px] text-slate-500">
                    Awaiting <strong>MRO</strong> decision (approve or reject).
                  </p>
                )}
              </div>
            ))}
          </div>
        )}
      </div>

      {/* Decided History */}
      <div className="panel overflow-hidden">
        <div className="panel-header">
          <h3 className="text-sm font-semibold text-slate-900">
            Decided Transfers History ({decided.length})
          </h3>
        </div>
        {decided.length === 0 ? (
          <EmptyState
            title="No Decided Transfers Yet"
            description="Approved and rejected ownership transfers will appear here."
          />
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-xs">
              <thead className="bg-slate-50 border-b border-slate-200 uppercase text-slate-500">
                <tr>
                  <th className="px-4 py-2.5 text-left font-semibold">Transaction</th>
                  <th className="px-4 py-2.5 text-left font-semibold">Registry ID</th>
                  <th className="px-4 py-2.5 text-left font-semibold">Transfer</th>
                  <th className="px-4 py-2.5 text-left font-semibold">Status</th>
                  <th className="px-4 py-2.5 text-left font-semibold">Decided</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {decided.map((t) => (
                  <tr key={t.transaction_id} className="hover:bg-slate-50">
                    <td className="px-4 py-2.5 font-mono font-semibold">{t.transaction_id}</td>
                    <td className="px-4 py-2.5 font-mono text-blue-700">{t.registry_id}</td>
                    <td className="px-4 py-2.5">
                      {t.previous_owner_name} → <strong>{t.new_owner_name}</strong>
                      {t.decision_reason && (
                        <p className="text-[11px] text-slate-500">{t.decision_reason}</p>
                      )}
                    </td>
                    <td className="px-4 py-2.5">
                      <span
                        className={`rounded-full px-2 py-0.5 text-[10px] font-semibold border ${
                          t.status === "APPROVED"
                            ? "bg-emerald-50 text-emerald-700 border-emerald-200"
                            : "bg-red-50 text-red-700 border-red-200"
                        }`}
                      >
                        {t.status}
                        {t.resulting_version_no ? ` → v${t.resulting_version_no}` : ""}
                      </span>
                    </td>
                    <td className="px-4 py-2.5 text-slate-500 whitespace-nowrap">
                      {formatDateTime(t.decided_at)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
};
