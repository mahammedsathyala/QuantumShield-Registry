import React from "react";
import { BookOpen, CheckSquare, PlayCircle, Server, Shield } from "lucide-react";
import { DemoVideo } from "../components/DemoVideo";
import { TabHeroBanner } from "../components/TabHeroBanner";

const ENDPOINTS = [
  ["POST", "/api/records", "Validate, canonicalize, SHA-256 hash, sign with ML-DSA-65, and persist"],
  ["GET", "/api/records", "List records with search, district/status/date filters, sort & pagination"],
  ["GET", "/api/records/{id}", "Fetch full parcel record, canonical JSON, and signature metadata"],
  ["POST", "/api/records/{id}/versions", "Create authorized re-signed record version"],
  ["POST", "/api/records/{id}/verify", "Live SHA-256 recomputation + ML-DSA-65 verification"],
  ["POST", "/api/records/{id}/tamper-simulation", "Read-only sandbox tamper detection test"],
  ["GET", "/api/records/{id}/history", "Fetch version history and verification logs"],
  ["GET", "/api/records/{id}/qr", "Generate PNG QR code containing public verification URL"],
  ["GET", "/api/audit", "Hash-linked audit log with live chain verification"],
  ["POST", "/api/audit/checkpoint", "Sign current chain head with ML-DSA-65"],
  ["POST", "/api/audit/checkpoint/verify", "Verify exported checkpoint JSON against live DB"],
  ["GET", "/api/dashboard", "Aggregate real metrics directly from SQLite"],
  ["GET", "/api/benchmarks", "Live RSA-2048, ECDSA P-256, Ed25519, ML-DSA-65 benchmark"],
  ["GET", "/api/crypto/status", "Active algorithm, public key metadata & self-test"],
];

const DEMO_STEPS = [
  "Open Overview Dashboard and click 'Load Synthetic Demo' (or start empty).",
  "Go to Land Registration, fill a synthetic sample, and click 'Register & Sign Record'.",
  "Observe the generated Registry ID, canonical SHA-256 hash, ML-DSA-65 signature size, and QR code.",
  "Open Record Verification and verify the newly created Registry ID → status shows VALID.",
  "Use the Controlled Tamper-Detection Sandbox to alter 'Land Area' → status shows FAILED.",
  "Repeat with 'flip bits in byte 16 of the ML-DSA-65 signature' → hash matches, signature FAILS.",
  "Open QR Verification and click 'Simulate QR Scan' to verify via the public /verify/:id route.",
  "Open Audit Trail to inspect every hash-linked event and export a signed ML-DSA-65 checkpoint.",
  "Open Performance Benchmark to compare real host-measured latencies and byte sizes.",
];

