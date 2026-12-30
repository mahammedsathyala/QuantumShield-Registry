import React, { useEffect, useRef, useState } from "react";
import { Link, NavLink, Outlet, useLocation, useNavigate } from "react-router-dom";
import {
  BarChart3,
  Bell,
  ChevronDown,
  ClipboardCheck,
  FilePlus2,
  FolderOpen,
  History,
  LayoutDashboard,
  LogOut,
  Menu,
  PanelLeftClose,
  PanelLeftOpen,
  Search,
  Settings,
  ShieldCheck,
  Building2,
  UserCircle2,
  Users,
  X,
} from "lucide-react";
import { useGovAuth } from "../context/GovAuthContext";
import { getRoleDashboardPath, govApi, type GovNotification } from "../services/govApi";
import { formatDateTime } from "../utils/format";

function getPageTitle(pathname: string, roleName: string): string {
  if (pathname.startsWith("/gov/registry")) return "Property Registry";
  if (pathname.startsWith("/gov/register")) return "New Property Registration";
  if (pathname.startsWith("/gov/properties/")) return "Property Record Details";
  if (pathname.startsWith("/gov/verification")) return "Verification Management";
  if (pathname.startsWith("/gov/documents")) return "Document Management";
  if (pathname.startsWith("/gov/reports")) return "Reports & Analytics";
  if (pathname.startsWith("/gov/notifications")) return "Notifications & Activity";
  if (pathname.startsWith("/gov/audit")) return "Audit Logs";
  if (pathname.startsWith("/gov/admin/users")) return "User & Officer Management";
  if (pathname.startsWith("/gov/settings")) return "Profile & Account Settings";
  return `${roleName} Dashboard`;
}

