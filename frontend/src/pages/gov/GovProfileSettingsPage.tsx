import React, { useState } from "react";
import { KeyRound, ShieldCheck, UserCircle2 } from "lucide-react";
import { GovPageHeader, GovToastBanner } from "../../components/gov/GovUiKit";
import { useGovAuth } from "../../context/GovAuthContext";
import { getRoleDashboardPath, govApi } from "../../services/govApi";

export const GovProfileSettingsPage: React.FC = () => {
  const { user, refreshSession } = useGovAuth();
  const [currentPassword, setCurrentPassword] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [saving, setSaving] = useState(false);
  const [toast, setToast] = useState<{ type: "success" | "error"; message: string } | null>(null);

  if (!user) return null;

  const jur = user.jurisdictions[0];
  const profileFields: Array<[string, string]> = [
    ["Officer Name", user.full_name],
    ["Unique Officer ID", user.officer_id],
    ["Designation", user.role_name],
    ["Official Email", user.email],
    ["State", user.state || jur?.state || "Telangana"],
    ["District", user.district ?? jur?.district ?? "All Districts (Statewide)"],
    ["Mandal", user.mandal ?? jur?.mandal ?? "All Mandals"],
    ["Village", user.village ?? jur?.village ?? "All Villages"],
    ["Account Status", user.account_status],
    ["Identity Verification Ref", user.identity_ref_masked || "Registered"],
  ];

  const handlePasswordChange = async (e: React.FormEvent) => {
    e.preventDefault();
    setToast(null);
    if (newPassword !== confirmPassword) {
      setToast({ type: "error", message: "New password and confirmation do not match." });
      return;
    }
    setSaving(true);
    try {
      const res = await govApi.changePassword(currentPassword, newPassword);
      setToast({ type: "success", message: res.message });
      setCurrentPassword("");
      setNewPassword("");
      setConfirmPassword("");
      await refreshSession();
    } catch (err) {
      setToast({ type: "error", message: err instanceof Error ? err.message : "Password update failed." });
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="space-y-6">
      <GovPageHeader
        breadcrumbs={[
          { label: "Dashboard", to: getRoleDashboardPath(user.role) },
          { label: "Profile & Settings" },
        ]}
        title="Officer Profile & Account Settings"
        badge={user.officer_id}
        subtitle="View your official designation, assigned jurisdiction, account status, and update your login password."
      />

      {toast && (
        <GovToastBanner
          type={toast.type}
          message={toast.message}
          onDismiss={() => setToast(null)}
        />
      )}

      <div className="grid grid-cols-1 xl:grid-cols-3 gap-6">
        {/* Officer Identity Details */}
        <div className="xl:col-span-2 rounded-xl border border-slate-200 bg-white shadow-sm overflow-hidden">
          <div className="px-6 py-4 border-b border-slate-200 flex items-center gap-2.5">
            <UserCircle2 className="h-5 w-5 text-blue-700" />
            <h2 className="text-sm font-bold text-slate-900">Officer Identity &amp; Jurisdiction</h2>
          </div>
          <dl className="p-6 grid grid-cols-1 sm:grid-cols-2 gap-4 text-xs">
            {profileFields.map(([label, val]) => (
              <div key={label} className="rounded-lg border border-slate-200 bg-slate-50/70 p-3.5">
                <dt className="text-[10px] font-semibold uppercase tracking-wider text-slate-500">
                  {label}
                </dt>
                <dd
                  className={`text-sm font-semibold text-slate-900 mt-1 break-words ${
                    label === "Unique Officer ID" ? "font-mono text-blue-700" : ""
                  }`}
                >
                  {val}
                </dd>
              </div>
            ))}
          </dl>
        </div>

        {/* Password Update Card */}
        <div className="rounded-xl border border-slate-200 bg-white shadow-sm overflow-hidden self-start">
          <div className="px-6 py-4 border-b border-slate-200 flex items-center gap-2.5">
            <KeyRound className="h-5 w-5 text-blue-700" />
            <h2 className="text-sm font-bold text-slate-900">Change Password</h2>
          </div>
          <form onSubmit={handlePasswordChange} className="p-6 space-y-4 text-xs">
            <div>
              <label className="form-label">Current Password</label>
              <input
                type="password"
                className="form-input text-xs"
                value={currentPassword}
                onChange={(e) => setCurrentPassword(e.target.value)}
                required
              />
            </div>
            <div>
              <label className="form-label">New Strong Password</label>
              <input
                type="password"
                className="form-input text-xs"
                placeholder="8+ chars, upper, lower, digit, symbol"
                value={newPassword}
                onChange={(e) => setNewPassword(e.target.value)}
                required
              />
            </div>
            <div>
              <label className="form-label">Confirm New Password</label>
              <input
                type="password"
                className="form-input text-xs"
                value={confirmPassword}
                onChange={(e) => setConfirmPassword(e.target.value)}
                required
              />
            </div>
            <button type="submit" disabled={saving} className="btn-primary w-full text-xs py-2.5">
              <ShieldCheck className="h-4 w-4" />
              {saving ? "Updating..." : "Update Password"}
            </button>
          </form>
        </div>
      </div>
    </div>
  );
};
