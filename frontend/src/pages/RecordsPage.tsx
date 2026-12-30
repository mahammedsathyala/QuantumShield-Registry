import React, { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { ArrowUpDown, ChevronLeft, ChevronRight, FilePlus2, Search } from "lucide-react";
import { EmptyState, ErrorAlert, LoadingState } from "../components/FeedbackStates";
import { HashDisplay } from "../components/HashDisplay";
import { StatusBadge } from "../components/StatusBadge";
import { TabHeroBanner } from "../components/TabHeroBanner";
import { useGovAuth } from "../context/GovAuthContext";
import { api } from "../services/api";
import type { LandRecord, Pagination } from "../types/registry";

export const RecordsPage: React.FC = () => {
  const { user } = useGovAuth();
  const [records, setRecords] = useState<LandRecord[]>([]);
  const [districts, setDistricts] = useState<string[]>([]);
  const [pagination, setPagination] = useState<Pagination>({
    page: 1,
    per_page: 10,
    total: 0,
    pages: 0,
    has_next: false,
    has_prev: false,
  });

  const [search, setSearch] = useState("");
  const [district, setDistrict] = useState("");
  const [status, setStatus] = useState("");
  const [dateFrom, setDateFrom] = useState("");
  const [sortBy, setSortBy] = useState("created_at");
  const [sortDir, setSortDir] = useState<"asc" | "desc">("desc");
  const [page, setPage] = useState(1);

  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const load = async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await api.listRecords({
        search: search || undefined,
        district: district || undefined,
        status: status || undefined,
        date_from: dateFrom || undefined,
        sort_by: sortBy,
        sort_dir: sortDir,
        page,
        per_page: 10,
      });
      setRecords(res.records);
      setPagination(res.pagination);
      setDistricts(res.facets.districts);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to fetch records.");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    load();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [district, status, dateFrom, sortBy, sortDir, page]);

  const handleSearchSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    setPage(1);
    load();
  };

  const toggleSort = (col: string) => {
    if (sortBy === col) {
      setSortDir((prev) => (prev === "asc" ? "desc" : "asc"));
    } else {
      setSortBy(col);
      setSortDir("asc");
    }
  };

  return (
    <div className="space-y-5">
      <TabHeroBanner
        eyebrow="Registry Archive"
        title="Registered Land Records"
        description="Signed confirms cryptographic signing at registration. Verified confirms a live SHA-256 and ML-DSA-65 integrity check passed."
        imageSrc="/images/tabs/tab-records.jpg"
        imageAlt="Structured digital land registry records archive vault illustration"
        badge="Canonicalized SHA-256"
        actions={
          user?.role === "VRO" ? (
            <Link to="/register" className="btn-primary shrink-0">
              <FilePlus2 className="h-4 w-4" />
              New Record
            </Link>
          ) : undefined
        }
      />

      {/* Filters */}
      <form onSubmit={handleSearchSubmit} className="panel p-4 grid grid-cols-1 md:grid-cols-12 gap-3">
        <div className="md:col-span-4 relative">
          <Search className="h-4 w-4 text-slate-400 absolute left-3 top-2.5" />
          <input
            type="text"
            className="form-input pl-9"
            placeholder="Search Registry ID, owner, or survey no..."
            value={search}
            onChange={(e) => setSearch(e.target.value)}
          />
        </div>
        <div className="md:col-span-2">
          <select
            className="form-input"
            value={district}
            onChange={(e) => {
              setDistrict(e.target.value);
              setPage(1);
            }}
          >
            <option value="">All Districts</option>
            {districts.map((d) => (
              <option key={d} value={d}>
                {d}
              </option>
            ))}
          </select>
        </div>
        <div className="md:col-span-2">
          <select
            className="form-input"
            value={status}
            onChange={(e) => {
              setStatus(e.target.value);
              setPage(1);
            }}
          >
            <option value="">All Statuses</option>
            <option value="VERIFIED">Verified</option>
            <option value="SIGNED">Signed</option>
            <option value="MODIFIED">Modified</option>
            <option value="FAILED">Failed</option>
            <option value="PENDING">Pending</option>
          </select>
        </div>
        <div className="md:col-span-2">
          <input
            type="date"
            className="form-input"
            title="Filter from registration date"
            value={dateFrom}
            onChange={(e) => {
              setDateFrom(e.target.value);
              setPage(1);
            }}
          />
        </div>
        <div className="md:col-span-2 flex gap-2">
          <button type="submit" className="btn-primary flex-1 text-xs">
            Search
          </button>
          <button
            type="button"
            onClick={() => {
              setSearch("");
              setDistrict("");
              setStatus("");
              setDateFrom("");
              setPage(1);
            }}
            className="btn-secondary text-xs px-3"
          >
            Reset
          </button>
        </div>
      </form>

      {error && <ErrorAlert message={error} onRetry={load} />}

      {loading ? (
        <LoadingState label="Querying registry database..." />
      ) : records.length === 0 ? (
        <EmptyState
          title="No Matching Records Found"
          description="Try clearing your filters or register a new synthetic land record."
          action={
            <Link to="/register" className="btn-primary text-xs">
              Register Land Record
            </Link>
          }
        />
      ) : (
        <div className="panel overflow-hidden">
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead className="bg-slate-50 border-b border-slate-200 text-xs uppercase text-slate-500">
                <tr>
                  <th className="px-4 py-3 text-left font-semibold">
                    <button
                      type="button"
                      onClick={() => toggleSort("registry_id")}
                      className="inline-flex items-center gap-1 hover:text-slate-800"
                    >
                      Registry ID <ArrowUpDown className="h-3 w-3" />
                    </button>
                  </th>
                  <th className="px-4 py-3 text-left font-semibold">
                    <button
                      type="button"
                      onClick={() => toggleSort("owner_full_name")}
                      className="inline-flex items-center gap-1 hover:text-slate-800"
                    >
                      Owner Name <ArrowUpDown className="h-3 w-3" />
                    </button>
                  </th>
                  <th className="px-4 py-3 text-left font-semibold">Survey No.</th>
                  <th className="px-4 py-3 text-left font-semibold">
                    <button
                      type="button"
                      onClick={() => toggleSort("district")}
                      className="inline-flex items-center gap-1 hover:text-slate-800"
                    >
                      District <ArrowUpDown className="h-3 w-3" />
                    </button>
                  </th>
                  <th className="px-4 py-3 text-left font-semibold">
                    <button
                      type="button"
                      onClick={() => toggleSort("registration_date")}
                      className="inline-flex items-center gap-1 hover:text-slate-800"
                    >
                      Reg. Date <ArrowUpDown className="h-3 w-3" />
                    </button>
                  </th>
                  <th className="px-4 py-3 text-left font-semibold">SHA-256 Hash</th>
                  <th className="px-4 py-3 text-left font-semibold">Signature</th>
                  <th className="px-4 py-3 text-left font-semibold">Verification</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {records.map((rec) => (
                  <tr key={rec.registry_id} className="hover:bg-slate-50 transition-colors">
                    <td className="px-4 py-3 font-mono text-xs font-semibold text-blue-700 whitespace-nowrap">
                      <Link to={`/records/${rec.registry_id}`} className="hover:underline">
                        {rec.registry_id}
                      </Link>
                      {rec.is_demo_data && (
                        <span className="ml-1.5 rounded bg-slate-100 px-1.5 py-0.5 text-[10px] font-sans font-medium text-slate-500">
                          SAMPLE
                        </span>
                      )}
                    </td>
                    <td className="px-4 py-3 text-slate-900 font-medium whitespace-nowrap">
                      {rec.owner_full_name}
                    </td>
                    <td className="px-4 py-3 text-slate-700 font-mono text-xs whitespace-nowrap">
                      {rec.survey_number}
                    </td>
                    <td className="px-4 py-3 text-slate-600 whitespace-nowrap">{rec.district}</td>
                    <td className="px-4 py-3 text-slate-600 whitespace-nowrap">
                      {rec.registration_date}
                    </td>
                    <td className="px-4 py-3">
                      <HashDisplay value={rec.sha256_hash} />
                    </td>
                    <td className="px-4 py-3 whitespace-nowrap">
                      <StatusBadge status={rec.signature_status} />
                    </td>
                    <td className="px-4 py-3 whitespace-nowrap">
                      <StatusBadge status={rec.verification_status} />
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          <div className="px-4 py-3 border-t border-slate-200 bg-slate-50 flex items-center justify-between text-xs text-slate-600">
            <span>
              Showing {records.length} of {pagination.total} records (Page {pagination.page} of{" "}
              {Math.max(1, pagination.pages)})
            </span>
            <div className="flex gap-2">
              <button
                type="button"
                disabled={!pagination.has_prev}
                onClick={() => setPage((p) => Math.max(1, p - 1))}
                className="btn-secondary px-2.5 py-1 text-xs"
              >
                <ChevronLeft className="h-3.5 w-3.5" /> Prev
              </button>
              <button
                type="button"
                disabled={!pagination.has_next}
                onClick={() => setPage((p) => p + 1)}
                className="btn-secondary px-2.5 py-1 text-xs"
              >
                Next <ChevronRight className="h-3.5 w-3.5" />
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
};
