import React, { useState } from "react";
import { useNavigate } from "react-router-dom";
import { AlertTriangle, Eye, EyeOff, KeyRound, LogOut, ShieldCheck } from "lucide-react";
import { useGovAuth } from "../../context/GovAuthContext";
import { govApi } from "../../services/govApi";

export const GovChangePasswordPage: React.FC = () => {
  const navigate = useNavigate();
  const { user, refreshSession, logout } = useGovAuth();

  const [currentPassword, setCurrentPassword] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [showPw, setShowPw] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  if (!user) return null;

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    if (newPassword !== confirmPassword) {
      setError("New password and confirm password do not match.");
      return;
    }
    setSubmitting(true);
    try {
      const res = await govApi.changePassword(currentPassword, newPassword);
      await refreshSession();
      navigate(res.redirect_to, { replace: true });
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to update password.");
    } finally {
      setSubmitting(false);
    }
  };

  const handleLogout = async () => {
    await logout();
    navigate("/login", { replace: true });
  };

  return (
    <div className="min-h-screen bg-[#020c22] flex items-center justify-center p-4">
      <div className="w-full max-w-md rounded-2xl bg-white shadow-2xl border border-blue-400/20 overflow-hidden">
        <div className="bg-[#031029] text-white px-6 py-5 flex items-center justify-between gap-3">
          <div className="flex items-center gap-3">
            <div className="h-10 w-10 rounded-lg bg-gradient-to-br from-cyan-400 to-blue-600 flex items-center justify-center">
              <KeyRound className="h-5 w-5 text-white" />
            </div>
            <div>
              <h1 className="text-base font-bold leading-tight">Password Change Required</h1>
              <p className="text-xs font-mono text-cyan-300 mt-0.5">{user.officer_id}</p>
            </div>
          </div>
          <button
            type="button"
            onClick={handleLogout}
            className="text-slate-300 hover:text-white p-1.5"
            title="Sign Out"
          >
            <LogOut className="h-4 w-4" />
          </button>
        </div>

        <form onSubmit={handleSubmit} className="p-6 space-y-4">
          <div className="rounded-lg border border-amber-200 bg-amber-50 p-3 text-xs text-amber-900">
            Welcome, <strong>{user.full_name}</strong> ({user.role_name}). For security, you must
            replace your temporary password before accessing the dashboard.
          </div>

          {error && (
            <div className="rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-xs text-red-700 flex items-start gap-2">
              <AlertTriangle className="h-4 w-4 shrink-0 mt-0.5" />
              <span>{error}</span>
            </div>
          )}

          <div>
            <label className="form-label">Temporary / Current Password</label>
            <div className="relative">
              <input
                type={showPw ? "text" : "password"}
                className="form-input pr-10"
                value={currentPassword}
                onChange={(e) => setCurrentPassword(e.target.value)}
                required
              />
              <button
                type="button"
                onClick={() => setShowPw((p) => !p)}
                className="absolute right-2.5 top-2.5 text-slate-500 hover:text-slate-800"
              >
                {showPw ? <EyeOff className="h-4 w-4" /> : <Eye className="h-4 w-4" />}
              </button>
            </div>
          </div>

          <div>
            <label className="form-label">New Strong Password</label>
            <input
              type={showPw ? "text" : "password"}
              className="form-input"
              placeholder="8+ chars, upper, lower, digit, symbol"
              value={newPassword}
              onChange={(e) => setNewPassword(e.target.value)}
              required
            />
          </div>

          <div>
            <label className="form-label">Confirm New Password</label>
            <input
              type={showPw ? "text" : "password"}
              className="form-input"
              value={confirmPassword}
              onChange={(e) => setConfirmPassword(e.target.value)}
              required
            />
          </div>

          <button type="submit" disabled={submitting} className="btn-primary w-full py-2.5">
            <ShieldCheck className="h-4 w-4" />
            {submitting ? "Updating Password..." : "Save Password & Continue"}
          </button>
        </form>
      </div>
    </div>
  );
};
