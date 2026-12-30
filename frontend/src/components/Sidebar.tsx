import React from "react";
import { NavLink, Link } from "react-router-dom";
import { useGovAuth } from "../context/GovAuthContext";
import {
  Activity,
  ArrowRightLeft,
  Database,
  FilePlus2,
  Gauge,
  LayoutDashboard,
  Lock,
  QrCode,
  Settings,
  ShieldCheck,
  X,
} from "lucide-react";

export const NAV_ITEMS = [
  { to: "/dashboard", label: "Overview Dashboard", icon: LayoutDashboard, end: true },
  { to: "/register", label: "Land Registration", icon: FilePlus2 },
  { to: "/records", label: "Registry Records", icon: Database },
  { to: "/transfers", label: "Ownership Transfers", icon: ArrowRightLeft },
  { to: "/verify", label: "Record Verification", icon: ShieldCheck },
  { to: "/qr-verify", label: "QR Verification", icon: QrCode },
  { to: "/audit", label: "Audit Trail", icon: Activity },
  { to: "/crypto", label: "Cryptographic Security", icon: Lock },
  { to: "/benchmarks", label: "Performance Benchmark", icon: Gauge },
  { to: "/settings", label: "Settings", icon: Settings },
];

interface SidebarProps {
  open: boolean;
  onClose: () => void;
}

export const Sidebar: React.FC<SidebarProps> = ({ open, onClose }) => {
  const { user } = useGovAuth();
  const visibleItems = NAV_ITEMS.filter((item) => {
    if (item.to === "/register" && user && user.role !== "VRO") return false;
    return true;
  });
  return (
    <>
      {open && (
        <div
          className="fixed inset-0 z-30 bg-slate-950/60 lg:hidden"
          onClick={onClose}
          aria-hidden="true"
        />
      )}
      <aside
        className={`fixed inset-y-0 left-0 z-40 w-64 bg-navy-900 text-slate-200 flex flex-col border-r border-navy-700 transition-transform duration-200 lg:translate-x-0 lg:static lg:inset-auto ${
          open ? "translate-x-0" : "-translate-x-full"
        }`}
      >
        <div className="h-16 px-5 border-b border-navy-700 flex items-center justify-between">
          <Link to="/" className="flex items-center gap-2.5 hover:opacity-90 transition-opacity">
            <div className="h-9 w-9 rounded-lg bg-blue-600 flex items-center justify-center text-white shadow-sm">
              <ShieldCheck className="h-5 w-5" />
            </div>
            <div>
              <p className="text-sm font-bold tracking-tight text-white leading-none">
                QuantumShield
              </p>
              <p className="text-[10px] font-medium uppercase tracking-widest text-blue-300 mt-1">
                Land Title Registry
              </p>
            </div>
          </Link>
          <button
            type="button"
            onClick={onClose}
            className="lg:hidden text-slate-400 hover:text-white"
            aria-label="Close navigation"
          >
            <X className="h-5 w-5" />
          </button>
        </div>

        <nav className="flex-1 overflow-y-auto px-3 py-4 space-y-1">
          {visibleItems.map(({ to, label, icon: Icon, end }) => (
            <NavLink
              key={to}
              to={to}
              end={end}
              onClick={onClose}
              className={({ isActive }) =>
                `flex items-center gap-3 px-3 py-2.5 rounded-md text-sm font-medium transition-colors ${
                  isActive
                    ? "bg-blue-600 text-white shadow-sm"
                    : "text-slate-300 hover:bg-navy-800 hover:text-white"
                }`
              }
            >
              <Icon className="h-4 w-4 shrink-0" />
              <span className="truncate">{label}</span>
            </NavLink>
          ))}
        </nav>

        <div className="px-3 pb-3">
          <Link
            to="/login"
            onClick={onClose}
            className="flex items-center justify-center gap-2 rounded-md border border-blue-400/40 bg-blue-600/20 px-3 py-2 text-xs font-semibold text-blue-100 hover:bg-blue-600 hover:text-white transition-colors"
          >
            <Lock className="h-3.5 w-3.5" />
            Gov Officer Portal Login
          </Link>
        </div>

        <div className="p-4 border-t border-navy-700 bg-navy-950/60">
          <p className="text-[10px] font-semibold uppercase tracking-wider text-slate-400">
            QuantumShield Registry
          </p>
          <p className="text-[11px] text-slate-300 mt-1 font-mono">ML-DSA-65 • FIPS 204</p>
          <p className="text-[10px] text-slate-500 mt-1">Synthetic prototype only</p>
        </div>
      </aside>
    </>
  );
};