export const DocumentationPage: React.FC = () => {
  return (
    <div className="space-y-6 max-w-5xl">
      <TabHeroBanner
        eyebrow="Architecture & API Reference"
        title="System Documentation"
        description="Layered architecture overview, REST API contract, evaluator walkthrough, concept demo video, and honest prototype security boundaries."
        imageSrc="/images/tabs/tab-documentation.jpg"
        imageAlt="Layered isometric system architecture blueprint illustration"
        badge="SRS v1.0 Aligned"
      />

      {/* How It Works Demo Video */}
      <section aria-labelledby="how-it-works-heading" className="panel overflow-hidden border-blue-900/20">
        <div className="panel-header bg-[#041433] border-b border-blue-500/25">
          <div className="flex items-center gap-2">
            <PlayCircle className="h-4 w-4 text-cyan-300" />
            <h3 id="how-it-works-heading" className="text-sm font-semibold text-white">
              How It Works
            </h3>
          </div>
          <span className="rounded-full bg-blue-600/25 border border-blue-400/30 px-2.5 py-0.5 text-[11px] font-medium text-sky-200">
            ML-DSA-65 • SHA-256
          </span>
        </div>
        <div className="panel-body bg-gradient-to-b from-[#041433] to-[#020c22] p-4 sm:p-6">
          <div className="mx-auto max-w-3xl">
            <DemoVideo variant="dark" />
          </div>
        </div>
      </section>

      {/* Pipeline Architecture */}
      <div className="panel">
        <div className="panel-header">
          <div className="flex items-center gap-2">
            <Shield className="h-4 w-4 text-blue-600" />
            <h3 className="text-sm font-semibold text-slate-900">
              End-to-End Cryptographic Pipeline
            </h3>
          </div>
        </div>
        <div className="panel-body grid grid-cols-1 md:grid-cols-5 gap-3 text-xs">
          {[
            ["1. Register", "Validated synthetic parcel data submitted to Flask API"],
            ["2. Canonicalize", "Deterministic sorted UTF-8 JSON & Decimal normalization"],
            ["3. SHA-256", "256-bit digest generated for content integrity checking"],
            ["4. ML-DSA-65", "FIPS 204 detached signature (3,309B) via backend keystore"],
            ["5. Audit Chain", "Hash-linked event log + ML-DSA-65 signed checkpoints"],
          ].map(([title, desc]) => (
            <div key={title} className="rounded-md bg-slate-50 border border-slate-200 p-3">
              <p className="font-bold text-slate-900">{title}</p>
              <p className="text-slate-600 mt-1 leading-relaxed">{desc}</p>
            </div>
          ))}
        </div>
      </div>

      {/* API Reference */}
      <div className="panel overflow-hidden">
        <div className="panel-header">
          <div className="flex items-center gap-2">
            <Server className="h-4 w-4 text-blue-600" />
            <h3 className="text-sm font-semibold text-slate-900">REST API Endpoints</h3>
          </div>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-xs">
            <thead className="bg-slate-50 border-b border-slate-200 uppercase text-slate-500">
              <tr>
                <th className="px-4 py-2.5 text-left font-semibold">Method</th>
                <th className="px-4 py-2.5 text-left font-semibold">Path</th>
                <th className="px-4 py-2.5 text-left font-semibold">Purpose</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {ENDPOINTS.map(([method, path, desc]) => (
                <tr key={`${method}-${path}`}>
                  <td className="px-4 py-2.5">
                    <span
                      className={`font-mono font-bold px-2 py-0.5 rounded text-[10px] ${
                        method === "GET"
                          ? "bg-blue-50 text-blue-700"
                          : "bg-emerald-50 text-emerald-700"
                      }`}
                    >
                      {method}
                    </span>
                  </td>
                  <td className="px-4 py-2.5 font-mono text-slate-900 whitespace-nowrap">{path}</td>
                  <td className="px-4 py-2.5 text-slate-600">{desc}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      {/* Evaluator Walkthrough */}
      <div className="panel">
        <div className="panel-header">
          <div className="flex items-center gap-2">
            <CheckSquare className="h-4 w-4 text-emerald-600" />
            <h3 className="text-sm font-semibold text-slate-900">
              Hackathon Evaluator Demo Sequence
            </h3>
          </div>
        </div>
        <ol className="panel-body list-decimal pl-9 space-y-2 text-xs text-slate-700">
          {DEMO_STEPS.map((step, i) => (
            <li key={i} className="leading-relaxed">
              {step}
            </li>
          ))}
        </ol>
      </div>

      <div className="panel p-5 space-y-2 text-xs text-slate-700">
        <div className="flex items-center gap-2 text-slate-900 font-semibold text-sm">
          <BookOpen className="h-4 w-4 text-blue-600" />
          Prototype Scope & Honesty Statement
        </div>
        <ul className="list-disc pl-5 space-y-1">
          <li>Uses synthetic/demo data exclusively; no connection to government land databases.</li>
          <li>Cryptographic validity verifies data integrity since signing, not legal land ownership.</li>
          <li>No algorithm is claimed to be unconditionally &ldquo;quantum-proof&rdquo;.</li>
          <li>Private signing keys reside solely in a local encrypted dev keystore on the backend.</li>
        </ul>
      </div>
    </div>
  );
};
