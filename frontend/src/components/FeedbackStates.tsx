import React from "react";
import { AlertTriangle, Inbox, Loader2 } from "lucide-react";

export const LoadingState: React.FC<{ label?: string }> = ({ label = "Loading data..." }) => (
  <div className="panel p-12 flex flex-col items-center justify-center text-slate-500 gap-3">
    <Loader2 className="h-6 w-6 animate-spin text-blue-600" />
    <p className="text-sm font-medium">{label}</p>
  </div>
);

export const ErrorAlert: React.FC<{ message: string; onRetry?: () => void }> = ({
  message,
  onRetry,
}) => (
  <div className="rounded-lg border border-red-200 bg-red-50 p-4 flex items-start justify-between gap-3 text-red-800">
    <div className="flex items-start gap-2.5">
      <AlertTriangle className="h-5 w-5 text-red-600 shrink-0 mt-0.5" />
      <p className="text-sm">{message}</p>
    </div>
    {onRetry && (
      <button type="button" onClick={onRetry} className="btn-secondary text-xs px-3 py-1">
        Retry
      </button>
    )}
  </div>
);

export const EmptyState: React.FC<{
  title: string;
  description: string;
  action?: React.ReactNode;
}> = ({ title, description, action }) => (
  <div className="panel p-12 text-center flex flex-col items-center gap-3">
    <div className="h-12 w-12 rounded-full bg-slate-100 flex items-center justify-center text-slate-400">
      <Inbox className="h-6 w-6" />
    </div>
    <h3 className="text-base font-semibold text-slate-900">{title}</h3>
    <p className="text-sm text-slate-500 max-w-md">{description}</p>
    {action && <div className="mt-2">{action}</div>}
  </div>
);
