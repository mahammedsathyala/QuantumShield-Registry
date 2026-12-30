import React, { useCallback, useEffect, useState } from "react";
import {
  Copy,
  KeyRound,
  ShieldCheck,
  UserCheck,
  UserPlus,
  X,
} from "lucide-react";
import { ErrorAlert } from "../../components/FeedbackStates";
import {
  GovConfirmModal,
  GovPageHeader,
  GovTableSkeleton,
  GovToastBanner,
} from "../../components/gov/GovUiKit";
import { useGovAuth } from "../../context/GovAuthContext";
import { govApi, type GovRoleCode, type GovUser } from "../../services/govApi";
import { formatDateTime } from "../../utils/format";

interface RoleInfo {
  id: number;
  code: string;
  name: string;
  description: string;
  hierarchy_level: number;
  permissions: string[];
}

function previewIdFormat(role: GovRoleCode, state: string, district: string): string {
  const st = state.trim().toLowerCase();
  const stCode =
    st === "andhra pradesh"
      ? "AP"
      : st === "telangana"
      ? "TS"
      : (state.replace(/[^A-Za-z]/g, "").toUpperCase().slice(0, 2) || "IN").padEnd(2, "X");
  const dt = district.trim().toLowerCase();
  const dtCode =
    dt === "ysr" || dt === "ysr kadapa" || dt === "kadapa"
      ? "YSR"
      : dt === "hyderabad"
      ? "HYD"
      : dt === "rangareddy" || dt === "ranga reddy"
      ? "RRD"
      : (district.replace(/[^A-Za-z]/g, "").toUpperCase().slice(0, 3) || "XXX").padEnd(3, "X");
  if (role === "STATE_HQ") return "STATE-ADMIN-XXXX";
  if (role === "DISTRICT_COLLECTOR") return `DC-${stCode}-XXXX`;
  return `${role}-${dtCode}-XXXX`;
}

const STATUS_BADGE: Record<string, string> = {
  ACTIVE: "bg-emerald-50 text-emerald-700 border-emerald-200",
  PENDING_ACTIVATION: "bg-amber-50 text-amber-800 border-amber-300",
  DEACTIVATED: "bg-red-50 text-red-700 border-red-200",
};

