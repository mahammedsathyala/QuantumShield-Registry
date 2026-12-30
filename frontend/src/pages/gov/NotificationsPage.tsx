import React, { useCallback, useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { Bell, CheckCheck, CheckCircle2, ExternalLink, Info, AlertTriangle } from "lucide-react";
import { ErrorAlert } from "../../components/FeedbackStates";
import {
  GovEmptyState,
  GovPageHeader,
  GovTableSkeleton,
  GovToastBanner,
} from "../../components/gov/GovUiKit";
import { useGovAuth } from "../../context/GovAuthContext";
import { getRoleDashboardPath, govApi, type GovNotification } from "../../services/govApi";
import { formatDateTime } from "../../utils/format";

export const NotificationsPage: React.FC = () => {
  const { user, refreshSession } = useGovAuth();
  const [items, setItems] = useState<GovNotification[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [filter, setFilter] = useState<"ALL" | "UNREAD" | "WARNING" | "SUCCESS">("ALL");
  const [toast, setToast] = useState<string | null>(null);

  const load = useCallback(async () => {
    setError(null);
    setLoading(true);
    try {
      const res = await govApi.listNotifications();
      setItems(res.notifications);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load notifications.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  const unreadCount = items.filter((n) => !n.is_read).length;

  const filtered = useMemo(() => {
    return items.filter((n) => {
      if (filter === "UNREAD") return !n.is_read;
      if (filter === "WARNING") return n.severity === "WARNING" || n.severity === "DANGER";
      if (filter === "SUCCESS") return n.severity === "SUCCESS";
      return true;
    });
  }, [items, filter]);

  const handleMarkRead = async (id: number) => {
    await govApi.markNotificationRead(id);
    setItems((prev) => prev.map((n) => (n.id === id ? { ...n, is_read: true } : n)));
    await refreshSession();
  };

  const handleMarkAll = async () => {
    await govApi.markAllNotificationsRead();
    setItems((prev) => prev.map((n) => ({ ...n, is_read: true })));
    setToast("All notifications marked as read.");
    await refreshSession();
  };

  if (!user) return null;

  return (
    <div className="space-y-6">
      <GovPageHeader
        breadcrumbs={[
          { label: "Dashboard", to: getRoleDashboardPath(user.role) },
          { label: "Notifications" },
        ]}
        title="Notifications & Activity Center"
        badge={`${unreadCount} unread`}
        subtitle="Workflow updates, pending verification alerts, approval notices, and duplicate parcel warnings."
        actions={
          unreadCount > 0 ? (
            <button type="button" onClick={handleMarkAll} className="btn-secondary text-xs">
              <CheckCheck className="h-4 w-4 text-blue-700" />
              Mark All Read
            </button>
          ) : undefined
        }
      />

      {error && <ErrorAlert message={error} onRetry={load} />}
      {toast && <GovToastBanner type="success" message={toast} onDismiss={() => setToast(null)} />}

      <div className="flex flex-wrap gap-2">
        {(
          [
            ["ALL", "All Alerts"],
            ["UNREAD", `Unread (${unreadCount})`],
            ["WARNING", "Warnings & Rejections"],
            ["SUCCESS", "Approvals"],
          ] as const
        ).map(([key, label]) => (
          <button
            key={key}
            type="button"
            onClick={() => setFilter(key)}
            className={`rounded-lg px-3.5 py-1.5 text-xs font-semibold border transition-colors ${
              filter === key
                ? "bg-blue-600 text-white border-blue-600"
                : "bg-white text-slate-600 border-slate-200 hover:bg-slate-50"
            }`}
          >
            {label}
          </button>
        ))}
      </div>

      <div className="rounded-xl border border-slate-200 bg-white shadow-sm overflow-hidden">
        {loading ? (
          <GovTableSkeleton rows={5} />
        ) : filtered.length === 0 ? (
          <div className="p-6">
            <GovEmptyState
              title="No notifications in this view"
              description="You are caught up on all workflow alerts and updates."
            />
          </div>
        ) : (
          <div className="divide-y divide-slate-100">
            {filtered.map((n) => {
              const Icon =
                n.severity === "SUCCESS"
                  ? CheckCircle2
                  : n.severity === "WARNING" || n.severity === "DANGER"
                  ? AlertTriangle
                  : Info;
              const iconColor =
                n.severity === "SUCCESS"
                  ? "text-emerald-600"
                  : n.severity === "DANGER"
                  ? "text-red-600"
                  : n.severity === "WARNING"
                  ? "text-amber-600"
                  : "text-blue-600";
              return (
                <div
                  key={n.id}
                  className={`p-4 sm:p-5 flex flex-col sm:flex-row sm:items-start justify-between gap-3 ${
                    n.is_read ? "bg-white" : "bg-blue-50/45"
                  }`}
                >
                  <div className="flex items-start gap-3 min-w-0">
                    <Icon className={`h-5 w-5 shrink-0 mt-0.5 ${iconColor}`} />
                    <div className="min-w-0 space-y-1 text-xs">
                      <div className="flex items-center gap-2">
                        <p className="font-bold text-slate-900">{n.title}</p>
                        {!n.is_read && (
                          <span className="h-2 w-2 rounded-full bg-blue-600" aria-label="Unread" />
                        )}
                      </div>
                      <p className="text-slate-600 leading-relaxed">{n.message}</p>
                      <p className="text-[11px] text-slate-400 flex items-center gap-1.5">
                        <Bell className="h-3 w-3" /> {formatDateTime(n.created_at)}
                      </p>
                    </div>
                  </div>
                  <div className="flex items-center gap-2 shrink-0">
                    {n.registration_id && (
                      <Link
                        to={`/gov/properties/${n.registration_id}`}
                        className="btn-secondary text-[11px] px-2.5 py-1"
                      >
                        Record <ExternalLink className="h-3 w-3" />
                      </Link>
                    )}
                    {!n.is_read && (
                      <button
                        type="button"
                        onClick={() => handleMarkRead(n.id)}
                        className="text-[11px] font-semibold text-blue-700 hover:underline px-2"
                      >
                        Mark read
                      </button>
                    )}
                  </div>
                </div>
              );
            })}
          </div>
        )}
      </div>
    </div>
  );
};
