import type {
  AuditChainIntegrity,
  AuditCheckpoint,
  AuditEvent,
  BenchmarkResponse,
  DashboardSummary,
  LandRecord,
  Pagination,
  PublicKeyInfo,
  RecordVersion,
  TamperSimulationReport,
  VerificationLog,
  VerificationReport,
} from "../types/registry";

const API_BASE = import.meta.env.VITE_API_BASE_URL || "";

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
  const res = await fetch(`${API_BASE}${path}`, {
    headers: {
      "Content-Type": "application/json",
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
    source: "API" | "QR" = "API"
  ): Promise<VerificationReport> => {
    // /verify returns 404 JSON body for NOT_FOUND which is a valid verification report state
    const res = await fetch(`${API_BASE}/api/records/${encodeURIComponent(registryId)}/verify`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ source }),
    });
    const data = await res.json().catch(() => ({}));
    if (res.status === 200 || res.status === 404) {
      return data as VerificationReport;
    }
    throw new ApiError(data.error || "Verification request failed", res.status);
  },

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
      database_engine: string;
      record_count: number;
      key_storage: PublicKeyInfo;
      valid_land_units: string[];
      valid_land_classifications: string[];
      limitations: string[];
    }>("/api/settings"),
};
