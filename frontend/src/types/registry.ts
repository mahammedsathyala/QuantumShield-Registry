export type VerificationState = "SIGNED" | "VERIFIED" | "FAILED" | "MODIFIED" | "PENDING";

export interface PublicKeyInfo {
  key_id: string;
  algorithm: string;
  standard: string;
  fingerprint_sha256: string;
  key_size_bytes: number;
  status?: string;
  purpose?: string;
  created_at?: string | null;
  storage_mode?: string;
  passphrase_source?: string;
  stored_in_sqlite?: boolean;
  private_key_exposed?: boolean;
}

export interface SignatureInfo {
  id: number;
  version: number;
  algorithm: string;
  standard: string;
  signing_mode?: string;
  signed_hash_sha256: string;
  signature_preview: string;
  signature_size_bytes: number;
  context_label: string;
  public_key_id: string | null;
  public_key_status?: string | null;
  public_key_fingerprint: string | null;
  classical_algorithm?: string | null;
  classical_signature_size_bytes?: number | null;
  signed_at: string | null;
}

export interface LandRecord {
  registry_id: string;
  state?: string;
  owner_full_name: string;
  guardian_name: string;
  district: string;
  mandal: string;
  village: string;
  survey_number: string;
  subdivision_no?: string;
  plot_number: string;
  land_area: string;
  land_unit: string;
  land_classification: string;
  registration_date: string;
  document_reference_number: string;
  additional_notes: string;
  current_version: number;
  sha256_hash: string;
  signature_status: string;
  verification_status: VerificationState;
  last_verified_at: string | null;
  is_demo_data: boolean;
  algorithm: string;
  key_id: string | null;
  created_at: string | null;
  updated_at: string | null;
  canonical_payload?: string;
  signature?: SignatureInfo | null;
}

export interface RecordVersion {
  version: number;
  registry_id: string;
  owner_full_name?: string | null;
  payload_schema?: string;
  previous_version_hash?: string;
  sha256_hash: string;
  transaction_id?: string | null;
  created_by?: string;
  change_summary: string;
  signature_algorithm: string | null;
  public_key_id?: string | null;
  signed_at: string | null;
  created_at: string | null;
}

export interface OwnershipTransfer {
  transaction_id: string;
  registry_id: string;
  base_version_no: number;
  previous_owner_name: string;
  new_owner_name: string;
  transfer_date: string;
  approval_ref: string;
  status: "PENDING" | "APPROVED" | "REJECTED";
  requested_by: string;
  requested_at: string | null;
  decided_by: string | null;
  decided_at: string | null;
  decision_reason: string | null;
  resulting_version_no: number | null;
}

export interface PublicSummary {
  registry_id: string;
  masked_owner_name: string;
  state: string;
  district: string;
  mandal: string;
  village: string;
  survey_number: string;
  subdivision_no?: string;
  plot_number?: string;
  land_area: string;
  land_unit: string;
  land_classification: string;
  registration_date?: string;
  document_reference_number?: string;
  current_version: number;
  verified_version: number;
  is_superseded: boolean;
}

export interface VerificationLog {
  id: number;
  registry_id: string;
  source: string;
  original_hash: string | null;
  calculated_hash: string | null;
  hash_match: boolean;
  signature_valid: boolean;
  final_status: "VALID" | "FAILED" | "NOT_FOUND";
  failure_reason: string | null;
  verified_at: string | null;
}

export interface VerificationReport {
  registry_id: string;
  final_status: "VALID" | "FAILED" | "NOT_FOUND";
  status_detail?: string;
  is_superseded?: boolean;
  latest_version?: number;
  record_status?: VerificationState;
  version?: number;
  original_hash: string | null;
  calculated_hash: string | null;
  hash_match: boolean;
  hash_comparison_result: string;
  chain_intact?: boolean;
  key_pin_verified?: boolean;
  signature_valid: boolean;
  signature_verification_result: string;
  algorithm: string;
  standard: string;
  signing_mode?: string;
  classical_algorithm?: string | null;
  classical_signature_valid?: boolean | null;
  public_key?: PublicKeyInfo | null;
  public_key_status?: string | null;
  key_status_notice?: string | null;
  signature_size_bytes?: number | null;
  source: string;
  failure_reason: string | null;
  verified_at: string;
  public_summary?: PublicSummary;
  record?: LandRecord | null;
  legal_disclaimer?: string;
}

