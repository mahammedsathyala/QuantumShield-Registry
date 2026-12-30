export type GovRoleCode = "VRO" | "MRO" | "DISTRICT_COLLECTOR" | "STATE_HQ";

export interface GovJurisdiction {
  id?: number;
  state: string;
  district: string | null;
  mandal: string | null;
  village: string | null;
  assigned_at?: string | null;
}

export interface GovUser {
  id: number;
  officer_id: string;
  username: string;
  full_name: string;
  email: string;
  employee_code: string;
  role: GovRoleCode;
  role_name: string;
  hierarchy_level: number;
  state: string;
  district: string | null;
  mandal: string | null;
  village: string | null;
  permissions: string[];
  jurisdictions: GovJurisdiction[];
  account_status: "PENDING_ACTIVATION" | "ACTIVE" | "DEACTIVATED";
  is_active: boolean;
  must_change_password: boolean;
  identity_ref_masked: string | null;
  activated_at: string | null;
  is_demo_account: boolean;
  is_judge_account?: boolean;
  locked_until: string | null;
  last_login_at: string | null;
  created_at: string | null;
}

export interface GovDocument {
  id: number;
  registration_id: number;
  original_filename: string;
  content_type: string;
  size_bytes: number;
  sha256_hash: string;
  document_type: string;
  uploaded_by: string | null;
  uploaded_at: string | null;
  download_url: string;
}

export interface GovVerificationRecord {
  id: number;
  stage: string;
  status: string;
  reviewer: string | null;
  reviewer_name: string | null;
  reviewer_role: string;
  remarks: string;
  reason: string | null;
  timestamp: string | null;
}

export interface GovHistoryEntry {
  id: number;
  action: string;
  from_status: string | null;
  to_status: string;
  actor_username: string;
  actor_role: string;
  remarks: string;
  reason: string | null;
  created_at: string | null;
}

export interface GovProperty {
  id: number;
  application_id: string;
  linked_registry_id: string | null;
  state: string;
  district: string;
  mandal: string;
  village: string;
  survey_number: string;
  subdivision_no: string;
  plot_number: string;
  land_area: string;
  land_unit: string;
  land_classification: string;
  owner_full_name: string;
  guardian_name: string;
  document_reference_number: string;
  registration_date: string;
  notes: string;
  workflow_status:
    | "DRAFT_VRO"
    | "SUBMITTED_TO_MRO"
    | "MRO_VERIFIED"
    | "ADDITIONAL_INFO_REQUESTED"
    | "APPROVED_DISTRICT"
    | "REJECTED_DISTRICT";
  state_monitoring_flag: string;
  requires_state_approval: boolean;
  is_duplicate_suspect: boolean;
  duplicate_of_application_id: string | null;
  submitted_by: string | null;
  submitted_by_role: string | null;
  submitted_at: string | null;
  vro_verified_by: string | null;
  vro_verified_at: string | null;
  mro_verified_by: string | null;
  mro_verified_at: string | null;
  district_reviewer: string | null;
  district_reviewed_at: string | null;
  current_remarks: string;
  rejection_reason: string | null;
  is_demo_data: boolean;
  document_count: number;
  created_at: string | null;
  updated_at: string | null;
  documents?: GovDocument[];
  verifications?: GovVerificationRecord[];
  history?: GovHistoryEntry[];
}

export interface GovNotification {
  id: number;
  registration_id: number | null;
  title: string;
  message: string;
  severity: "INFO" | "SUCCESS" | "WARNING" | "DANGER";
  is_read: boolean;
  created_at: string | null;
}

export interface GovAuditEvent {
  id: number;
  event_id: string;
  actor_username: string;
  actor_role: string;
  action: string;
  target_type: string;
  target_id: string | null;
  jurisdiction_scope: string | null;
  outcome: string;
  ip_address: string | null;
  details: Record<string, unknown>;
  previous_event_hash: string;
  current_event_hash: string;
  created_at: string | null;
}

export interface GovDocumentListItem extends GovDocument {
  application_id: string | null;
  owner_full_name: string | null;
  location: string | null;
  workflow_status: string | null;
}

export interface GovDashboardData {
  user: GovUser;
  jurisdiction_label: string;
  summary: {
    total_properties: number;
    draft_vro: number;
    pending_mro: number;
    pending_district: number;
    pending_verification: number;
    info_requested: number;
    approved: number;
    rejected: number;
    duplicate_suspects: number;
    total_documents?: number;
  };
  status_breakdown: Array<{ status: string; count: number }>;
  district_breakdown: Array<{ district: string; count: number }>;
  mandal_breakdown: Array<{ mandal: string; count: number }>;
  village_breakdown?: Array<{ village: string; count: number }>;
  trend_breakdown?: Array<{ date: string; count: number }>;
  recent_properties: GovProperty[];
  recent_activities: GovAuditEvent[];
  notifications: GovNotification[];
  system_monitoring: {
    total_users: number;
    active_users: number;
    role_counts: Record<string, number>;
    active_sessions: number;
  } | null;
  demo_notice: string;
}

