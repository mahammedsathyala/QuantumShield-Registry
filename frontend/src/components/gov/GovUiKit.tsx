import React, { useEffect } from "react";
import { Link } from "react-router-dom";
import {
  AlertTriangle,
  CheckCircle2,
  ChevronRight,
  Clock,
  Inbox,
  X,
  XCircle,
} from "lucide-react";

export interface BreadcrumbItem {
  label: string;
  to?: string;
}

export const GovBreadcrumbs: React.FC<{ items: BreadcrumbItem[] }> = ({ items }) => (
  <nav aria-label="Breadcrumb" className="flex flex-wrap items-center gap-1.5 text-xs text-slate-500">
    {items.map((item, idx) => {
      const isLast = idx === items.length - 1;
      return (
        <React.Fragment key={`${item.label}-${idx}`}>
          {idx > 0 && <ChevronRight className="h-3.5 w-3.5 text-slate-400 shrink-0" />}
          {item.to && !isLast ? (
            <Link to={item.to} className="hover:text-blue-700 font-medium transition-colors">
              {item.label}
            </Link>
          ) : (
            <span className={isLast ? "font-semibold text-slate-800" : ""}>{item.label}</span>
          )}
        </React.Fragment>
      );
    })}
  </nav>
);

export const GovPageHeader: React.FC<{
  breadcrumbs: BreadcrumbItem[];
  title: string;
  subtitle?: string;
  badge?: string;
  actions?: React.ReactNode;
}> = ({ breadcrumbs, title, subtitle, badge, actions }) => (
  <div className="space-y-2.5 pb-1">
    <GovBreadcrumbs items={breadcrumbs} />
    <div className="flex flex-col md:flex-row md:items-end justify-between gap-4">
      <div className="min-w-0 space-y-1">
        <div className="flex flex-wrap items-center gap-2.5">
          <h1 className="text-2xl font-bold tracking-tight text-slate-900">{title}</h1>
          {badge && (
            <span className="inline-flex items-center rounded-md border border-blue-200 bg-blue-50 px-2 py-0.5 text-[11px] font-semibold text-blue-800">
              {badge}
            </span>
          )}
        </div>
        {subtitle && <p className="text-sm text-slate-600 max-w-3xl">{subtitle}</p>}
      </div>
      {actions && <div className="flex flex-wrap items-center gap-2.5 shrink-0">{actions}</div>}
    </div>
  </div>
);

type KpiAccent = "navy" | "blue" | "emerald" | "amber" | "red";

const KPI_ICON_STYLES: Record<KpiAccent, string> = {
  navy: "bg-[#0b1f44] text-white",
  blue: "bg-blue-50 text-blue-700 border border-blue-100",
  emerald: "bg-emerald-50 text-emerald-700 border border-emerald-100",
  amber: "bg-amber-50 text-amber-700 border border-amber-100",
  red: "bg-red-50 text-red-700 border border-red-100",
};

const KPI_BAR_STYLES: Record<KpiAccent, string> = {
  navy: "bg-[#0b1f44]",
  blue: "bg-blue-600",
  emerald: "bg-emerald-600",
  amber: "bg-amber-500",
  red: "bg-red-600",
};

export const GovKpiCard: React.FC<{
  label: string;
  value: number | string;
  hint?: string;
  icon: React.ReactNode;
  accent?: KpiAccent;
  onClick?: () => void;
}> = ({ label, value, hint, icon, accent = "blue", onClick }) => {
  const interactive = Boolean(onClick);
  const Wrapper = interactive ? "button" : "div";
  return (
    <Wrapper
      {...(interactive ? { type: "button" as const, onClick } : {})}
      className={`relative overflow-hidden rounded-xl border border-slate-200 bg-white p-5 shadow-sm text-left w-full transition-all ${
        interactive ? "hover:border-blue-300 hover:shadow-md cursor-pointer" : ""
      }`}
    >
      <div className={`absolute top-0 inset-x-0 h-[3px] ${KPI_BAR_STYLES[accent]}`} />
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <p className="text-[11px] font-semibold uppercase tracking-wider text-slate-500">
            {label}
          </p>
          <p className="mt-2 text-2xl font-bold tracking-tight text-slate-900 tabular-nums">
            {value}
          </p>
          {hint && <p className="mt-1 text-xs text-slate-500 truncate">{hint}</p>}
        </div>
        <div
          className={`h-10 w-10 rounded-lg flex items-center justify-center shrink-0 ${KPI_ICON_STYLES[accent]}`}
        >
          {icon}
        </div>
      </div>
    </Wrapper>
  );
};

