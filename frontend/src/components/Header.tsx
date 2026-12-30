import React, { useEffect, useState } from "react";
import { Menu, ShieldCheck } from "lucide-react";
import { useLocation } from "react-router-dom";
import { api } from "../services/api";
import { NAV_ITEMS } from "./Sidebar";

interface HeaderProps {
  onMenuClick: () => void;
}

export const Header: React.FC<HeaderProps> = ({ onMenuClick }) => {
  const { pathname } = useLocation();
  const [algoBadge, setAlgoBadge] = useState("ML-DSA-65 • FIPS 204");
  const [backendOk, setBackendOk] = useState<boolean | null>(null);

  useEffect(() => {
    api
      .getHealth()
      .then((res) => {
        setBackendOk(res.mldsa65_supported);
        setAlgoBadge(`${res.signature_algorithm} • ${res.hash_algorithm}`);
      })
      .catch(() => setBackendOk(false));
  }, []);

  const currentNav =
    NAV_ITEMS.find((item) => (item.end ? pathname === item.to : pathname.startsWith(item.to))) ||
    (pathname.startsWith("/records/")
      ? { label: "Record Details" }
      : { label: "QuantumShield Registry" });

  return (
    <header className="h-16 bg-white border-b border-slate-200 px-4 lg:px-8 flex items-center justify-between gap-4 sticky top-0 z-20">
      <div className="flex items-center gap-3 min-w-0">
        <button
          type="button"
          onClick={onMenuClick}
          className="lg:hidden p-2 rounded-md text-slate-600 hover:bg-slate-100"
          aria-label="Open navigation"
        >
          <Menu className="h-5 w-5" />
        </button>
        <div className="min-w-0">
          <h1 className="text-base lg:text-lg font-semibold text-slate-900 truncate">
            {currentNav.label}
          </h1>
          <p className="text-[11px] text-slate-500 hidden sm:block">
            Quantum Security in Governance • Tamper-Evident Registry Prototype
          </p>
        </div>
      </div>

      <div className="flex items-center gap-2.5 shrink-0">
        <span className="hidden md:inline-flex items-center rounded-full border border-amber-200 bg-amber-50 px-2.5 py-1 text-[11px] font-medium text-amber-800">
          Synthetic Demo Data
        </span>
        <span
          className={`inline-flex items-center gap-1.5 rounded-full border px-3 py-1 text-[11px] font-semibold ${
            backendOk === false
              ? "border-red-200 bg-red-50 text-red-700"
              : "border-blue-200 bg-blue-50 text-blue-800"
          }`}
        >
          <ShieldCheck className="h-3.5 w-3.5" />
          {backendOk === false ? "Backend Offline" : algoBadge}
        </span>
      </div>
    </header>
  );
};
