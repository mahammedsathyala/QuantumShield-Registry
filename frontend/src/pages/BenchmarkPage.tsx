import React, { useEffect, useState } from "react";
import { AlertTriangle, Gauge, Play } from "lucide-react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { ErrorAlert, LoadingState } from "../components/FeedbackStates";
import { TabHeroBanner } from "../components/TabHeroBanner";
import { api } from "../services/api";
import type { BenchmarkResponse } from "../types/registry";

export const BenchmarkPage: React.FC = () => {
  const [iterations, setIterations] = useState(100);
  const [data, setData] = useState<BenchmarkResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const run = async (iters = iterations) => {
    setLoading(true);
    setError(null);
    try {
      const res = await api.runBenchmarks(iters);
      setData(res);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to run live benchmarks.");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    run(100);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const signVerifyChart = data?.results.map((r) => ({
    name: r.algorithm.split(" ")[0],
    "Sign (mean ms)": r.sign.mean_ms,
    "Verify (mean ms)": r.verify.mean_ms,
  }));

  const sizeChart = data?.results.map((r) => ({
    name: r.algorithm.split(" ")[0],
    "Public Key (bytes)": r.public_key_bytes,
    "Signature (bytes)": r.signature_bytes,
  }));

  return (
    <div className="space-y-6">
      <TabHeroBanner
        eyebrow="Live Host Measurement • 100 Trials & p95"
        title="Cryptographic Performance Benchmark"
        description="Live backend measurements comparing classical (RSA-2048, ECDSA P-256, Ed25519) vs. post-quantum (ML-DSA-65) and Hybrid mode. Zero hardcoded numbers."
        imageSrc="/images/tabs/tab-benchmarks.jpg"
        imageAlt="Holographic cryptographic performance charts and latency gauge illustration"
        badge="Zero Hardcoded Data"
        actions={
          <div className="flex items-center gap-2 shrink-0">
            <select
              className="rounded-md border border-blue-400/40 bg-[#07193c]/90 px-3 py-2 text-xs font-medium text-white focus:outline-none focus:ring-2 focus:ring-cyan-400"
              value={iterations}
              onChange={(e) => setIterations(Number(e.target.value))}
            >
              <option value={20}>20 runs</option>
              <option value={50}>50 runs</option>
              <option value={100}>100 runs (SRS)</option>
              <option value={150}>150 runs</option>
            </select>
            <button type="button" onClick={() => run(iterations)} disabled={loading} className="btn-primary text-xs">
              <Play className="h-3.5 w-3.5" />
              {loading ? "Measuring..." : "Re-run Benchmark"}
            </button>
          </div>
        }
      />

      {error && <ErrorAlert message={error} onRetry={() => run(iterations)} />}

      {loading && !data ? (
        <LoadingState label="Executing live keygen, sign, and verify timings on backend..." />
      ) : (
        data && (
          <>
            <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
              <div className="panel">
                <div className="panel-header">
                  <div>
                    <h3 className="text-sm font-semibold text-slate-900">
                      Sign & Verify Latency (Mean ms)
                    </h3>
                    <p className="text-xs text-slate-500">
                      Lower is faster • {data.iterations} measured runs ({data.warmup_iterations ?? 5} discarded warm-up runs)
                    </p>
                  </div>
                </div>
                <div className="panel-body h-72">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={signVerifyChart} margin={{ top: 10, right: 16, left: -10, bottom: 0 }}>
                      <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" />
                      <XAxis dataKey="name" tick={{ fontSize: 12, fill: "#334155" }} />
                      <YAxis tick={{ fontSize: 11, fill: "#475569" }} />
                      <Tooltip />
                      <Legend wrapperStyle={{ fontSize: "12px" }} />
                      <Bar dataKey="Sign (mean ms)" fill="#1D4ED8" radius={[4, 4, 0, 0]} />
                      <Bar dataKey="Verify (mean ms)" fill="#0F172A" radius={[4, 4, 0, 0]} />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              </div>

              <div className="panel">
                <div className="panel-header">
                  <div>
                    <h3 className="text-sm font-semibold text-slate-900">
                      Artifact Size Comparison (Bytes)
                    </h3>
                    <p className="text-xs text-slate-500">
                      Trade-off of lattice-based post-quantum cryptography
                    </p>
                  </div>
                </div>
                <div className="panel-body h-72">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={sizeChart} margin={{ top: 10, right: 16, left: 0, bottom: 0 }}>
                      <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" />
                      <XAxis dataKey="name" tick={{ fontSize: 12, fill: "#334155" }} />
                      <YAxis tick={{ fontSize: 11, fill: "#475569" }} />
                      <Tooltip />
                      <Legend wrapperStyle={{ fontSize: "12px" }} />
                      <Bar dataKey="Public Key (bytes)" fill="#3B82F6" radius={[4, 4, 0, 0]} />
                      <Bar dataKey="Signature (bytes)" fill="#059669" radius={[4, 4, 0, 0]} />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              </div>
            </div>

            {/* Table */}
            <div className="panel overflow-hidden">
              <div className="panel-header">
                <div className="flex items-center gap-2">
                  <Gauge className="h-4 w-4 text-blue-600" />
                  <h3 className="text-sm font-semibold text-slate-900">Measured Results Table</h3>
                </div>
                <span className="text-xs text-slate-500">
                  Warm-up discarded: {data.warmup_iterations ?? 5} • Total elapsed: {data.total_elapsed_ms} ms • Payload: {data.payload_bytes} bytes
                </span>
              </div>
              <div className="overflow-x-auto">
                <table className="w-full text-xs">
                  <thead className="bg-slate-50 border-b border-slate-200 uppercase text-slate-500">
                    <tr>
                      <th className="px-4 py-3 text-left font-semibold">Algorithm</th>
                      <th className="px-4 py-3 text-left font-semibold">Quantum-Safe</th>
                      <th className="px-4 py-3 text-right font-semibold">Keygen Mean</th>
                      <th className="px-4 py-3 text-right font-semibold">Sign Mean</th>
                      <th className="px-4 py-3 text-right font-semibold">Sign Median</th>
                      <th className="px-4 py-3 text-right font-semibold">Sign p95</th>
                      <th className="px-4 py-3 text-right font-semibold">Verify Mean</th>
                      <th className="px-4 py-3 text-right font-semibold">Verify Median</th>
                      <th className="px-4 py-3 text-right font-semibold">Verify p95</th>
                      <th className="px-4 py-3 text-right font-semibold">Pub Key (B)</th>
                      <th className="px-4 py-3 text-right font-semibold">Sig Size (B)</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {data.results.map((r) => (
                      <tr
                        key={r.algorithm}
                        className={r.quantum_resistant ? "bg-blue-50/40" : "hover:bg-slate-50"}
                      >
                        <td className="px-4 py-3 font-semibold text-slate-900 whitespace-nowrap">
                          {r.algorithm}
                          <div className="text-[10px] font-normal text-slate-500">
                            {r.family} • {r.nist_category}
                          </div>
                        </td>
                        <td className="px-4 py-3 whitespace-nowrap">
                          <span
                            className={`rounded-full px-2 py-0.5 text-[10px] font-semibold border ${
                              r.quantum_resistant
                                ? "bg-emerald-50 text-emerald-700 border-emerald-200"
                                : "bg-amber-50 text-amber-800 border-amber-200"
                            }`}
                          >
                            {r.quantum_resistant ? "YES (PQC)" : "NO (Classical)"}
                          </span>
                        </td>
                        <td className="px-4 py-3 text-right font-mono">{r.keygen.mean_ms.toFixed(4)}</td>
                        <td className="px-4 py-3 text-right font-mono">{r.sign.mean_ms.toFixed(4)}</td>
                        <td className="px-4 py-3 text-right font-mono text-slate-700">{r.sign.median_ms.toFixed(4)}</td>
                        <td className="px-4 py-3 text-right font-mono text-slate-600">{(r.sign.p95_ms ?? r.sign.max_ms).toFixed(4)}</td>
                        <td className="px-4 py-3 text-right font-mono">{r.verify.mean_ms.toFixed(4)}</td>
                        <td className="px-4 py-3 text-right font-mono text-slate-700">{r.verify.median_ms.toFixed(4)}</td>
                        <td className="px-4 py-3 text-right font-mono text-slate-600">{(r.verify.p95_ms ?? r.verify.max_ms).toFixed(4)}</td>
                        <td className="px-4 py-3 text-right font-mono">{r.public_key_bytes}</td>
                        <td className="px-4 py-3 text-right font-mono">{r.signature_bytes}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>

            {/* Test Environment */}
            <div className="panel p-5 space-y-3">
              <h3 className="text-sm font-semibold text-slate-900">Test Environment Details</h3>
              <div className="grid grid-cols-2 md:grid-cols-3 lg:grid-cols-6 gap-3 text-xs">
                <div>
                  <p className="text-slate-500">Python</p>
                  <p className="font-mono font-semibold">{data.environment.python_version}</p>
                </div>
                <div>
                  <p className="text-slate-500">cryptography</p>
                  <p className="font-mono font-semibold">{data.environment.cryptography_version}</p>
                </div>
                <div className="col-span-2">
                  <p className="text-slate-500">OpenSSL Backend</p>
                  <p className="font-mono font-semibold">{data.environment.openssl_backend}</p>
                </div>
                <div>
                  <p className="text-slate-500">OS / Arch</p>
                  <p className="font-mono font-semibold">
                    {data.environment.os} ({data.environment.architecture})
                  </p>
                </div>
                <div>
                  <p className="text-slate-500">CPU Cores</p>
                  <p className="font-mono font-semibold">{data.environment.cpu_count ?? "—"}</p>
                </div>
              </div>
              <div className="pt-2 border-t border-slate-100 flex items-start gap-2 text-xs text-slate-600">
                <AlertTriangle className="h-4 w-4 text-amber-600 shrink-0 mt-0.5" />
                <p>{data.disclaimer}</p>
              </div>
            </div>
          </>
        )
      )}
    </div>
  );
};
