import React, { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import {
  AlertTriangle,
  ArrowLeft,
  Building2,
  CheckCircle2,
  Eye,
  EyeOff,
  KeyRound,
  Landmark,
  Lock,
  MapPin,
  ShieldCheck,
} from "lucide-react";
import { useGovAuth } from "../context/GovAuthContext";
import {
  getRoleDashboardPath,
  govApi,
  GovApiError,
  type GovRoleCode,
} from "../services/govApi";

const ROLE_TABS: Array<{
  code: GovRoleCode;
  label: string;
  subtitle: string;
  placeholder: string;
  icon: React.FC<{ className?: string }>;
}> = [
  {
    code: "VRO",
    label: "VRO",
    subtitle: "Village Officer",
    placeholder: "e.g., VRO-HYD-0001",
    icon: MapPin,
  },
  {
    code: "MRO",
    label: "MRO",
    subtitle: "Mandal Officer",
    placeholder: "e.g., MRO-HYD-0001",
    icon: Building2,
  },
  {
    code: "DISTRICT_COLLECTOR",
    label: "Collector",
    subtitle: "District Review",
    placeholder: "e.g., DC-TS-0001",
    icon: Landmark,
  },
  {
    code: "STATE_HQ",
    label: "State HQ",
    subtitle: "State Monitoring",
    placeholder: "e.g., STATE-ADMIN-0001",
    icon: ShieldCheck,
  },
];

export const GovLoginPage: React.FC = () => {
  const navigate = useNavigate();
  const { user, login } = useGovAuth();

  const [mode, setMode] = useState<"login" | "forgot" | "reset">("login");
  const [selectedRole, setSelectedRole] = useState<GovRoleCode>("VRO");
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [info, setInfo] = useState<string | null>(null);

  // Forgot / Reset state
  const [resetEmail, setResetEmail] = useState("");
  const [empCode, setEmpCode] = useState("");
  const [resetToken, setResetToken] = useState("");
  const [verifyCode, setVerifyCode] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [demoPreview, setDemoPreview] = useState<{
    reset_token: string;
    verification_code: string;
    notice: string;
  } | null>(null);

  const activeRoleMeta = ROLE_TABS.find((r) => r.code === selectedRole) || ROLE_TABS[0];

  const handleRoleSelect = (role: GovRoleCode) => {
    setSelectedRole(role);
    setError(null);
    setInfo(null);
  };

  const handleLogin = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setInfo(null);
    if (!username.trim() || !password) {
      setError("Enter both Officer User ID and password.");
      return;
    }
    setSubmitting(true);
    try {
      const { redirectTo } = await login(username.trim(), password, selectedRole);
      navigate(redirectTo, { replace: true });
    } catch (err) {
      if (err instanceof GovApiError) {
        setError(err.message);
      } else {
        setError("Unable to reach authentication server. Please try again.");
      }
    } finally {
      setSubmitting(false);
    }
  };

  const handleForgot = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setInfo(null);
    setSubmitting(true);
    try {
      const res = await govApi.forgotPassword({
        officer_id: username.trim(),
        email: resetEmail.trim(),
        identity_ref: empCode.trim() || undefined,
      });
      setInfo(res.message);
      if (res.demo_reset_preview) {
        setDemoPreview(res.demo_reset_preview);
        setResetToken(res.demo_reset_preview.reset_token);
        setVerifyCode(res.demo_reset_preview.verification_code);
      }
      setMode("reset");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Identity verification failed.");
    } finally {
      setSubmitting(false);
    }
  };

  const handleReset = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setInfo(null);
    setSubmitting(true);
    try {
      const res = await govApi.resetPassword({
        reset_token: resetToken.trim(),
        verification_code: verifyCode.trim(),
        new_password: newPassword,
      });
      setInfo(res.message);
      setPassword("");
      setNewPassword("");
      setDemoPreview(null);
      setMode("login");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Password reset failed.");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="min-h-screen bg-[#020c22] text-white flex flex-col">
      {/* Top Bar */}
      <header className="border-b border-blue-500/20 bg-[#030f27]/90 px-4 sm:px-8 h-16 flex items-center justify-between">
        <Link to="/" className="flex items-center gap-2.5">
          <div className="h-9 w-9 rounded-lg bg-gradient-to-br from-cyan-400 to-blue-600 flex items-center justify-center">
            <ShieldCheck className="h-5 w-5 text-white" />
          </div>
          <div className="leading-tight">
            <p className="text-sm font-bold text-white">QuantumShield Registry</p>
            <p className="text-[10px] font-semibold uppercase tracking-widest text-sky-300">
              Revenue Governance Portal
            </p>
          </div>
        </Link>
        <div className="flex items-center gap-3">
          {user && (
            <Link
              to={getRoleDashboardPath(user.role)}
              className="text-xs font-semibold text-cyan-300 hover:underline"
            >
              Open Dashboard →
            </Link>
          )}
          <Link
            to="/"
            className="inline-flex items-center gap-1.5 rounded-lg border border-white/15 px-3 py-1.5 text-xs text-slate-200 hover:bg-white/10"
          >
            <ArrowLeft className="h-3.5 w-3.5" /> Home
          </Link>
        </div>
      </header>

      <main className="flex-1 flex items-center justify-center p-4 sm:p-8">
        <div className="w-full max-w-4xl grid grid-cols-1 lg:grid-cols-12 rounded-2xl overflow-hidden border border-blue-400/25 bg-[#051636] shadow-2xl shadow-blue-950/60">
          {/* Left Visual Panel (Clean) */}
          <div className="lg:col-span-5 relative flex flex-col justify-end p-7 min-h-[220px] lg:min-h-[480px]">
            <img
              src="/images/tabs/tab-login-auth.jpg"
              alt="Secure government portal authentication illustration"
              className="absolute inset-0 h-full w-full object-cover opacity-85"
            />
            <div
              className="absolute inset-0"
              style={{
                background:
                  "linear-gradient(180deg, rgba(3,16,41,0.25) 0%, rgba(3,16,41,0.72) 55%, rgba(2,12,34,0.96) 100%)",
              }}
            />
            <div className="relative z-10 space-y-2">
              <h1 className="text-2xl font-extrabold leading-tight text-white">
                Authorized Officer Access
              </h1>
              <p className="text-xs text-slate-200/90 leading-relaxed">
                Select your role and sign in to access your assigned land-record jurisdiction.
              </p>
              <p className="pt-2 text-[10px] text-amber-300/90 border-t border-white/15">
                Research prototype — NOT a government portal. Do not enter real government credentials.
              </p>
            </div>
          </div>

          {/* Right Form Panel */}
          <div className="lg:col-span-7 p-6 sm:p-9 bg-white text-slate-900 flex flex-col justify-center">
            {mode === "login" && (
              <form onSubmit={handleLogin} className="space-y-5">
                <div>
                  <h2 className="text-xl font-bold text-slate-900">Officer Sign In</h2>
                  <p className="text-xs text-slate-500 mt-0.5">
                    Choose your designation below to continue.
                  </p>
                </div>

                {/* Role Selection Tabs */}
                <div
                  role="tablist"
                  aria-label="Officer Role Selection"
                  className="grid grid-cols-2 sm:grid-cols-4 gap-2 rounded-xl bg-slate-100 p-1.5 border border-slate-200"
                >
                  {ROLE_TABS.map((role) => {
                    const Icon = role.icon;
                    const active = selectedRole === role.code;
                    return (
                      <button
                        key={role.code}
                        type="button"
                        role="tab"
                        aria-selected={active}
                        onClick={() => handleRoleSelect(role.code)}
                        className={`flex flex-col items-center justify-center rounded-lg px-2 py-2.5 text-center transition-all ${
                          active
                            ? "bg-blue-600 text-white shadow-sm"
                            : "text-slate-600 hover:bg-white hover:text-slate-900"
                        }`}
                      >
                        <Icon
                          className={`h-4 w-4 mb-1 ${active ? "text-cyan-200" : "text-slate-500"}`}
                        />
                        <span className="text-xs font-bold leading-none">{role.label}</span>
                        <span
                          className={`text-[10px] mt-1 leading-tight ${
                            active ? "text-blue-100" : "text-slate-400"
                          }`}
                        >
                          {role.subtitle}
                        </span>
                      </button>
                    );
                  })}
                </div>

                {error && (
                  <div className="rounded-lg border border-red-200 bg-red-50 px-3.5 py-2.5 text-xs text-red-700 flex items-start gap-2">
                    <AlertTriangle className="h-4 w-4 shrink-0 mt-0.5" />
                    <span>{error}</span>
                  </div>
                )}
                {info && (
                  <div className="rounded-lg border border-emerald-200 bg-emerald-50 px-3.5 py-2.5 text-xs text-emerald-800 flex items-start gap-2">
                    <CheckCircle2 className="h-4 w-4 shrink-0 mt-0.5" />
                    <span>{info}</span>
                  </div>
                )}

                <div>
                  <label htmlFor="gov-username" className="form-label">
                    Officer User ID
                  </label>
                  <input
                    id="gov-username"
                    type="text"
                    autoComplete="username"
                    className="form-input font-mono"
                    placeholder={activeRoleMeta.placeholder}
                    value={username}
                    onChange={(e) => setUsername(e.target.value)}
                    required
                  />
                </div>

                <div>
                  <div className="flex items-center justify-between mb-1">
                    <label htmlFor="gov-password" className="form-label mb-0">
                      Password
                    </label>
                    <button
                      type="button"
                      onClick={() => {
                        setError(null);
                        setInfo(null);
                        setMode("forgot");
                      }}
                      className="text-xs font-medium text-blue-600 hover:underline"
                    >
                      Forgot Password?
                    </button>
                  </div>
                  <div className="relative">
                    <input
                      id="gov-password"
                      type={showPassword ? "text" : "password"}
                      autoComplete="current-password"
                      className="form-input pr-10"
                      placeholder="Enter password"
                      value={password}
                      onChange={(e) => setPassword(e.target.value)}
                      required
                    />
                    <button
                      type="button"
                      onClick={() => setShowPassword((prev) => !prev)}
                      aria-label={showPassword ? "Hide password" : "Show password"}
                      className="absolute right-2.5 top-2.5 text-slate-500 hover:text-slate-800"
                    >
                      {showPassword ? <EyeOff className="h-4 w-4" /> : <Eye className="h-4 w-4" />}
                    </button>
                  </div>
                </div>

                <button
                  type="submit"
                  disabled={submitting}
                  className="btn-primary w-full py-2.5 text-sm font-semibold"
                >
                  <Lock className="h-4 w-4" />
                  {submitting
                    ? "Signing In..."
                    : `Sign In as ${activeRoleMeta.label}`}
                </button>
              </form>
            )}

            {mode === "forgot" && (
              <form onSubmit={handleForgot} className="space-y-4">
                <div>
                  <h2 className="text-xl font-bold text-slate-900 flex items-center gap-2">
                    <KeyRound className="h-5 w-5 text-blue-600" />
                    Reset Password
                  </h2>
                  <p className="text-xs text-slate-500 mt-1">
                    Verify your identity with your Officer User ID and official email.
                  </p>
                </div>
                {error && (
                  <div className="rounded-lg border border-red-200 bg-red-50 px-3.5 py-2.5 text-xs text-red-700">
                    {error}
                  </div>
                )}
                <div>
                  <label className="form-label">Officer User ID</label>
                  <input
                    className="form-input font-mono"
                    placeholder="e.g., VRO-YSR-0001"
                    value={username}
                    onChange={(e) => setUsername(e.target.value)}
                    required
                  />
                </div>
                <div>
                  <label className="form-label">Official Email</label>
                  <input
                    type="email"
                    className="form-input"
                    value={resetEmail}
                    onChange={(e) => setResetEmail(e.target.value)}
                    required
                  />
                </div>
                <div>
                  <label className="form-label">Service / Identity Ref (Optional)</label>
                  <input
                    className="form-input font-mono"
                    placeholder="e.g., TS-REV-0001"
                    value={empCode}
                    onChange={(e) => setEmpCode(e.target.value)}
                  />
                </div>
                <div className="flex gap-2.5">
                  <button type="submit" disabled={submitting} className="btn-primary flex-1">
                    {submitting ? "Verifying..." : "Verify & Continue"}
                  </button>
                  <button
                    type="button"
                    onClick={() => setMode("login")}
                    className="btn-secondary"
                  >
                    Cancel
                  </button>
                </div>
              </form>
            )}

            {mode === "reset" && (
              <form onSubmit={handleReset} className="space-y-4">
                <div>
                  <h2 className="text-xl font-bold text-slate-900">Set New Password</h2>
                  <p className="text-xs text-slate-500 mt-1">
                    Minimum 8 characters with uppercase, lowercase, number, and symbol.
                  </p>
                </div>
                {info && (
                  <div className="rounded-lg border border-emerald-200 bg-emerald-50 p-3 text-xs text-emerald-800">
                    {info}
                  </div>
                )}
                {demoPreview && (
                  <div className="rounded-lg border border-amber-200 bg-amber-50 p-3 text-[11px] text-amber-900 space-y-1">
                    <p className="font-semibold">{demoPreview.notice}</p>
                    <p className="font-mono break-all">Token: {demoPreview.reset_token}</p>
                    <p className="font-mono">Code: {demoPreview.verification_code}</p>
                  </div>
                )}
                {error && (
                  <div className="rounded-lg border border-red-200 bg-red-50 p-3 text-xs text-red-700">
                    {error}
                  </div>
                )}
                <div>
                  <label className="form-label">Reset Token</label>
                  <input
                    className="form-input font-mono text-xs"
                    value={resetToken}
                    onChange={(e) => setResetToken(e.target.value)}
                    required
                  />
                </div>
                <div>
                  <label className="form-label">6-Digit Verification Code</label>
                  <input
                    className="form-input font-mono"
                    value={verifyCode}
                    onChange={(e) => setVerifyCode(e.target.value)}
                    required
                  />
                </div>
                <div>
                  <label className="form-label">New Password</label>
                  <input
                    type="password"
                    className="form-input"
                    value={newPassword}
                    onChange={(e) => setNewPassword(e.target.value)}
                    required
                  />
                </div>
                <div className="flex gap-2.5">
                  <button type="submit" disabled={submitting} className="btn-primary flex-1">
                    {submitting ? "Updating..." : "Reset Password"}
                  </button>
                  <button
                    type="button"
                    onClick={() => setMode("login")}
                    className="btn-secondary"
                  >
                    Back to Login
                  </button>
                </div>
              </form>
            )}
          </div>
        </div>
      </main>
    </div>
  );
};
