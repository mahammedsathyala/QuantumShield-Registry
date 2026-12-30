import React, { useState } from "react";
import { Link } from "react-router-dom";
import { CheckCircle2, FilePlus2, QrCode, ShieldCheck } from "lucide-react";
import { HashDisplay } from "../components/HashDisplay";
import { StatusBadge } from "../components/StatusBadge";
import { TabHeroBanner } from "../components/TabHeroBanner";
import { useGovAuth } from "../context/GovAuthContext";
import { api, ApiError } from "../services/api";
import type { LandRecord } from "../types/registry";

const LAND_UNITS = ["Sq. Yards", "Sq. Feet", "Sq. Meters", "Acres", "Hectares", "Guntas", "Cents"];
const CLASSIFICATIONS = [
  "Residential",
  "Agricultural",
  "Commercial",
  "Industrial",
  "Government / Public",
  "Mixed Use",
];

const INITIAL_FORM = {
  state: "Telangana",
  owner_full_name: "",
  guardian_name: "",
  district: "",
  mandal: "",
  village: "",
  survey_number: "",
  subdivision_no: "",
  plot_number: "",
  land_area: "",
  land_unit: "Sq. Yards",
  land_classification: "Residential",
  registration_date: new Date().toISOString().slice(0, 10),
  document_reference_number: "",
  additional_notes: "",
};