export function getRoleDashboardPath(role?: GovRoleCode | null): string {
  switch (role) {
    case "VRO":
      return "/gov/vro";
    case "MRO":
      return "/gov/mro";
    case "DISTRICT_COLLECTOR":
      return "/gov/collector";
    case "STATE_HQ":
      return "/gov/state-hq";
    default:
      return "/login";
  }
}

const API_BASE = import.meta.env.VITE_API_BASE_URL || "";
const MUTATING_METHODS = new Set(["POST", "PUT", "PATCH", "DELETE"]);

let inMemoryCsrfToken: string | null = null;

export function getCsrfToken(): string | null {
  return inMemoryCsrfToken;
}

export function setCsrfToken(token: string | null): void {
  inMemoryCsrfToken = token;
}

export class GovApiError extends Error {
  status: number;
  errorCode?: string;

  constructor(message: string, status: number, errorCode?: string) {
    super(message);
    this.status = status;
    this.errorCode = errorCode;
  }
}

async function govFetch<T>(path: string, options?: RequestInit): Promise<T> {
  const method = (options?.method || "GET").toUpperCase();
  const isFormData = options?.body instanceof FormData;
  const csrfHeaders: Record<string, string> =
    MUTATING_METHODS.has(method) && inMemoryCsrfToken
      ? { "X-CSRF-Token": inMemoryCsrfToken }
      : {};
  const res = await fetch(`${API_BASE}${path}`, {
    credentials: "include",
    headers: {
      ...(isFormData ? {} : { "Content-Type": "application/json" }),
      ...csrfHeaders,
      ...(options?.headers || {}),
    },
    ...options,
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    throw new GovApiError(
      data.error || `Request failed (${res.status})`,
      res.status,
      data.error_code
    );
  }
  return data as T;
}

export const govApi = {
  login: async (identifier: string, password: string, expectedRole?: GovRoleCode) => {
    const res = await govFetch<{
      message: string;
      user: GovUser;
      must_change_password: boolean;
      csrf_token: string;
      expires_at: string;
      redirect_to: string;
    }>("/api/gov/auth/login", {
      method: "POST",
      body: JSON.stringify({
        officer_id: identifier,
        username: identifier,
        password,
        ...(expectedRole ? { expected_role: expectedRole } : {}),
      }),
    });
    if (res.csrf_token) setCsrfToken(res.csrf_token);
    return res;
  },

  changePassword: (current_password: string, new_password: string) =>
    govFetch<{ message: string; redirect_to: string }>("/api/gov/auth/change-password", {
      method: "POST",
      body: JSON.stringify({ current_password, new_password }),
    }),

  logout: async () => {
    try {
      return await govFetch<{ message: string }>("/api/gov/auth/logout", { method: "POST" });
    } finally {
      setCsrfToken(null);
    }
  },

  me: async () => {
    const res = await govFetch<{
      user: GovUser;
      csrf_token: string;
      expires_at: string;
      unread_notifications: number;
    }>("/api/gov/auth/me");
    if (res.csrf_token) setCsrfToken(res.csrf_token);
    return res;
  },

  forgotPassword: (payload: {
    officer_id: string;
    email: string;
    employee_code?: string;
    identity_ref?: string;
  }) =>
    govFetch<{
      message: string;
      expires_at: string;
      demo_reset_preview?: {
        reset_token: string;
        verification_code: string;
        notice: string;
      };
    }>("/api/gov/auth/forgot-password", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  resetPassword: (payload: {
    reset_token: string;
    verification_code: string;
    new_password: string;
  }) =>
    govFetch<{ message: string }>("/api/gov/auth/reset-password", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  getDashboard: () => govFetch<GovDashboardData>("/api/gov/dashboard"),

  listProperties: (params?: {
    status?: string;
    district?: string;
    mandal?: string;
    search?: string;
    duplicates_only?: boolean;
  }) => {
    const q = new URLSearchParams();
    if (params?.status) q.set("status", params.status);
    if (params?.district) q.set("district", params.district);
    if (params?.mandal) q.set("mandal", params.mandal);
    if (params?.search) q.set("search", params.search);
    if (params?.duplicates_only) q.set("duplicates_only", "true");
    const qs = q.toString();
    return govFetch<{ properties: GovProperty[]; total: number }>(
      `/api/gov/properties${qs ? `?${qs}` : ""}`
    );
  },

  getProperty: (id: number) => govFetch<{ property: GovProperty }>(`/api/gov/properties/${id}`),

  createProperty: (payload: Record<string, unknown>) =>
    govFetch<{ message: string; property: GovProperty }>("/api/gov/properties", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  updateProperty: (id: number, payload: Record<string, unknown>) =>
    govFetch<{ message: string; property: GovProperty }>(`/api/gov/properties/${id}`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    }),

  submitToMro: (id: number, remarks: string) =>
    govFetch<{ message: string; property: GovProperty }>(
      `/api/gov/properties/${id}/submit-to-mro`,
      { method: "POST", body: JSON.stringify({ remarks }) }
    ),

  mroVerify: (id: number, decision: "VERIFY" | "REQUEST_INFO", remarks: string) =>
    govFetch<{ message: string; property: GovProperty }>(
      `/api/gov/properties/${id}/mro-verify`,
      { method: "POST", body: JSON.stringify({ decision, remarks }) }
    ),

  districtDecision: (
    id: number,
    decision: "APPROVE" | "REJECT" | "REQUEST_INFO",
    remarks: string,
    reason?: string
  ) =>
    govFetch<{ message: string; property: GovProperty }>(
      `/api/gov/properties/${id}/district-decision`,
      { method: "POST", body: JSON.stringify({ decision, remarks, reason }) }
    ),

  stateMonitor: (id: number, flag: string, remarks: string) =>
    govFetch<{ message: string; property: GovProperty }>(
      `/api/gov/properties/${id}/state-monitor`,
      { method: "POST", body: JSON.stringify({ flag, remarks }) }
    ),

  uploadDocument: (id: number, file: File, documentType = "SUPPORTING_DEED") => {
    const form = new FormData();
    form.append("file", file);
    form.append("document_type", documentType);
    return govFetch<{ message: string; document: GovDocument }>(
      `/api/gov/properties/${id}/documents`,
      { method: "POST", body: form }
    );
  },

  listDocuments: () =>
    govFetch<{ documents: GovDocumentListItem[]; total: number }>("/api/gov/documents"),

  listNotifications: () =>
    govFetch<{ notifications: GovNotification[] }>("/api/gov/notifications"),

  markNotificationRead: (id: number) =>
    govFetch<{ notification: GovNotification }>(`/api/gov/notifications/${id}/read`, {
      method: "POST",
    }),

  markAllNotificationsRead: () =>
    govFetch<{ message: string }>("/api/gov/notifications/read-all", {
      method: "POST",
    }),

  listAudit: () => govFetch<{ events: GovAuditEvent[] }>("/api/gov/audit"),

  getExportReportUrl: () => `${API_BASE}/api/gov/reports/export`,

  adminListUsers: () => govFetch<{ users: GovUser[] }>("/api/gov/admin/users"),

  adminListRoles: () =>
    govFetch<{
      roles: Array<{
        id: number;
        code: string;
        name: string;
        description: string;
        hierarchy_level: number;
        permissions: string[];
      }>;
    }>("/api/gov/admin/roles"),

  adminCreateUser: (payload: {
    full_name: string;
    email: string;
    role: string;
    identity_ref: string;
    activate_immediately?: boolean;
    jurisdiction: { state: string; district?: string; mandal?: string; village?: string };
  }) =>
    govFetch<{
      message: string;
      officer_id: string;
      temporary_password: string;
      must_change_password: boolean;
      notice: string;
      user: GovUser;
    }>("/api/gov/admin/users", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  adminActivateUser: (userId: number) =>
    govFetch<{ message: string; user: GovUser }>(`/api/gov/admin/users/${userId}/activate`, {
      method: "POST",
    }),

  adminDeactivateUser: (userId: number) =>
    govFetch<{ message: string; user: GovUser }>(`/api/gov/admin/users/${userId}/deactivate`, {
      method: "POST",
    }),

  adminUpdateUser: (
    userId: number,
    payload: {
      is_active?: boolean;
      role?: string;
      jurisdiction?: { state: string; district?: string; mandal?: string; village?: string };
    }
  ) =>
    govFetch<{ message: string; user: GovUser }>(`/api/gov/admin/users/${userId}`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    }),

  adminResetPassword: (userId: number, new_password?: string) =>
    govFetch<{
      message: string;
      officer_id: string;
      temporary_password: string;
      must_change_password: boolean;
    }>(`/api/gov/admin/users/${userId}/reset-password`, {
      method: "POST",
      body: JSON.stringify(new_password ? { new_password } : {}),
    }),
};