export const AdminUsersPage: React.FC = () => {
  const { user: currentAdmin } = useGovAuth();
  const isJudge = Boolean(currentAdmin?.is_judge_account);
  const [users, setUsers] = useState<GovUser[]>([]);
  const [roles, setRoles] = useState<RoleInfo[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const [showCreate, setShowCreate] = useState(false);
  const [form, setForm] = useState({
    full_name: "",
    email: "",
    role: "VRO" as GovRoleCode,
    identity_ref: "",
    state: "Andhra Pradesh",
    district: "YSR",
    mandal: "",
    village: "",
    activate_immediately: false,
  });

  const [issuedCreds, setIssuedCreds] = useState<{
    title: string;
    officer_id: string;
    temporary_password: string;
    note: string;
  } | null>(null);
  const [copiedField, setCopiedField] = useState<string | null>(null);

  const [editTarget, setEditTarget] = useState<GovUser | null>(null);
  const [editJur, setEditJur] = useState({ state: "Telangana", district: "", mandal: "", village: "" });
  const [editRole, setEditRole] = useState<string>("VRO");
  const [deactivateTarget, setDeactivateTarget] = useState<GovUser | null>(null);
  const [confirmBusy, setConfirmBusy] = useState(false);

  const loadData = useCallback(async () => {
    setError(null);
    try {
      const [uRes, rRes] = await Promise.all([govApi.adminListUsers(), govApi.adminListRoles()]);
      setUsers(uRes.users);
      setRoles(rRes.roles);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load user management data.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadData();
  }, [loadData]);

  const copyValue = async (key: string, value: string) => {
    try {
      await navigator.clipboard.writeText(value);
      setCopiedField(key);
      setTimeout(() => setCopiedField(null), 1500);
    } catch {
      // ignore clipboard errors
    }
  };

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setNotice(null);
    try {
      const res = await govApi.adminCreateUser({
        full_name: form.full_name.trim(),
        email: form.email.trim(),
        role: form.role,
        identity_ref: form.identity_ref.trim(),
        activate_immediately: form.activate_immediately,
        jurisdiction: {
          state: form.state.trim(),
          district: form.district.trim() || undefined,
          mandal: form.mandal.trim() || undefined,
          village: form.village.trim() || undefined,
        },
      });
      setIssuedCreds({
        title: "Officer Identity Issued",
        officer_id: res.officer_id,
        temporary_password: res.temporary_password,
        note: res.notice,
      });
      setNotice(res.message);
      setShowCreate(false);
      setForm({
        full_name: "",
        email: "",
        role: "VRO",
        identity_ref: "",
        state: "Andhra Pradesh",
        district: "YSR",
        mandal: "",
        village: "",
        activate_immediately: false,
      });
      await loadData();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to create officer account.");
    }
  };

  const handleActivate = async (target: GovUser) => {
    setError(null);
    setNotice(null);
    try {
      const res = await govApi.adminActivateUser(target.id);
      setNotice(res.message);
      await loadData();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Activation failed.");
    }
  };

  const handleDeactivate = async (target: GovUser) => {
    setError(null);
    setNotice(null);
    setConfirmBusy(true);
    try {
      const res = await govApi.adminDeactivateUser(target.id);
      setNotice(res.message);
      setDeactivateTarget(null);
      await loadData();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Deactivation failed.");
      setDeactivateTarget(null);
    } finally {
      setConfirmBusy(false);
    }
  };

  const handleSaveEdit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!editTarget) return;
    setError(null);
    setNotice(null);
    try {
      await govApi.adminUpdateUser(editTarget.id, {
        role: editRole,
        jurisdiction: {
          state: editJur.state.trim(),
          district: editJur.district.trim() || undefined,
          mandal: editJur.mandal.trim() || undefined,
          village: editJur.village.trim() || undefined,
        },
      });
      setNotice(`Updated role/jurisdiction for '${editTarget.officer_id}'.`);
      setEditTarget(null);
      await loadData();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to update officer.");
    }
  };

  const handleAutoResetPassword = async (target: GovUser) => {
    setError(null);
    setNotice(null);
    try {
      const res = await govApi.adminResetPassword(target.id);
      setIssuedCreds({
        title: "Temporary Password Regenerated",
        officer_id: res.officer_id,
        temporary_password: res.temporary_password,
        note: "All active sessions were revoked. Officer must change this password on next login.",
      });
      setNotice(res.message);
      await loadData();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Password reset failed.");
    }
  };

  if (loading) return <div className="rounded-xl border border-slate-200 bg-white"><GovTableSkeleton rows={7} /></div>;

  return (
    <div className="space-y-6">
      <GovPageHeader
        breadcrumbs={[
          { label: "Dashboard", to: "/gov/state-hq" },
          { label: "User Management" },
        ]}
        title="Officer Identity & Jurisdiction Management"
        badge={`${users.length} account${users.length === 1 ? "" : "s"}`}
        subtitle="System generates unique Officer User IDs and CSPRNG temporary passwords. Duplicate officer names are supported; accounts require unique verified email & service ID."
        actions={
          !isJudge ? (
            <button
              type="button"
              onClick={() => setShowCreate((v) => !v)}
              className="btn-primary text-xs shrink-0"
            >
              <UserPlus className="h-4 w-4" />
              {showCreate ? "Close Form" : "Register New Officer"}
            </button>
          ) : (
            <span className="rounded-full border border-amber-300 bg-amber-50 px-3 py-1 text-[11px] font-semibold text-amber-800 shrink-0">
              Judge Account • Read-Only
            </span>
          )
        }
      />

      {isJudge && (
        <div className="rounded-lg border border-amber-200 bg-amber-50/70 px-4 py-3 text-xs text-amber-900">
          Judge demo accounts can view officers and roles, but creating, editing, enabling,
          disabling, or resetting user accounts is disabled (server-enforced 403).
        </div>
      )}

      {error && <ErrorAlert message={error} />}
      {notice && (
        <GovToastBanner type="success" message={notice} onDismiss={() => setNotice(null)} />
      )}

      {/* Create Officer Form */}
      {showCreate && (
        <form onSubmit={handleCreate} className="panel p-5 space-y-4 border-blue-200">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <h2 className="text-sm font-bold text-slate-900">Register Government Officer</h2>
              <p className="text-[11px] text-slate-500">
                User ID and temporary password are generated automatically by the server.
              </p>
            </div>
            <span className="inline-flex items-center rounded-md bg-blue-50 border border-blue-200 px-2.5 py-1 font-mono text-xs font-bold text-blue-800">
              ID Format: {previewIdFormat(form.role, form.state, form.district)}
            </span>
          </div>
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3.5 text-xs">
            <div>
              <label className="form-label">Officer Full Name</label>
              <input
                className="form-input"
                value={form.full_name}
                onChange={(e) => setForm({ ...form, full_name: e.target.value })}
                placeholder="Duplicate names allowed"
                required
              />
            </div>
            <div>
              <label className="form-label">Official Email (Unique)</label>
              <input
                type="email"
                className="form-input"
                value={form.email}
                onChange={(e) => setForm({ ...form, email: e.target.value })}
                placeholder="officer@gov.in"
                required
              />
            </div>
            <div>
              <label className="form-label">Identity Verification Ref (HRMS / Service ID)</label>
              <input
                className="form-input font-mono"
                value={form.identity_ref}
                onChange={(e) => setForm({ ...form, identity_ref: e.target.value })}
                placeholder="e.g., AP-REV-2026-1042"
                required
              />
              <p className="text-[10px] text-slate-400 mt-1">
                Stored only as SHA-256 hash to prevent duplicate accounts.
              </p>
            </div>
            <div>
              <label className="form-label">Designation / Role</label>
              <select
                className="form-input"
                value={form.role}
                onChange={(e) => setForm({ ...form, role: e.target.value as GovRoleCode })}
              >
                {roles.map((r) => (
                  <option key={r.code} value={r.code}>
                    {r.code} — {r.name}
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label className="form-label">State</label>
              <input
                className="form-input"
                value={form.state}
                onChange={(e) => setForm({ ...form, state: e.target.value })}
                required
              />
            </div>
            <div>
              <label className="form-label">District</label>
              <input
                className="form-input"
                value={form.district}
                onChange={(e) => setForm({ ...form, district: e.target.value })}
                placeholder="e.g., YSR"
                required={form.role === "VRO" || form.role === "MRO"}
              />
            </div>
            <div>
              <label className="form-label">Mandal (for MRO / VRO)</label>
              <input
                className="form-input"
                value={form.mandal}
                onChange={(e) => setForm({ ...form, mandal: e.target.value })}
              />
            </div>
            <div>
              <label className="form-label">Village (for VRO)</label>
              <input
                className="form-input"
                value={form.village}
                onChange={(e) => setForm({ ...form, village: e.target.value })}
              />
            </div>
            <div className="flex items-end pb-1.5">
              <label className="inline-flex items-center gap-2 text-xs text-slate-700 cursor-pointer">
                <input
                  type="checkbox"
                  checked={form.activate_immediately}
                  onChange={(e) => setForm({ ...form, activate_immediately: e.target.checked })}
                />
                Activate account immediately (otherwise Pending Activation)
              </label>
            </div>
          </div>
          <button type="submit" className="btn-primary text-xs">
            Generate Unique Officer ID &amp; Temp Password
          </button>
        </form>
      )}

      {/* Officers Table */}
      <div className="panel">
        <div className="panel-header">
          <h2 className="text-sm font-bold text-slate-900">
            Officer Identity Directory ({users.length})
          </h2>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-xs text-left">
            <thead className="bg-slate-50 text-slate-500 uppercase tracking-wider border-b border-slate-200">
              <tr>
                <th className="px-4 py-3">Unique Officer ID</th>
                <th className="px-4 py-3">Officer Name &amp; Email</th>
                <th className="px-4 py-3">Designation</th>
                <th className="px-4 py-3">Jurisdiction</th>
                <th className="px-4 py-3">Status</th>
                <th className="px-4 py-3">Last Login</th>
                <th className="px-4 py-3 text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {users.map((u) => {
                const j = u.jurisdictions[0];
                const jText = [
                  u.state || j?.state,
                  u.district ?? j?.district,
                  u.mandal ?? j?.mandal,
                  u.village ?? j?.village,
                ]
                  .filter(Boolean)
                  .join(" / ");
                const isSelf = currentAdmin?.id === u.id;
                const statusClass =
                  STATUS_BADGE[u.account_status] || "bg-slate-100 text-slate-700 border-slate-200";
                return (
                  <tr key={u.id} className="hover:bg-slate-50">
                    <td className="px-4 py-3 whitespace-nowrap">
                      <p className="font-mono font-bold text-blue-700">
                        {u.officer_id}{" "}
                        {isSelf && <span className="text-[10px] text-slate-500 font-sans">(You)</span>}
                      </p>
                      {u.identity_ref_masked && (
                        <p className="font-mono text-[10px] text-slate-400">
                          Ref: {u.identity_ref_masked}
                        </p>
                      )}
                    </td>
                    <td className="px-4 py-3">
                      <p className="font-semibold text-slate-900">{u.full_name}</p>
                      <p className="text-slate-500">{u.email}</p>
                    </td>
                    <td className="px-4 py-3">
                      <span className="inline-block rounded bg-blue-50 border border-blue-200 px-2 py-0.5 font-mono text-[10px] font-bold text-blue-800">
                        {u.role}
                      </span>
                    </td>
                    <td className="px-4 py-3 text-slate-600">{jText || "Unassigned"}</td>
                    <td className="px-4 py-3 whitespace-nowrap">
                      <span
                        className={`inline-block rounded-full border px-2 py-0.5 text-[10px] font-bold ${statusClass}`}
                      >
                        {u.account_status}
                      </span>
                      {u.must_change_password && (
                        <p className="text-[10px] text-amber-700 mt-0.5 font-medium">
                          PW change pending
                        </p>
                      )}
                    </td>
                    <td className="px-4 py-3 text-slate-500 whitespace-nowrap">
                      {formatDateTime(u.last_login_at)}
                    </td>
                    <td className="px-4 py-3 text-right space-x-1.5 whitespace-nowrap">
                      {isJudge ? (
                        <span className="text-[11px] text-slate-400">Read-only</span>
                      ) : (
                        <>
                      <button
                        type="button"
                        onClick={() => {
                          setEditTarget(u);
                          setEditRole(u.role);
                          setEditJur({
                            state: u.state || j?.state || "Telangana",
                            district: u.district ?? j?.district ?? "",
                            mandal: u.mandal ?? j?.mandal ?? "",
                            village: u.village ?? j?.village ?? "",
                          });
                        }}
                        className="rounded border border-slate-300 px-2 py-1 text-[11px] font-medium hover:bg-slate-100"
                      >
                        Edit
                      </button>
                      <button
                        type="button"
                        onClick={() => handleAutoResetPassword(u)}
                        className="inline-flex items-center gap-1 rounded border border-slate-300 px-2 py-1 text-[11px] font-medium hover:bg-slate-100"
                      >
                        <KeyRound className="h-3 w-3" /> Reset PW
                      </button>
                      {u.account_status !== "ACTIVE" ? (
                        <button
                          type="button"
                          onClick={() => handleActivate(u)}
                          className="inline-flex items-center gap-1 rounded border border-emerald-300 bg-emerald-50 px-2 py-1 text-[11px] font-semibold text-emerald-700 hover:bg-emerald-100"
                        >
                          <UserCheck className="h-3 w-3" /> Activate
                        </button>
                      ) : (
                        <button
                          type="button"
                          onClick={() => setDeactivateTarget(u)}
                          className="rounded border border-red-200 px-2 py-1 text-[11px] font-medium text-red-700 hover:bg-red-50"
                        >
                          Deactivate
                        </button>
                      )}
                        </>
                      )}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </div>

      {/* Role Permissions Matrix */}
      <div className="panel">
        <div className="panel-header">
          <h2 className="text-sm font-bold text-slate-900 flex items-center gap-1.5">
            <ShieldCheck className="h-4 w-4 text-blue-600" />
            Role Permissions Matrix
          </h2>
        </div>
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4 p-5">
          {roles.map((r) => (
            <div key={r.code} className="rounded-lg border border-slate-200 bg-slate-50 p-4 space-y-2">
              <div className="flex items-center justify-between gap-2">
                <p className="text-xs font-bold text-slate-900">{r.name}</p>
                <span className="font-mono text-[10px] rounded bg-white border border-slate-200 px-2 py-0.5 font-semibold">
                  Level {r.hierarchy_level}
                </span>
              </div>
              <p className="text-[11px] text-slate-600">{r.description}</p>
              <div className="flex flex-wrap gap-1 pt-1">
                {r.permissions.map((perm) => (
                  <span
                    key={perm}
                    className="rounded bg-blue-100/80 px-1.5 py-0.5 font-mono text-[10px] text-blue-900"
                  >
                    {perm}
                  </span>
                ))}
              </div>
            </div>
          ))}
        </div>
      </div>

      {/* One-Time Generated Officer Credentials Modal */}
      {issuedCreds && (
        <div className="fixed inset-0 z-50 bg-slate-950/75 flex items-center justify-center p-4">
          <div className="w-full max-w-md bg-white rounded-2xl p-6 space-y-4 shadow-2xl border border-blue-200">
            <div className="flex items-center justify-between">
              <h3 className="text-base font-bold text-slate-900">{issuedCreds.title}</h3>
              <button type="button" onClick={() => setIssuedCreds(null)}>
                <X className="h-4 w-4 text-slate-500" />
              </button>
            </div>
            <p className="text-xs text-amber-800 bg-amber-50 border border-amber-200 rounded-lg p-3">
              {issuedCreds.note}
            </p>
            <div className="space-y-3 text-xs">
              <div className="rounded-lg bg-slate-50 border border-slate-200 p-3 flex items-center justify-between gap-2">
                <div>
                  <p className="text-[10px] font-semibold uppercase text-slate-500">Unique Officer ID</p>
                  <p className="font-mono text-sm font-bold text-blue-700 mt-0.5">
                    {issuedCreds.officer_id}
                  </p>
                </div>
                <button
                  type="button"
                  onClick={() => copyValue("id", issuedCreds.officer_id)}
                  className="btn-secondary text-[11px] px-2.5 py-1"
                >
                  <Copy className="h-3 w-3" /> {copiedField === "id" ? "Copied" : "Copy"}
                </button>
              </div>
              <div className="rounded-lg bg-slate-50 border border-slate-200 p-3 flex items-center justify-between gap-2">
                <div>
                  <p className="text-[10px] font-semibold uppercase text-slate-500">
                    Temporary Password
                  </p>
                  <p className="font-mono text-sm font-bold text-slate-900 mt-0.5">
                    {issuedCreds.temporary_password}
                  </p>
                </div>
                <button
                  type="button"
                  onClick={() => copyValue("pw", issuedCreds.temporary_password)}
                  className="btn-secondary text-[11px] px-2.5 py-1"
                >
                  <Copy className="h-3 w-3" /> {copiedField === "pw" ? "Copied" : "Copy"}
                </button>
              </div>
            </div>
            <button
              type="button"
              onClick={() => setIssuedCreds(null)}
              className="btn-primary w-full text-xs"
            >
              Done — I Have Saved These Credentials
            </button>
          </div>
        </div>
      )}

      {/* Edit Role / Jurisdiction Modal */}
      {editTarget && (
        <div className="fixed inset-0 z-50 bg-slate-950/70 flex items-center justify-center p-4">
          <form onSubmit={handleSaveEdit} className="w-full max-w-md bg-white rounded-xl p-5 space-y-3 shadow-2xl">
            <div className="flex items-center justify-between">
              <h3 className="text-sm font-bold">Edit {editTarget.officer_id}</h3>
              <button type="button" onClick={() => setEditTarget(null)}>
                <X className="h-4 w-4 text-slate-500" />
              </button>
            </div>
            <div>
              <label className="form-label">Role</label>
              <select
                className="form-input text-xs"
                value={editRole}
                onChange={(e) => setEditRole(e.target.value)}
              >
                {roles.map((r) => (
                  <option key={r.code} value={r.code}>
                    {r.code}
                  </option>
                ))}
              </select>
            </div>
            <div className="grid grid-cols-2 gap-2 text-xs">
              <div>
                <label className="form-label">State</label>
                <input
                  className="form-input text-xs"
                  value={editJur.state}
                  onChange={(e) => setEditJur({ ...editJur, state: e.target.value })}
                  required
                />
              </div>
              <div>
                <label className="form-label">District</label>
                <input
                  className="form-input text-xs"
                  value={editJur.district}
                  onChange={(e) => setEditJur({ ...editJur, district: e.target.value })}
                />
              </div>
              <div>
                <label className="form-label">Mandal</label>
                <input
                  className="form-input text-xs"
                  value={editJur.mandal}
                  onChange={(e) => setEditJur({ ...editJur, mandal: e.target.value })}
                />
              </div>
              <div>
                <label className="form-label">Village</label>
                <input
                  className="form-input text-xs"
                  value={editJur.village}
                  onChange={(e) => setEditJur({ ...editJur, village: e.target.value })}
                />
              </div>
            </div>
            <div className="flex justify-end gap-2 pt-2">
              <button type="button" onClick={() => setEditTarget(null)} className="btn-secondary text-xs">
                Cancel
              </button>
              <button type="submit" className="btn-primary text-xs">
                Save Changes
              </button>
            </div>
          </form>
        </div>
      )}
      <GovConfirmModal
        open={Boolean(deactivateTarget)}
        title="Deactivate Officer Account"
        description={`Deactivate ${deactivateTarget?.officer_id} (${deactivateTarget?.full_name})? All active sessions for this officer will be revoked immediately.`}
        confirmLabel="Deactivate Account"
        confirmVariant="danger"
        busy={confirmBusy}
        onConfirm={() => deactivateTarget && handleDeactivate(deactivateTarget)}
        onCancel={() => setDeactivateTarget(null)}
      />
    </div>
  );
};
