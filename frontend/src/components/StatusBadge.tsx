import React from "react";
import { CheckCircle2, Clock, FileCheck2, ShieldAlert, XCircle } from "lucide-react";

interface StatusBadgeProps {
  status: string;
  size?: "sm" | "md";
}

const STYLE_MAP: Record<string, { classes: string; icon: React.ReactNode }> = {
  VERIFIED: {
    classes: "bg-emerald-50 text-emerald-700 border-emerald-200",
    icon: <CheckCircle2 className="h-3.5 w-3.5" />,
  },
  VALID: {
    classes: "bg-emerald-50 text-emerald-700 border-emerald-200",
    icon: <CheckCircle2 className="h-3.5 w-3.5" />,
  },
  SIGNED: {
    classes: "bg-blue-50 text-blue-700 border-blue-200",
    icon: <FileCheck2 className="h-3.5 w-3.5" />,
  },
  MODIFIED: {
    classes: "bg-amber-50 text-amber-800 border-amber-200",
    icon: <ShieldAlert className="h-3.5 w-3.5" />,
  },
  TAMPERED: {
    classes: "bg-red-50 text-red-700 border-red-200",
    icon: <XCircle className="h-3.5 w-3.5" />,
  },
  FAILED: {
    classes: "bg-red-50 text-red-700 border-red-200",
    icon: <XCircle className="h-3.5 w-3.5" />,
  },
  NOT_FOUND: {
    classes: "bg-slate-100 text-slate-700 border-slate-300",
    icon: <XCircle className="h-3.5 w-3.5" />,
  },
  PENDING: {
    classes: "bg-slate-100 text-slate-600 border-slate-200",
    icon: <Clock className="h-3.5 w-3.5" />,
  },
  EMPTY: {
    classes: "bg-slate-100 text-slate-600 border-slate-200",
    icon: <Clock className="h-3.5 w-3.5" />,
  },
};

export const StatusBadge: React.FC<StatusBadgeProps> = ({ status, size = "sm" }) => {
  const key = status.toUpperCase();
  const cfg = STYLE_MAP[key] || STYLE_MAP.PENDING;
  const padding = size === "md" ? "px-3 py-1 text-xs" : "px-2 py-0.5 text-[11px]";
  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded-full border font-semibold tracking-wide ${padding} ${cfg.classes}`}
    >
      {cfg.icon}
      {key.replace("_", " ")}
    </span>
  );
};