export interface TamperSimulationReport {
  registry_id: string;
  sandbox_only: boolean;
  database_record_altered: boolean;
  tampered_field: string;
  original_value: string | null;
  tampered_value: string;
  original_hash: string;
  calculated_hash: string;
  hash_match: boolean;
  hash_comparison_result: string;
  signature_valid: boolean;
  signature_verification_result: string;
  algorithm: string;
  final_status: "VALID" | "FAILED";
  failure_reason: string | null;
  verified_at: string;
}

export interface AuditEvent {
  id: number;
  event_id: string;
  registry_id: string | null;
  event_type: string;
  timestamp: string;
  previous_event_hash: string;
  current_event_hash: string;
  event_details: Record<string, unknown>;
}

export interface AuditCheckpoint {
  checkpoint_id: string;
  sequence_number: number;
  event_count: number;
  chain_head_event_id: string;
  chain_head_hash: string;
  algorithm: string;
  public_key_id: string | null;
  public_key_fingerprint: string | null;
  signature_b64: string;
  created_at: string;
}

export interface AuditChainIntegrity {
  status: "VALID" | "TAMPERED" | "EMPTY";
  chain_valid: boolean;
  total_events: number;
  broken_events: Array<Record<string, unknown>>;
  chain_head_event_id?: string | null;
  chain_head_hash?: string | null;
  checkpoint_verification?: Record<string, unknown> | null;
  security_limitation?: string;
  note?: string;
}

export interface DashboardSummary {
  stats: {
    total_records: number;
    signed_records: number;
    verified_records: number;
    failed_verifications: number;
    tamper_events: number;
  };
  status_distribution: Array<{ status: string; count: number }>;
  registration_activity: Array<{ date: string; registrations: number }>;
  district_distribution: Array<{ district: string; count: number }>;
  recent_records: LandRecord[];
  recent_audit_events: AuditEvent[];
  crypto_summary: {
    hash_algorithm: string;
    signature_algorithm: string;
    signature_standard: string;
    key_id: string;
    public_key_fingerprint: string;
    audit_chain_status: string;
    audit_event_count: number;
  };
  prototype_notice: string;
}

export interface BenchmarkEntry {
  algorithm: string;
  family: string;
  quantum_resistant: boolean;
  nist_category: string;
  keygen_iterations: number;
  warmup_iterations?: number;
  sign_verify_iterations: number;
  keygen: { mean_ms: number; median_ms: number; p95_ms?: number; min_ms: number; max_ms: number };
  sign: { mean_ms: number; median_ms: number; p95_ms?: number; min_ms: number; max_ms: number };
  verify: { mean_ms: number; median_ms: number; p95_ms?: number; min_ms: number; max_ms: number };
  public_key_bytes: number;
  private_key_bytes: number;
  signature_bytes: number;
}

export interface BenchmarkResponse {
  measured_at: string;
  iterations: number;
  warmup_iterations?: number;
  total_elapsed_ms: number;
  payload_bytes: number;
  results: BenchmarkEntry[];
  environment: {
    python_version: string;
    cryptography_version: string;
    openssl_backend: string;
    os: string;
    architecture: string;
    cpu_count: number | null;
  };
  disclaimer: string;
}

export interface OfflineProofReport {
  valid: boolean;
  verdict: string;
  offline_stateless?: boolean;
  registry_id?: string | null;
  version?: number | null;
  signing_mode?: string;
  algorithm?: string;
  public_key_id?: string | null;
  original_hash?: string;
  calculated_hash?: string;
  hash_match?: boolean;
  pqc_signature_valid?: boolean;
  classical_signature_valid?: boolean | null;
  verified_at?: string;
  error?: string;
}

export interface RewriteSimulationReport {
  sandbox_only: boolean;
  database_altered: boolean;
  checkpoint_id: string;
  mutated_event_id: string;
  hash_chain_alone_detects_rewrite: boolean;
  checkpoint_detects_rewrite: boolean;
  original_signed_head_hash: string;
  rewritten_head_hash: string | null;
  verdict: string;
  explanation: string;
}

export interface Pagination {
  page: number;
  per_page: number;
  total: number;
  pages: number;
  has_next: boolean;
  has_prev: boolean;
}
