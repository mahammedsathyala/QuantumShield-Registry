import React from "react";

interface StatCardProps {
  label: string;
  value: number | string;
  hint?: string;
  icon: React.ReactNode;
  accent?: "navy" | "blue" | "emerald" | "red" | "amber";
}

const ACCENT_MAP = {
  navy: "bg-slate-900 text-white",
  blue: "bg-blue-50 text-blue-700 border border-blue-100",
  emerald: "bg-emerald-50 text-emerald-700 border border-emerald-100",
  red: "bg-red-50 text-red-700 border border-red-100",
  amber: "bg-amber-50 text-amber-700 border border-amber-100",
};

export const StatCard: React.FC<StatCardProps> = ({
  label,
  value,
  hint,
  icon,
  accent = "blue",
}) => {
  return (
    <div className="panel p-5 flex items-start justify-between gap-4">
      <div className="min-w-0">
        <p className="text-xs font-semibold uppercase tracking-wide text-slate-500">{label}</p>
        <p className="mt-2 text-2xl font-bold tracking-tight text-slate-900">{value}</p>
        {hint && <p className="mt-1 text-xs text-slate-500">{hint}</p>}
      </div>
      <div className={`h-10 w-10 rounded-lg flex items-center justify-center shrink-0 ${ACCENT_MAP[accent]}`}>
        {icon}
      </div>
    </div>
  );
};
