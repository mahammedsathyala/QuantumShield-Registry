import type {
  AuditChainIntegrity,
  AuditCheckpoint,
  AuditEvent,
  BenchmarkResponse,
  DashboardSummary,
  LandRecord,
  OfflineProofReport,
  OwnershipTransfer,
  Pagination,
  PublicKeyInfo,
  RecordVersion,
  RewriteSimulationReport,
  TamperSimulationReport,
  VerificationLog,
  VerificationReport,
} from "../types/registry";

import { getCsrfToken } from "./govApi";

const API_BASE = import.meta.env.VITE_API_BASE_URL || "";
const ROLE_TOKEN_KEY = "qs_role_token";
const MUTATING_METHODS = new Set(["POST", "PUT", "PATCH", "DELETE"]);

export function getStoredRoleToken(): string | null {
  try {
    return localStorage.getItem(ROLE_TOKEN_KEY);
  } catch {
    return null;
  }
}

export function setStoredRoleToken(token: string | null): void {
  try {
    if (token) localStorage.setItem(ROLE_TOKEN_KEY, token);
    else localStorage.removeItem(ROLE_TOKEN_KEY);
  } catch {
    // ignore storage errors
  }
}

export class ApiError extends Error {
  status: number;
  fieldErrors?: Record<string, string>;

  constructor(message: string, status: number, fieldErrors?: Record<string, string>) {
    super(message);
    this.status = status;
    this.fieldErrors = fieldErrors;
  }
}

async function request<T>(path: string, options?: RequestInit): Promise<T> {
  const method = (options?.method || "GET").toUpperCase();
  const csrfToken = MUTATING_METHODS.has(method) ? getCsrfToken() : null;
  const res = await fetch(`${API_BASE}${path}`, {
    credentials: "include",
    headers: {
      "Content-Type": "application/json",
      ...(csrfToken ? { "X-CSRF-Token": csrfToken } : {}),
      ...(options?.headers || {}),
    },
    ...options,
  });

  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    throw new ApiError(
      data.error || `Request failed with status ${res.status}`,
      res.status,
      data.field_errors
    );
  }
  return data as T;
}