export const GovDashboardSkeleton: React.FC = () => (
  <div className="space-y-6 animate-pulse" aria-label="Loading dashboard">
    <div className="space-y-2">
      <div className="h-3 w-40 rounded bg-slate-200" />
      <div className="h-7 w-72 rounded bg-slate-200" />
    </div>
    <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
      {[1, 2, 3, 4].map((i) => (
        <div key={i} className="h-28 rounded-xl border border-slate-200 bg-white p-5 space-y-3">
          <div className="h-3 w-24 rounded bg-slate-200" />
          <div className="h-7 w-16 rounded bg-slate-200" />
          <div className="h-2.5 w-32 rounded bg-slate-100" />
        </div>
      ))}
    </div>
    <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
      <div className="h-64 rounded-xl border border-slate-200 bg-white" />
      <div className="h-64 rounded-xl border border-slate-200 bg-white" />
    </div>
  </div>
);

export const GovTableSkeleton: React.FC<{ rows?: number }> = ({ rows = 6 }) => (
  <div className="p-5 space-y-3 animate-pulse" aria-label="Loading table">
    {Array.from({ length: rows }).map((_, i) => (
      <div key={i} className="h-10 rounded-lg bg-slate-100" />
    ))}
  </div>
);

export const GovEmptyState: React.FC<{
  title: string;
  description: string;
  action?: React.ReactNode;
}> = ({ title, description, action }) => (
  <div className="rounded-xl border border-dashed border-slate-300 bg-slate-50/70 px-6 py-12 text-center flex flex-col items-center gap-3">
    <div className="h-12 w-12 rounded-full bg-white border border-slate-200 flex items-center justify-center text-slate-400 shadow-sm">
      <Inbox className="h-6 w-6" />
    </div>
    <h3 className="text-sm font-bold text-slate-900">{title}</h3>
    <p className="text-xs text-slate-500 max-w-md">{description}</p>
    {action && <div className="pt-1">{action}</div>}
  </div>
);

export const GovToastBanner: React.FC<{
  type: "success" | "error" | "info";
  message: string;
  onDismiss?: () => void;
}> = ({ type, message, onDismiss }) => {
  const styles =
    type === "success"
      ? "border-emerald-200 bg-emerald-50 text-emerald-900"
      : type === "error"
      ? "border-red-200 bg-red-50 text-red-800"
      : "border-blue-200 bg-blue-50 text-blue-900";
  const Icon =
    type === "success" ? CheckCircle2 : type === "error" ? AlertTriangle : Clock;
  return (
    <div
      role="status"
      className={`rounded-xl border px-4 py-3 text-xs font-medium flex items-center justify-between gap-3 ${styles}`}
    >
      <div className="flex items-center gap-2.5">
        <Icon className="h-4 w-4 shrink-0" />
        <span>{message}</span>
      </div>
      {onDismiss && (
        <button
          type="button"
          onClick={onDismiss}
          aria-label="Dismiss notification"
          className="opacity-70 hover:opacity-100"
        >
          <X className="h-4 w-4" />
        </button>
      )}
    </div>
  );
};