export const RegistrationPage: React.FC = () => {
  const { user } = useGovAuth();
  const canRegister = user?.role === "VRO";
  const [form, setForm] = useState(INITIAL_FORM);
  const [signingMode, setSigningMode] = useState<"mldsa65" | "hybrid">("mldsa65");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [fieldErrors, setFieldErrors] = useState<Record<string, string>>({});
  const [createdRecord, setCreatedRecord] = useState<LandRecord | null>(null);

  const handleChange = (field: keyof typeof INITIAL_FORM, value: string) => {
    setForm((prev) => ({ ...prev, [field]: value }));
    if (fieldErrors[field]) {
      setFieldErrors((prev) => {
        const next = { ...prev };
        delete next[field];
        return next;
      });
    }
  };

  const fillSyntheticExample = () => {
    const suffix = Math.floor(1000 + Math.random() * 9000);
    setForm({
      state: "Telangana",
      owner_full_name: "Rohan Verma (Sample)",
      guardian_name: "Suresh Verma",
      district: "Hyderabad",
      mandal: "Serilingampally",
      village: "Kondapur",
      survey_number: `118/${suffix % 9 + 1}`,
      subdivision_no: `SUB-${suffix % 50}`,
      plot_number: `P-${suffix % 99 + 1}`,
      land_area: "267.5",
      land_unit: "Sq. Yards",
      land_classification: "Residential",
      registration_date: new Date().toISOString().slice(0, 10),
      document_reference_number: `SYN-EVAL-${suffix}`,
      additional_notes: "Generated for workflow verification.",
    });
    setFieldErrors({});
    setError(null);
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setSubmitting(true);
    setError(null);
    setFieldErrors({});

    try {
      const res = await api.createRecord({
        ...form,
        is_demo_data: true,
        signing_mode: signingMode,
      });
      setCreatedRecord(res.record);
      setForm(INITIAL_FORM);
    } catch (err) {
      if (err instanceof ApiError) {
        setError(err.message);
        if (err.fieldErrors) setFieldErrors(err.fieldErrors);
      } else {
        setError("Unable to register record. Verify backend connectivity.");
      }
    } finally {
      setSubmitting(false);
    }
  };

  const fieldError = (name: string) =>
    fieldErrors[name] ? <p className="mt-1 text-xs text-red-600">{fieldErrors[name]}</p> : null;

  return (
    <div className="space-y-6 max-w-5xl">
      <TabHeroBanner
        eyebrow="Registration Module • FIPS 204"
        title="Register Synthetic Land Record"
        description="Fields are canonicalized server-side, hashed with SHA-256, and signed using FIPS 204 ML-DSA-65 before committing. Private signing keys never leave the backend."
        imageSrc="/images/tabs/tab-registration.jpg"
        imageAlt="Holographic land parcel deed and cryptographic registration illustration"
        badge="Duplicate Protection"
        actions={
          canRegister ? (
            <button
              type="button"
              onClick={fillSyntheticExample}
              className="inline-flex items-center gap-2 rounded-md border border-cyan-400/40 bg-[#07193c]/85 px-4 py-2 text-sm font-medium text-cyan-100 hover:bg-blue-900/75 transition-colors backdrop-blur-sm"
            >
              Fill Synthetic Sample
            </button>
          ) : undefined
        }
      />

      {!canRegister && (
        <div className="panel border-amber-200 bg-amber-50/70 px-5 py-4 text-xs text-amber-900">
          Only <strong>VRO</strong> accounts can register new land records. Your current role (
          <strong className="font-mono">{user?.role}</strong>) has read-only access on this page.
        </div>
      )}

      {createdRecord && (
        <div className="panel border-emerald-300 bg-emerald-50/40 overflow-hidden">
          <div className="px-5 py-4 bg-emerald-50 border-b border-emerald-200 flex items-center justify-between gap-3">
            <div className="flex items-center gap-2.5 text-emerald-900">
              <CheckCircle2 className="h-5 w-5 text-emerald-600" />
              <div>
                <p className="text-sm font-semibold">
                  Record Registered & Digitally Signed (ML-DSA-65)
                </p>
                <p className="text-xs text-emerald-700">
                  Database transaction committed successfully. Note: Signed does not mean legally
                  verified.
                </p>
              </div>
            </div>
            <StatusBadge status={createdRecord.verification_status} size="md" />
          </div>
          <div className="p-5 grid grid-cols-1 md:grid-cols-3 gap-5 items-center">
            <div className="md:col-span-2 space-y-2.5 text-sm">
              <div className="flex flex-wrap items-center gap-2">
                <span className="text-slate-500">Registry ID:</span>
                <span className="font-mono font-bold text-blue-700 text-base">
                  {createdRecord.registry_id}
                </span>
              </div>
              <div>
                <span className="text-slate-500 text-xs block mb-1">Canonical SHA-256 Hash</span>
                <HashDisplay value={createdRecord.sha256_hash} full />
              </div>
              <div className="text-xs text-slate-600 flex flex-wrap gap-4 pt-1">
                <span>
                  Algorithm: <strong>{createdRecord.algorithm}</strong>
                </span>
                <span>
                  Key ID: <strong className="font-mono">{createdRecord.key_id}</strong>
                </span>
                <span>
                  Signature Size:{" "}
                  <strong>{createdRecord.signature?.signature_size_bytes || 3309} bytes</strong>
                </span>
              </div>
              <div className="flex flex-wrap gap-2.5 pt-3">
                <Link to={`/verify?id=${createdRecord.registry_id}`} className="btn-primary text-xs">
                  <ShieldCheck className="h-3.5 w-3.5" />
                  Verify This Record Now
                </Link>
                <Link to={`/records/${createdRecord.registry_id}`} className="btn-secondary text-xs">
                  View Full Record Details
                </Link>
              </div>
            </div>
            <div className="flex flex-col items-center justify-center bg-white border border-emerald-200 rounded-lg p-3">
              <img
                src={api.getQrImageUrl(createdRecord.registry_id)}
                alt={`QR code for ${createdRecord.registry_id}`}
                className="h-32 w-32 object-contain"
              />
              <span className="text-[11px] text-slate-500 mt-2 flex items-center gap-1">
                <QrCode className="h-3 w-3" /> Verification URL QR
              </span>
            </div>
          </div>
        </div>
      )}

      <form onSubmit={handleSubmit} className="panel">
        <div className="panel-header">
          <div className="flex items-center gap-2">
            <FilePlus2 className="h-4 w-4 text-blue-600" />
            <h3 className="text-sm font-semibold text-slate-900">Land Ownership & Parcel Details</h3>
          </div>
          <span className="text-xs text-slate-500">All fields marked * are required</span>
        </div>

        <div className="panel-body space-y-5">
          {error && (
            <div className="rounded-md border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">
              {error}
            </div>
          )}

          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            <div>
              <label className="form-label">Owner Full Name *</label>
              <input
                type="text"
                className="form-input"
                placeholder="e.g., Ananya Rao Deshmukh"
                value={form.owner_full_name}
                onChange={(e) => handleChange("owner_full_name", e.target.value)}
              />
              {fieldError("owner_full_name")}
            </div>
            <div>
              <label className="form-label">Father / Guardian Name *</label>
              <input
                type="text"
                className="form-input"
                placeholder="e.g., Srinivas Rao Deshmukh"
                value={form.guardian_name}
                onChange={(e) => handleChange("guardian_name", e.target.value)}
              />
              {fieldError("guardian_name")}
            </div>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-4 gap-4">
            <div>
              <label className="form-label">State *</label>
              <input
                type="text"
                className="form-input"
                placeholder="e.g., Telangana"
                value={form.state}
                onChange={(e) => handleChange("state", e.target.value)}
              />
              {fieldError("state")}
            </div>
            <div>
              <label className="form-label">District *</label>
              <input
                type="text"
                className="form-input"
                placeholder="e.g., Hyderabad"
                value={form.district}
                onChange={(e) => handleChange("district", e.target.value)}
              />
              {fieldError("district")}
            </div>
            <div>
              <label className="form-label">Mandal *</label>
              <input
                type="text"
                className="form-input"
                placeholder="e.g., Serilingampally"
                value={form.mandal}
                onChange={(e) => handleChange("mandal", e.target.value)}
              />
              {fieldError("mandal")}
            </div>
            <div>
              <label className="form-label">Village *</label>
              <input
                type="text"
                className="form-input"
                placeholder="e.g., Gachibowli"
                value={form.village}
                onChange={(e) => handleChange("village", e.target.value)}
              />
              {fieldError("village")}
            </div>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-4">
            <div>
              <label className="form-label">Survey Number *</label>
              <input
                type="text"
                className="form-input"
                placeholder="e.g., 142/A"
                value={form.survey_number}
                onChange={(e) => handleChange("survey_number", e.target.value)}
              />
              {fieldError("survey_number")}
            </div>
            <div>
              <label className="form-label">Plot Number *</label>
              <input
                type="text"
                className="form-input"
                placeholder="e.g., P-18"
                value={form.plot_number}
                onChange={(e) => handleChange("plot_number", e.target.value)}
              />
              {fieldError("plot_number")}
            </div>
            <div>
              <label className="form-label">Land Area *</label>
              <input
                type="number"
                step="any"
                min="0.0001"
                className="form-input"
                placeholder="e.g., 320"
                value={form.land_area}
                onChange={(e) => handleChange("land_area", e.target.value)}
              />
              {fieldError("land_area")}
            </div>
            <div>
              <label className="form-label">Land Unit *</label>
              <select
                className="form-input"
                value={form.land_unit}
                onChange={(e) => handleChange("land_unit", e.target.value)}
              >
                {LAND_UNITS.map((u) => (
                  <option key={u} value={u}>
                    {u}
                  </option>
                ))}
              </select>
              {fieldError("land_unit")}
            </div>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
            <div>
              <label className="form-label">Land Classification *</label>
              <select
                className="form-input"
                value={form.land_classification}
                onChange={(e) => handleChange("land_classification", e.target.value)}
              >
                {CLASSIFICATIONS.map((c) => (
                  <option key={c} value={c}>
                    {c}
                  </option>
                ))}
              </select>
              {fieldError("land_classification")}
            </div>
            <div>
              <label className="form-label">Registration Date *</label>
              <input
                type="date"
                className="form-input"
                value={form.registration_date}
                onChange={(e) => handleChange("registration_date", e.target.value)}
              />
              {fieldError("registration_date")}
            </div>
            <div>
              <label className="form-label">Document Reference Number *</label>
              <input
                type="text"
                className="form-input"
                placeholder="e.g., SYN-DOC-2026-1001"
                value={form.document_reference_number}
                onChange={(e) => handleChange("document_reference_number", e.target.value)}
              />
              {fieldError("document_reference_number")}
            </div>
          </div>

          <div>
            <label className="form-label">Additional Notes</label>
            <textarea
              rows={3}
              className="form-input"
              placeholder="Optional synthetic notes included in the SHA-256 canonical payload..."
              value={form.additional_notes}
              onChange={(e) => handleChange("additional_notes", e.target.value)}
            />
            {fieldError("additional_notes")}
          </div>

          <div className="pt-3 border-t border-slate-200 space-y-3">
            <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
              <div>
                <p className="text-xs font-semibold text-slate-700">Cryptographic Signing Mode</p>
                <p className="text-[11px] text-slate-500">
                  Pure FIPS 204 ML-DSA-65 or Dual Hybrid (Ed25519 + ML-DSA-65) migration mode.
                </p>
              </div>
              <div className="inline-flex rounded-md border border-slate-300 bg-slate-50 p-0.5 text-xs">
                <button
                  type="button"
                  onClick={() => setSigningMode("mldsa65")}
                  className={`px-3 py-1.5 rounded font-medium transition-colors ${
                    signingMode === "mldsa65"
                      ? "bg-blue-600 text-white shadow-sm"
                      : "text-slate-600 hover:text-slate-900"
                  }`}
                >
                  ML-DSA-65 (PQC)
                </button>
                <button
                  type="button"
                  onClick={() => setSigningMode("hybrid")}
                  className={`px-3 py-1.5 rounded font-medium transition-colors ${
                    signingMode === "hybrid"
                      ? "bg-blue-600 text-white shadow-sm"
                      : "text-slate-600 hover:text-slate-900"
                  }`}
                >
                  Hybrid (Ed25519 + ML-DSA-65)
                </button>
              </div>
            </div>
            <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
              <p className="text-xs text-slate-500">
                {signingMode === "hybrid"
                  ? "Signs canonical SHA-256 payload with both Ed25519 (64B) and ML-DSA-65 (3,309B)."
                  : "Signs canonical SHA-256 payload with a 3,309-byte ML-DSA-65 (FIPS 204) signature."}
              </p>
              <button type="submit" disabled={submitting || !canRegister} className="btn-primary">
                <FilePlus2 className="h-4 w-4" />
                {submitting ? "Hashing & Signing..." : "Register & Sign Record"}
              </button>
            </div>
          </div>
        </div>
      </form>
    </div>
  );
};