export const api = {
  getHealth: () =>
    request<{
      status: string;
      app_name: string;
      version: string;
      environment: string;
      mldsa65_supported: boolean;
      signature_algorithm: string;
      hash_algorithm: string;
    }>("/api/health"),

  getDashboard: () => request<DashboardSummary>("/api/dashboard"),

  seedDemoData: () =>
    request<{
      created_count: number;
      skipped_existing: number;
      created_registry_ids: string[];
      notice: string;
    }>("/api/demo/seed", { method: "POST" }),

  runGuidedDemo: (tamperedArea = "9999") =>
    request<{
      sandbox_only: boolean;
      database_altered: boolean;
      officer_rights_granted: boolean;
      algorithm: string;
      standard: string;
      ephemeral_public_key_fingerprint: string;
      signature_size_bytes: number;
      notice: string;
      steps: {
        register: {
          record: Record<string, unknown>;
          canonical_payload: string;
          sha256_hash: string;
          signature_status: string;
        };
        verify_original: {
          final_status: "VALID" | "FAILED";
          original_hash: string;
          calculated_hash: string;
          hash_match: boolean;
          signature_valid: boolean;
        };
        tamper: {
          field: string;
          original_value: string;
          tampered_value: string;
          tampered_record: Record<string, unknown>;
        };
        verify_tampered: {
          final_status: "VALID" | "FAILED";
          original_hash: string;
          calculated_hash: string;
          hash_match: boolean;
          signature_valid: boolean;
        };
        audit_entries: Array<{
          event_id: string;
          event_type: string;
          timestamp: string;
          previous_event_hash: string;
          current_event_hash: string;
          event_details: Record<string, unknown>;
        }>;
      };
    }>("/api/public/guided-demo", {
      method: "POST",
      body: JSON.stringify({ tampered_area: tamperedArea }),
    }),

  createRecord: (payload: Record<string, unknown>) =>
    request<{ message: string; record: LandRecord }>("/api/records", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  listRecords: (params: Record<string, string | number | undefined>) => {
    const query = new URLSearchParams();
    Object.entries(params).forEach(([k, v]) => {
      if (v !== undefined && v !== "") query.set(k, String(v));
    });
    return request<{
      records: LandRecord[];
      pagination: Pagination;
      facets: { districts: string[] };
    }>(`/api/records?${query.toString()}`);
  },

  getRecord: (registryId: string) =>
    request<{ record: LandRecord }>(`/api/records/${encodeURIComponent(registryId)}`),

  getRecordHistory: (registryId: string) =>
    request<{
      registry_id: string;
      current_version: number;
      versions: RecordVersion[];
      verifications: VerificationLog[];
    }>(`/api/records/${encodeURIComponent(registryId)}/history`),

  createVersion: (registryId: string, payload: Record<string, unknown>) =>
    request<{ message: string; record: LandRecord }>(
      `/api/records/${encodeURIComponent(registryId)}/versions`,
      { method: "POST", body: JSON.stringify(payload) }
    ),

  verifyRecord: async (
    registryId: string,
    source: "API" | "QR" = "API",
    version?: number
  ): Promise<VerificationReport> => {
    // /verify returns 404 JSON body for NOT_FOUND which is a valid verification report state
    const csrfToken = getCsrfToken();
    const res = await fetch(`${API_BASE}/api/records/${encodeURIComponent(registryId)}/verify`, {
      method: "POST",
      credentials: "include",
      headers: {
        "Content-Type": "application/json",
        ...(csrfToken ? { "X-CSRF-Token": csrfToken } : {}),
      },
      body: JSON.stringify({
        source,
        ...(version !== undefined ? { version } : {}),
      }),
    });
    const data = await res.json().catch(() => ({}));
    if (res.status === 200 || res.status === 404) {
      return data as VerificationReport;
    }
    throw new ApiError(data.error || "Verification request failed", res.status);
  },

  verifyQrUpload: async (
    file: File
  ): Promise<VerificationReport & { decoded_qr_text?: string }> => {
    const form = new FormData();
    form.append("file", file);
    const res = await fetch(`${API_BASE}/api/records/verify-qr-upload`, {
      method: "POST",
      credentials: "include",
      body: form,
    });
    const data = await res.json().catch(() => ({}));
    if (res.status === 200 || res.status === 404) {
      return data as VerificationReport & { decoded_qr_text?: string };
    }
    throw new ApiError(data.error || "QR image verification failed", res.status);
  },

  listTransfers: (params?: { status?: string; registry_id?: string }) => {
    const query = new URLSearchParams();
    if (params?.status) query.set("status", params.status);
    if (params?.registry_id) query.set("registry_id", params.registry_id);
    const qs = query.toString();
    return request<{ transfers: OwnershipTransfer[] }>(`/api/transfers${qs ? `?${qs}` : ""}`);
  },

  createTransferRequest: (payload: {
    registry_id: string;
    previous_owner_name: string;
    new_owner_name: string;
    transaction_id: string;
    transfer_date: string;
    approval_ref: string;
  }) =>
    request<{ message: string; transfer: OwnershipTransfer }>("/api/transfers", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  decideTransfer: (
    transactionId: string,
    payload: { decision: "APPROVED" | "REJECTED"; reason?: string; signing_mode?: string }
  ) =>
    request<{ message: string; transfer: OwnershipTransfer; record?: LandRecord }>(
      `/api/transfers/${encodeURIComponent(transactionId)}/decision`,
      { method: "POST", body: JSON.stringify(payload) }
    ),

  simulateTamper: (
    registryId: string,
    payload: { field: string; tampered_value: string; corrupt_signature?: boolean }
  ) =>
    request<TamperSimulationReport>(
      `/api/records/${encodeURIComponent(registryId)}/tamper-simulation`,
      { method: "POST", body: JSON.stringify(payload) }
    ),

  getQrMeta: (registryId: string) =>
    request<{
      registry_id: string;
      verification_url: string;
      qr_image_url: string;
      contains_private_key: boolean;
      contains_personal_data: boolean;
    }>(`/api/records/${encodeURIComponent(registryId)}/qr?format=json`),

  getQrImageUrl: (registryId: string) =>
    `${API_BASE}/api/records/${encodeURIComponent(registryId)}/qr`,

  exportProofBundle: (registryId: string) =>
    request<Record<string, unknown>>(`/api/records/${encodeURIComponent(registryId)}/proof`),

  verifyOfflineProof: async (bundle: Record<string, unknown>): Promise<OfflineProofReport> => {
    const res = await fetch(`${API_BASE}/api/records/verify-proof`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(bundle),
    });
    const data = await res.json().catch(() => ({}));
    if (res.status === 200 || res.status === 400) {
      return data as OfflineProofReport;
    }
    throw new ApiError(data.error || "Offline proof verification failed", res.status);
  },

  simulateAuditRewrite: (checkpointId?: string) =>
    request<RewriteSimulationReport>("/api/audit/simulate-rewrite", {
      method: "POST",
      body: JSON.stringify(checkpointId ? { checkpoint_id: checkpointId } : {}),
    }),

  rotateSigningKey: (reason: string) =>
    request<{ message: string; previous_key_id: string | null; active_key: PublicKeyInfo }>(
      "/api/crypto/keys/rotate",
      { method: "POST", body: JSON.stringify({ reason }) }
    ),

  updateKeyStatus: (keyId: string, status: "RETIRED" | "REVOKED", reason: string) =>
    request<{ message: string; key: PublicKeyInfo }>(
      `/api/crypto/keys/${encodeURIComponent(keyId)}/status`,
      { method: "POST", body: JSON.stringify({ status, reason }) }
    ),

  getAuthRoles: () =>
    request<{
      auth_enforced: boolean;
      roles: Array<{ role: string; description: string }>;
      current_actor: { role: string; actor: string; exp: number } | null;
    }>("/api/auth/roles"),

  createAuthSession: (role: string, actorName: string) =>
    request<{ token: string; role: string; actor_name: string; auth_enforced: boolean }>(
      "/api/auth/session",
      { method: "POST", body: JSON.stringify({ role, actor_name: actorName }) }
    ),

  listAudit: (params: Record<string, string | number | undefined>) => {
    const query = new URLSearchParams();
    Object.entries(params).forEach(([k, v]) => {
      if (v !== undefined && v !== "") query.set(k, String(v));
    });
    return request<{
      events: AuditEvent[];
      pagination: Pagination;
      chain_integrity: AuditChainIntegrity;
      checkpoints: AuditCheckpoint[];
      event_types: string[];
    }>(`/api/audit?${query.toString()}`);
  },

  createCheckpoint: () =>
    request<{ message: string; checkpoint: AuditCheckpoint }>("/api/audit/checkpoint", {
      method: "POST",
    }),

  verifyExternalCheckpoint: (checkpoint: Record<string, unknown>) =>
    request<{
      valid: boolean;
      signature_valid: boolean;
      head_matches_database: boolean;
      verdict: string;
      checkpoint_id?: string;
      chain_head_hash?: string;
      database_event_hash?: string | null;
      error?: string;
    }>("/api/audit/checkpoint/verify", {
      method: "POST",
      body: JSON.stringify(checkpoint),
    }),

  getCryptoStatus: () =>
    request<{
      capabilities: {
        algorithm: string;
        standard: string;
        nist_security_level: number;
        library: string;
        openssl_backend: string;
        mldsa65_supported: boolean;
        public_key_size_bytes: number;
        private_seed_size_bytes: number;
        signature_size_bytes: number;
        self_test: Record<string, unknown>;
      };
      active_key: PublicKeyInfo;
      hybrid_companion_key?: PublicKeyInfo | null;
      default_signing_mode?: string;
      public_keys: PublicKeyInfo[];
      runtime_metrics: {
        signatures_generated: number;
        verifications_passed: number;
        verifications_failed: number;
      };
      signature_context: string;
    }>("/api/crypto/status"),

  runSelfTest: () =>
    request<Record<string, unknown>>("/api/crypto/self-test", { method: "POST" }),

  demoSignVerify: (text: string, tamperText?: string) =>
    request<{
      canonical_input: string;
      sha256_hash: string;
      algorithm: string;
      standard: string;
      public_key_id: string;
      signature_size_bytes: number;
      signature_preview: string;
      original_verification_valid: boolean;
      tamper_check: {
        tampered_canonical: string;
        tampered_sha256: string;
        hash_match: boolean;
        signature_valid: boolean;
      } | null;
    }>("/api/crypto/demo-sign-verify", {
      method: "POST",
      body: JSON.stringify({
        text,
        ...(tamperText !== undefined ? { tamper_text: tamperText } : {}),
      }),
    }),

  runBenchmarks: (iterations = 20) =>
    request<BenchmarkResponse>(`/api/benchmarks?iterations=${iterations}`),

  getSettings: () =>
    request<{
      app_name: string;
      version: string;
      environment: string;
      prototype_mode: boolean;
      hash_algorithm: string;
      signature_algorithm: string;
      signature_standard: string;
      frontend_base_url: string;
      default_signing_mode?: string;
      auth_enforced?: boolean;
      database_engine: string;
      record_count: number;
      key_storage: PublicKeyInfo;
      valid_land_units: string[];
      valid_land_classifications: string[];
      limitations: string[];
    }>("/api/settings"),
};