export const GovConfirmModal: React.FC<{
  open: boolean;
  title: string;
  description: string;
  confirmLabel?: string;
  confirmVariant?: "primary" | "emerald" | "danger";
  busy?: boolean;
  onConfirm: () => void;
  onCancel: () => void;
  children?: React.ReactNode;
}> = ({
  open,
  title,
  description,
  confirmLabel = "Confirm",
  confirmVariant = "primary",
  busy = false,
  onConfirm,
  onCancel,
  children,
}) => {
  useEffect(() => {
    if (!open) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape" && !busy) onCancel();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [open, busy, onCancel]);

  if (!open) return null;

  const btnStyle =
    confirmVariant === "danger"
      ? "bg-red-600 hover:bg-red-700 text-white"
      : confirmVariant === "emerald"
      ? "bg-emerald-600 hover:bg-emerald-700 text-white"
      : "bg-blue-700 hover:bg-blue-800 text-white";

  return (
    <div
      role="dialog"
      aria-modal="true"
      className="fixed inset-0 z-50 bg-slate-950/60 backdrop-blur-[2px] flex items-center justify-center p-4"
      onClick={(e) => {
        if (e.target === e.currentTarget && !busy) onCancel();
      }}
    >
      <div className="w-full max-w-md rounded-2xl border border-slate-200 bg-white shadow-2xl overflow-hidden">
        <div className="px-6 py-4 border-b border-slate-100 flex items-center justify-between gap-3">
          <h3 className="text-base font-bold text-slate-900">{title}</h3>
          <button
            type="button"
            disabled={busy}
            onClick={onCancel}
            aria-label="Close dialog"
            className="text-slate-400 hover:text-slate-700"
          >
            <X className="h-5 w-5" />
          </button>
        </div>
        <div className="p-6 space-y-4">
          <p className="text-sm text-slate-600 leading-relaxed">{description}</p>
          {children}
        </div>
        <div className="px-6 py-3.5 bg-slate-50 border-t border-slate-100 flex items-center justify-end gap-2.5">
          <button
            type="button"
            disabled={busy}
            onClick={onCancel}
            className="btn-secondary text-xs px-4 py-2"
          >
            Cancel
          </button>
          <button
            type="button"
            disabled={busy}
            onClick={onConfirm}
            className={`inline-flex items-center justify-center gap-2 rounded-md px-4 py-2 text-xs font-semibold transition-colors disabled:opacity-50 ${btnStyle}`}
          >
            {busy ? "Processing..." : confirmLabel}
          </button>
        </div>
      </div>
    </div>
  );
};

export const GovWorkflowTimeline: React.FC<{
  status: string;
  stateFlag?: string;
}> = ({ status, stateFlag }) => {
  const rejected = status === "REJECTED_DISTRICT";
  const infoReq = status === "ADDITIONAL_INFO_REQUESTED";
  const steps = [
    {
      label: "VRO Entry",
      state:
        status === "DRAFT_VRO"
          ? "current"
          : "done",
    },
    {
      label: "MRO Verification",
      state:
        status === "SUBMITTED_TO_MRO" || infoReq
          ? "current"
          : ["MRO_VERIFIED", "APPROVED_DISTRICT", "REJECTED_DISTRICT"].includes(status)
          ? "done"
          : "pending",
    },
    {
      label: "District Review",
      state:
        status === "MRO_VERIFIED"
          ? "current"
          : status === "APPROVED_DISTRICT"
          ? "done"
          : rejected
          ? "rejected"
          : "pending",
    },
    {
      label: "State Monitoring",
      state:
        stateFlag && stateFlag !== "NORMAL"
          ? "monitored"
          : status === "APPROVED_DISTRICT"
          ? "done"
          : "pending",
    },
  ];

  return (
    <div className="grid grid-cols-2 sm:grid-cols-4 gap-2.5">
      {steps.map((step, i) => {
        const cls =
          step.state === "done"
            ? "border-emerald-200 bg-emerald-50 text-emerald-800"
            : step.state === "current"
            ? "border-blue-300 bg-blue-50 text-blue-900 ring-2 ring-blue-100"
            : step.state === "rejected"
            ? "border-red-300 bg-red-50 text-red-800"
            : step.state === "monitored"
            ? "border-amber-300 bg-amber-50 text-amber-900"
            : "border-slate-200 bg-slate-50 text-slate-500";
        const Icon =
          step.state === "done"
            ? CheckCircle2
            : step.state === "rejected"
            ? XCircle
            : step.state === "monitored"
            ? AlertTriangle
            : Clock;
        return (
          <div
            key={step.label}
            className={`rounded-lg border px-3 py-2.5 flex items-center gap-2 text-xs ${cls}`}
          >
            <Icon className="h-4 w-4 shrink-0" />
            <div className="min-w-0">
              <p className="text-[10px] font-semibold uppercase tracking-wide opacity-75">
                Stage {i + 1}
              </p>
              <p className="font-bold truncate">{step.label}</p>
            </div>
          </div>
        );
      })}
    </div>
  );
};