export const GovLayout: React.FC = () => {
  const { user, unreadNotifications, logout, refreshSession } = useGovAuth();
  const navigate = useNavigate();
  const location = useLocation();

  const [collapsed, setCollapsed] = useState(false);
  const [mobileOpen, setMobileOpen] = useState(false);
  const [notifOpen, setNotifOpen] = useState(false);
  const [profileOpen, setProfileOpen] = useState(false);
  const [notifications, setNotifications] = useState<GovNotification[]>([]);
  const [globalSearch, setGlobalSearch] = useState("");

  const notifRef = useRef<HTMLDivElement>(null);
  const profileRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const onOutside = (e: MouseEvent) => {
      if (notifRef.current && !notifRef.current.contains(e.target as Node)) setNotifOpen(false);
      if (profileRef.current && !profileRef.current.contains(e.target as Node)) setProfileOpen(false);
    };
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        setNotifOpen(false);
        setProfileOpen(false);
        setMobileOpen(false);
      }
    };
    document.addEventListener("mousedown", onOutside);
    document.addEventListener("keydown", onKey);
    return () => {
      document.removeEventListener("mousedown", onOutside);
      document.removeEventListener("keydown", onKey);
    };
  }, []);

  if (!user) return null;

  const dashboardPath = getRoleDashboardPath(user.role);
  const jur = user.jurisdictions[0];
  const jurParts = [
    user.state || jur?.state,
    user.district ?? jur?.district,
    user.mandal ?? jur?.mandal,
    user.village ?? jur?.village,
  ].filter(Boolean);
  const jurText = jurParts.length > 0 ? jurParts.join(" / ") : "Statewide";
  const pageTitle = getPageTitle(location.pathname, user.role_name);

  const canCreate = user.permissions.includes("property.create");
  const canAudit = user.permissions.includes("audit.view");
  const canManageUsers = user.permissions.includes("users.manage");

  const navItems: Array<{
    to: string;
    label: string;
    icon: React.FC<{ className?: string }>;
    badge?: number;
  }> = [
    { to: dashboardPath, label: "Dashboard", icon: LayoutDashboard },
    { to: "/gov/registry", label: "Property Registry", icon: Building2 },
    ...(canCreate
      ? [{ to: "/gov/register", label: "New Registration", icon: FilePlus2 }]
      : []),
    { to: "/gov/verification", label: "Verification", icon: ClipboardCheck },
    { to: "/gov/documents", label: "Documents", icon: FolderOpen },
    { to: "/gov/reports", label: "Reports & Analytics", icon: BarChart3 },
    {
      to: "/gov/notifications",
      label: "Notifications",
      icon: Bell,
      badge: unreadNotifications > 0 ? unreadNotifications : undefined,
    },
    ...(canAudit ? [{ to: "/gov/audit", label: "Audit Logs", icon: History }] : []),
    ...(canManageUsers ? [{ to: "/gov/admin/users", label: "User Management", icon: Users }] : []),
    { to: "/gov/settings", label: "Settings", icon: Settings },
  ];

  const handleOpenNotifications = async () => {
    setProfileOpen(false);
    const next = !notifOpen;
    setNotifOpen(next);
    if (next) {
      try {
        const res = await govApi.listNotifications();
        setNotifications(res.notifications);
      } catch {
        // ignore transient error
      }
    }
  };

  const handleMarkRead = async (id: number) => {
    try {
      await govApi.markNotificationRead(id);
      setNotifications((prev) => prev.map((n) => (n.id === id ? { ...n, is_read: true } : n)));
      await refreshSession();
    } catch {
      // ignore
    }
  };

  const handleGlobalSearchSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    const q = globalSearch.trim();
    navigate(q ? `/gov/registry?q=${encodeURIComponent(q)}` : "/gov/registry");
    setMobileOpen(false);
  };

  const handleLogout = async () => {
    await logout();
    navigate("/login", { replace: true });
  };

  const initials = user.full_name
    .split(" ")
    .filter(Boolean)
    .slice(0, 2)
    .map((p) => p[0]?.toUpperCase())
    .join("");

  return (
    <div className="min-h-screen flex bg-[#f4f6fa] text-slate-900">
      {/* Mobile Sidebar Backdrop */}
      {mobileOpen && (
        <div
          className="fixed inset-0 z-30 bg-slate-950/60 backdrop-blur-[1px] lg:hidden"
          onClick={() => setMobileOpen(false)}
          aria-hidden="true"
        />
      )}

      {/* Left Collapsible Enterprise Sidebar */}
      <aside
        className={`fixed inset-y-0 left-0 z-40 bg-[#071834] text-slate-200 flex flex-col border-r border-slate-800/80 transition-all duration-200 lg:sticky lg:top-0 lg:h-screen shrink-0 ${
          mobileOpen ? "translate-x-0" : "-translate-x-full lg:translate-x-0"
        } ${collapsed ? "lg:w-[74px] w-[264px]" : "w-[264px]"}`}
      >
        {/* Brand Header */}
        <div className="h-16 px-4 border-b border-white/10 flex items-center justify-between gap-2">
          <Link
            to={dashboardPath}
            className={`flex items-center gap-2.5 min-w-0 ${collapsed ? "lg:justify-center lg:w-full" : ""}`}
            title="QuantumShield Registry"
          >
            <div className="h-9 w-9 rounded-lg bg-gradient-to-br from-blue-500 to-indigo-600 flex items-center justify-center shrink-0 shadow-md">
              <ShieldCheck className="h-5 w-5 text-white" />
            </div>
            <div className={`min-w-0 ${collapsed ? "lg:hidden" : ""}`}>
              <p className="text-sm font-bold text-white leading-none truncate">QuantumShield</p>
              <p className="text-[10px] font-semibold uppercase tracking-widest text-sky-300 mt-1 truncate">
                Gov Registry Portal
              </p>
            </div>
          </Link>
          <button
            type="button"
            onClick={() => setMobileOpen(false)}
            className="lg:hidden text-slate-400 hover:text-white p-1"
            aria-label="Close sidebar"
          >
            <X className="h-5 w-5" />
          </button>
        </div>

        {/* Navigation Links */}
        <nav className="flex-1 overflow-y-auto px-2.5 py-4 space-y-1" aria-label="Main navigation">
          {navItems.map(({ to, label, icon: Icon, badge }) => (
            <NavLink
              key={to}
              to={to}
              title={collapsed ? label : undefined}
              onClick={() => setMobileOpen(false)}
              className={({ isActive }) =>
                `relative flex items-center gap-3 px-3 py-2.5 rounded-lg text-[13px] font-medium transition-colors ${
                  collapsed ? "lg:justify-center lg:px-0" : ""
                } ${
                  isActive
                    ? "bg-blue-600 text-white shadow-sm"
                    : "text-slate-300 hover:bg-white/10 hover:text-white"
                }`
              }
            >
              <Icon className="h-4 w-4 shrink-0" />
              <span className={`truncate flex-1 ${collapsed ? "lg:hidden" : ""}`}>{label}</span>
              {badge !== undefined && (
                <span
                  className={`rounded-full bg-red-500 px-1.5 py-0.5 text-[10px] font-bold text-white leading-none ${
                    collapsed ? "lg:absolute lg:top-1 lg:right-1 lg:px-1" : ""
                  }`}
                >
                  {badge}
                </span>
              )}
            </NavLink>
          ))}

          <div className={`pt-4 mt-4 border-t border-white/10 space-y-1 ${collapsed ? "lg:pt-3" : ""}`}>
            <Link
              to="/dashboard"
              title="PQC Crypto & Verify Console"
              className={`flex items-center gap-3 px-3 py-2 rounded-lg text-xs text-slate-400 hover:bg-white/10 hover:text-white transition-colors ${
                collapsed ? "lg:justify-center lg:px-0" : ""
              }`}
            >
              <ShieldCheck className="h-4 w-4 shrink-0 text-cyan-400" />
              <span className={`truncate ${collapsed ? "lg:hidden" : ""}`}>PQC Crypto Console</span>
            </Link>
          </div>
        </nav>

        {/* Collapse Button & Footer */}
        <div className="border-t border-white/10 p-2.5 space-y-2">
          <button
            type="button"
            onClick={() => setCollapsed((v) => !v)}
            className="hidden lg:flex w-full items-center justify-center gap-2 rounded-lg px-2.5 py-2 text-xs text-slate-400 hover:bg-white/10 hover:text-white transition-colors"
            aria-label={collapsed ? "Expand sidebar" : "Collapse sidebar"}
          >
            {collapsed ? (
              <PanelLeftOpen className="h-4 w-4" />
            ) : (
              <>
                <PanelLeftClose className="h-4 w-4" />
                <span>Collapse Sidebar</span>
              </>
            )}
          </button>
          <button
            type="button"
            onClick={handleLogout}
            title="Sign Out"
            className={`w-full flex items-center justify-center gap-2 rounded-lg border border-red-400/25 bg-red-500/10 px-3 py-2 text-xs font-semibold text-red-200 hover:bg-red-500/20 transition-colors ${
              collapsed ? "lg:px-0" : ""
            }`}
          >
            <LogOut className="h-3.5 w-3.5 shrink-0" />
            <span className={collapsed ? "lg:hidden" : ""}>Sign Out</span>
          </button>
        </div>
      </aside>

      {/* Right Content Shell */}
      <div className="flex-1 flex flex-col min-w-0">
        {/* Top Enterprise Navigation Bar */}
        <header className="h-16 bg-white border-b border-slate-200/90 px-4 sm:px-6 lg:px-8 flex items-center justify-between gap-4 sticky top-0 z-20">
          <div className="flex items-center gap-3 min-w-0">
            <button
              type="button"
              onClick={() => setMobileOpen(true)}
              className="lg:hidden p-2 rounded-lg text-slate-600 hover:bg-slate-100"
              aria-label="Open menu"
            >
              <Menu className="h-5 w-5" />
            </button>
            <div className="min-w-0">
              <p className="text-sm sm:text-base font-bold text-slate-900 truncate leading-tight">
                {pageTitle}
              </p>
              <p className="hidden sm:block text-[11px] text-slate-500 truncate">
                {jurText}
              </p>
            </div>
          </div>

          {/* Center Global Search */}
          <form
            onSubmit={handleGlobalSearchSubmit}
            className="hidden md:flex items-center relative flex-1 max-w-sm"
          >
            <Search className="h-4 w-4 text-slate-400 absolute left-3 pointer-events-none" />
            <input
              type="search"
              value={globalSearch}
              onChange={(e) => setGlobalSearch(e.target.value)}
              placeholder="Search registry ID, owner, survey..."
              aria-label="Global property search"
              className="w-full rounded-lg border border-slate-200 bg-slate-50 pl-9 pr-3 py-1.5 text-xs text-slate-800 placeholder:text-slate-400 focus:bg-white focus:border-blue-500 focus:outline-none focus:ring-2 focus:ring-blue-500/15 transition-all"
            />
          </form>

          {/* Right Utility Actions */}
          <div className="flex items-center gap-2 sm:gap-3 shrink-0">
            <span className="hidden xl:inline-flex items-center rounded-md border border-amber-200 bg-amber-50 px-2 py-1 text-[10px] font-semibold text-amber-800">
              Prototype • Not a Gov Portal
            </span>

            {/* Notification Bell */}
            <div className="relative" ref={notifRef}>
              <button
                type="button"
                onClick={handleOpenNotifications}
                className="relative p-2 rounded-lg border border-slate-200 text-slate-600 hover:bg-slate-100 transition-colors"
                aria-label="Notifications"
              >
                <Bell className="h-4 w-4" />
                {unreadNotifications > 0 && (
                  <span className="absolute -top-1 -right-1 h-4 min-w-[16px] rounded-full bg-red-600 px-1 text-[10px] font-bold text-white flex items-center justify-center">
                    {unreadNotifications}
                  </span>
                )}
              </button>

              {notifOpen && (
                <div className="absolute right-0 top-12 w-80 sm:w-96 rounded-xl border border-slate-200 bg-white shadow-xl z-50 overflow-hidden">
                  <div className="px-4 py-3 border-b border-slate-100 flex items-center justify-between">
                    <p className="text-xs font-bold text-slate-900">Notifications</p>
                    <Link
                      to="/gov/notifications"
                      onClick={() => setNotifOpen(false)}
                      className="text-[11px] font-semibold text-blue-600 hover:underline"
                    >
                      View all
                    </Link>
                  </div>
                  <div className="max-h-80 overflow-y-auto divide-y divide-slate-100">
                    {notifications.length === 0 ? (
                      <p className="p-4 text-xs text-slate-500 text-center">No notifications yet.</p>
                    ) : (
                      notifications.slice(0, 6).map((n) => (
                        <div
                          key={n.id}
                          className={`p-3.5 text-xs space-y-1 ${n.is_read ? "bg-white" : "bg-blue-50/50"}`}
                        >
                          <div className="flex items-start justify-between gap-2">
                            <p className="font-semibold text-slate-900">{n.title}</p>
                            {!n.is_read && (
                              <button
                                type="button"
                                onClick={() => handleMarkRead(n.id)}
                                className="text-[10px] font-semibold text-blue-600 hover:underline shrink-0"
                              >
                                Mark read
                              </button>
                            )}
                          </div>
                          <p className="text-slate-600 leading-relaxed">{n.message}</p>
                          <p className="text-[10px] text-slate-400">
                            {formatDateTime(n.created_at)}
                          </p>
                        </div>
                      ))
                    )}
                  </div>
                </div>
              )}
            </div>

            {/* Officer Profile Dropdown */}
            <div className="relative" ref={profileRef}>
              <button
                type="button"
                onClick={() => {
                  setNotifOpen(false);
                  setProfileOpen((v) => !v);
                }}
                className="flex items-center gap-2.5 rounded-lg border border-slate-200 bg-white pl-1.5 pr-2.5 py-1 hover:bg-slate-50 transition-colors"
              >
                <div className="h-8 w-8 rounded-md bg-[#0b1f44] text-white text-xs font-bold flex items-center justify-center shrink-0">
                  {initials || "GO"}
                </div>
                <div className="hidden sm:block text-left min-w-0 max-w-[160px]">
                  <p className="text-xs font-bold text-slate-900 truncate leading-tight">
                    {user.full_name}
                  </p>
                  <p className="text-[10px] text-slate-500 truncate">
                    {user.role_name}
                  </p>
                </div>
                <ChevronDown className="h-3.5 w-3.5 text-slate-400 hidden sm:block" />
              </button>

              {profileOpen && (
                <div className="absolute right-0 top-12 w-64 rounded-xl border border-slate-200 bg-white shadow-xl z-50 overflow-hidden">
                  <div className="px-4 py-3 bg-slate-50 border-b border-slate-100 space-y-0.5">
                    <p className="text-xs font-bold text-slate-900 truncate">{user.full_name}</p>
                    <p className="font-mono text-[11px] font-semibold text-blue-700">
                      {user.officer_id}
                    </p>
                    <p className="text-[11px] text-slate-600">{user.role_name}</p>
                    <p className="text-[10px] text-slate-500 pt-0.5 truncate">{jurText}</p>
                  </div>
                  <div className="p-1.5 text-xs">
                    <Link
                      to="/gov/settings"
                      onClick={() => setProfileOpen(false)}
                      className="flex items-center gap-2.5 rounded-lg px-3 py-2 text-slate-700 hover:bg-slate-100 font-medium"
                    >
                      <UserCircle2 className="h-4 w-4 text-slate-500" />
                      Profile &amp; Account Settings
                    </Link>
                    <button
                      type="button"
                      onClick={handleLogout}
                      className="w-full flex items-center gap-2.5 rounded-lg px-3 py-2 text-red-700 hover:bg-red-50 font-medium"
                    >
                      <LogOut className="h-4 w-4" />
                      Sign Out
                    </button>
                  </div>
                </div>
              )}
            </div>
          </div>
        </header>

        {/* Main Workspace Container */}
        <main className="flex-1 p-4 sm:p-6 lg:p-8 max-w-[1600px] w-full mx-auto min-w-0">
          <Outlet />
        </main>
      </div>
    </div>
  );
};
