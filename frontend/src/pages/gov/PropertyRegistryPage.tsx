import React, { useCallback, useEffect, useMemo, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import {
  ArrowUpDown,
  ChevronLeft,
  ChevronRight,
  Download,
  ExternalLink,
  Eye,
  FilePlus2,
  Filter,
  Search,
  X,
} from "lucide-react";
import { ErrorAlert } from "../../components/FeedbackStates";
import { GovStatusBadge } from "../../components/GovPropertyComponents";
import {
  GovEmptyState,
  GovPageHeader,
  GovTableSkeleton,
  GovWorkflowTimeline,
} from "../../components/gov/GovUiKit";
import { useGovAuth } from "../../context/GovAuthContext";
import { getRoleDashboardPath, govApi, type GovProperty } from "../../services/govApi";
import { formatDateTime } from "../../utils/format";

type SortField = "application_id" | "owner_full_name" | "registration_date" | "workflow_status";

export const PropertyRegistryPage: React.FC = () => {
  const { user } = useGovAuth();
  const [searchParams, setSearchParams] = useSearchParams();

  const [allRecords, setAllRecords] = useState<GovProperty[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [search, setSearch] = useState(searchParams.get("q") || "");
  const [statusFilter, setStatusFilter] = useState(searchParams.get("status") || "");
  const [districtFilter, setDistrictFilter] = useState("");
  const [mandalFilter, setMandalFilter] = useState("");
  const [duplicatesOnly, setDuplicatesOnly] = useState(searchParams.get("duplicates") === "true");
  const [showFilters, setShowFilters] = useState(
    Boolean(searchParams.get("status") || searchParams.get("duplicates"))
  );

  const [sortField, setSortField] = useState<SortField>("registration_date");
  const [sortDir, setSortDir] = useState<"asc" | "desc">("desc");
  const [page, setPage] = useState(1);
  const [perPage, setPerPage] = useState(10);
  const [preview, setPreview] = useState<GovProperty | null>(null);

  const loadRecords = useCallback(async () => {
    setError(null);
    setLoading(true);
    try {
      const res = await govApi.listProperties();
      setAllRecords(res.properties);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load property registry.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadRecords();
  }, [loadRecords]);

  useEffect(() => {
    const q = searchParams.get("q");
    const st = searchParams.get("status");
    const dup = searchParams.get("duplicates");
    if (q !== null) setSearch(q);
    if (st !== null) setStatusFilter(st);
    if (dup !== null) setDuplicatesOnly(dup === "true");
  }, [searchParams]);

  const districts = useMemo(
    () => Array.from(new Set(allRecords.map((r) => r.district))).sort(),
    [allRecords]
  );
  const mandals = useMemo(
    () =>
      Array.from(
        new Set(
          allRecords
            .filter((r) => !districtFilter || r.district === districtFilter)
            .map((r) => r.mandal)
        )
      ).sort(),
    [allRecords, districtFilter]
  );

  const filtered = useMemo(() => {
    const term = search.trim().toLowerCase();
    return allRecords
      .filter((r) => {
        if (statusFilter && r.workflow_status !== statusFilter) return false;
        if (districtFilter && r.district !== districtFilter) return false;
        if (mandalFilter && r.mandal !== mandalFilter) return false;
        if (duplicatesOnly && !r.is_duplicate_suspect) return false;
        if (term) {
          const hay = [
            r.application_id,
            r.owner_full_name,
            r.survey_number,
            r.district,
            r.mandal,
            r.village,
            r.linked_registry_id || "",
          ]
            .join(" ")
            .toLowerCase();
          if (!hay.includes(term)) return false;
        }
        return true;
      })
      .sort((a, b) => {
        const av = String(a[sortField] || "").toLowerCase();
        const bv = String(b[sortField] || "").toLowerCase();
        return sortDir === "asc" ? av.localeCompare(bv) : bv.localeCompare(av);
      });
  }, [allRecords, search, statusFilter, districtFilter, mandalFilter, duplicatesOnly, sortField, sortDir]);

  const totalPages = Math.max(1, Math.ceil(filtered.length / perPage));
  const safePage = Math.min(page, totalPages);
  const paged = filtered.slice((safePage - 1) * perPage, safePage * perPage);

  const toggleSort = (field: SortField) => {
    if (sortField === field) {
      setSortDir((d) => (d === "asc" ? "desc" : "asc"));
    } else {
      setSortField(field);
      setSortDir("asc");
    }
  };

  const resetFilters = () => {
    setSearch("");
    setStatusFilter("");
    setDistrictFilter("");
    setMandalFilter("");
    setDuplicatesOnly(false);
    setPage(1);
    setSearchParams({});
  };

  if (!user) return null;
  const canCreate = user.permissions.includes("property.create");
  const canExport =
    user.permissions.includes("reports.district") || user.permissions.includes("reports.state");

  return (
    <div className="space-y-6">
      <GovPageHeader
        breadcrumbs={[
          { label: "Dashboard", to: getRoleDashboardPath(user.role) },
          { label: "Property Registry" },
        ]}
        title="Property Registry"
        badge={`${filtered.length} record${filtered.length === 1 ? "" : "s"}`}
        subtitle="Browse, search, filter, sort, and inspect land-title applications strictly within your authorized jurisdiction."
        actions={
          <>
            {canExport && (
              <a href={govApi.getExportReportUrl()} className="btn-secondary text-xs px-3.5 py-2">
                <Download className="h-4 w-4" />
                Export CSV
              </a>
            )}
            {canCreate && (
              <Link to="/gov/register" className="btn-primary text-xs px-4 py-2">
                <FilePlus2 className="h-4 w-4" />
                New Registration
              </Link>
            )}
          </>
        }
      />

      {error && <ErrorAlert message={error} onRetry={loadRecords} />}

      {/* Search & Filter Toolbar */}
      <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm space-y-3">
        <div className="flex flex-wrap items-center gap-3">
          <div className="relative flex-1 min-w-[220px]">
            <Search className="h-4 w-4 text-slate-400 absolute left-3 top-2.5" />
            <input
              className="form-input pl-9 py-2 text-xs"
              placeholder="Search by Application ID, owner name, survey number, village, or ML-DSA-65 ID..."
              value={search}
              onChange={(e) => {
                setSearch(e.target.value);
                setPage(1);
              }}
            />
          </div>
          <button
            type="button"
            onClick={() => setShowFilters((v) => !v)}
            className="btn-secondary text-xs py-2"
          >
            <Filter className="h-3.5 w-3.5" />
            {showFilters ? "Hide Filters" : "Advanced Filters"}
          </button>
          {(search || statusFilter || districtFilter || mandalFilter || duplicatesOnly) && (
            <button
              type="button"
              onClick={resetFilters}
              className="text-xs font-semibold text-blue-700 hover:underline px-2"
            >
              Reset
            </button>
          )}
        </div>

        {showFilters && (
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3 pt-2 border-t border-slate-100 text-xs">
            <div>
              <label className="form-label">Verification Status</label>
              <select
                className="form-input text-xs py-1.5"
                value={statusFilter}
                onChange={(e) => {
                  setStatusFilter(e.target.value);
                  setPage(1);
                }}
              >
                <option value="">All Statuses</option>
                <option value="DRAFT_VRO">VRO Draft</option>
                <option value="SUBMITTED_TO_MRO">Pending MRO</option>
                <option value="MRO_VERIFIED">Pending District</option>
                <option value="ADDITIONAL_INFO_REQUESTED">Info Requested</option>
                <option value="APPROVED_DISTRICT">Approved</option>
                <option value="REJECTED_DISTRICT">Rejected</option>
              </select>
            </div>
            <div>
              <label className="form-label">District</label>
              <select
                className="form-input text-xs py-1.5"
                value={districtFilter}
                onChange={(e) => {
                  setDistrictFilter(e.target.value);
                  setMandalFilter("");
                  setPage(1);
                }}
              >
                <option value="">All Authorized Districts</option>
                {districts.map((d) => (
                  <option key={d} value={d}>
                    {d}
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label className="form-label">Mandal</label>
              <select
                className="form-input text-xs py-1.5"
                value={mandalFilter}
                onChange={(e) => {
                  setMandalFilter(e.target.value);
                  setPage(1);
                }}
              >
                <option value="">All Mandals</option>
                {mandals.map((m) => (
                  <option key={m} value={m}>
                    {m}
                  </option>
                ))}
              </select>
            </div>
            <div className="flex items-end pb-1.5">
              <label className="inline-flex items-center gap-2 text-xs font-medium text-slate-700 cursor-pointer">
                <input
                  type="checkbox"
                  checked={duplicatesOnly}
                  onChange={(e) => {
                    setDuplicatesOnly(e.target.checked);
                    setPage(1);
                  }}
                />
                Duplicate suspects only
              </label>
            </div>
          </div>
        )}
      </div>

      {/* Data Table */}
      <div className="rounded-xl border border-slate-200 bg-white shadow-sm overflow-hidden">
        {loading ? (
          <GovTableSkeleton rows={7} />
        ) : paged.length === 0 ? (
          <div className="p-6">
            <GovEmptyState
              title="No matching property records"
              description="Adjust your search query or clear filters to view records within your jurisdiction."
              action={
                <button type="button" onClick={resetFilters} className="btn-secondary text-xs">
                  Clear Filters
                </button>
              }
            />
          </div>
        ) : (
          <>
            <div className="overflow-x-auto">
              <table className="w-full text-xs text-left">
                <thead className="bg-slate-50 text-slate-500 uppercase tracking-wider border-b border-slate-200">
                  <tr>
                    <th className="px-4 py-3">
                      <button
                        type="button"
                        onClick={() => toggleSort("application_id")}
                        className="inline-flex items-center gap-1 hover:text-slate-800"
                      >
                        Registration ID <ArrowUpDown className="h-3 w-3" />
                      </button>
                    </th>
                    <th className="px-4 py-3">
                      <button
                        type="button"
                        onClick={() => toggleSort("owner_full_name")}
                        className="inline-flex items-center gap-1 hover:text-slate-800"
                      >
                        Owner Details <ArrowUpDown className="h-3 w-3" />
                      </button>
                    </th>
                    <th className="px-4 py-3">Property Location</th>
                    <th className="px-4 py-3">
                      <button
                        type="button"
                        onClick={() => toggleSort("registration_date")}
                        className="inline-flex items-center gap-1 hover:text-slate-800"
                      >
                        Reg. Date <ArrowUpDown className="h-3 w-3" />
                      </button>
                    </th>
                    <th className="px-4 py-3">
                      <button
                        type="button"
                        onClick={() => toggleSort("workflow_status")}
                        className="inline-flex items-center gap-1 hover:text-slate-800"
                      >
                        Status <ArrowUpDown className="h-3 w-3" />
                      </button>
                    </th>
                    <th className="px-4 py-3">Assigned Officer</th>
                    <th className="px-4 py-3 text-right">Actions</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {paged.map((r) => (
                    <tr key={r.id} className="hover:bg-slate-50/80 transition-colors">
                      <td className="px-4 py-3 whitespace-nowrap">
                        <Link
                          to={`/gov/properties/${r.id}`}
                          className="font-mono font-bold text-blue-700 hover:underline"
                        >
                          {r.application_id}
                        </Link>
                        {r.linked_registry_id && (
                          <p className="font-mono text-[10px] text-emerald-700 mt-0.5">
                            {r.linked_registry_id}
                          </p>
                        )}
                      </td>
                      <td className="px-4 py-3">
                        <p className="font-semibold text-slate-900">{r.owner_full_name}</p>
                        <p className="text-[11px] text-slate-500">
                          Survey <span className="font-mono">{r.survey_number}</span> •{" "}
                          {r.land_area} {r.land_unit}
                        </p>
                      </td>
                      <td className="px-4 py-3 text-slate-700">
                        <p>{r.village}</p>
                        <p className="text-[11px] text-slate-500">
                          {r.mandal}, {r.district}
                        </p>
                      </td>
                      <td className="px-4 py-3 text-slate-600 whitespace-nowrap font-mono">
                        {r.registration_date}
                      </td>
                      <td className="px-4 py-3">
                        <GovStatusBadge
                          status={r.workflow_status}
                          duplicate={r.is_duplicate_suspect}
                        />
                      </td>
                      <td className="px-4 py-3 text-slate-600 whitespace-nowrap">
                        {r.district_reviewer || r.mro_verified_by || r.submitted_by || "—"}
                      </td>
                      <td className="px-4 py-3 text-right whitespace-nowrap space-x-1.5">
                        <button
                          type="button"
                          onClick={() => setPreview(r)}
                          className="inline-flex items-center gap-1 rounded-md border border-slate-200 px-2.5 py-1 text-[11px] font-medium text-slate-700 hover:bg-slate-100"
                        >
                          <Eye className="h-3 w-3" /> Preview
                        </button>
                        <Link
                          to={`/gov/properties/${r.id}`}
                          className="inline-flex items-center gap-1 rounded-md bg-blue-600 px-2.5 py-1 text-[11px] font-semibold text-white hover:bg-blue-700"
                        >
                          Details
                        </Link>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>

            {/* Pagination Footer */}
            <div className="px-5 py-3 bg-slate-50 border-t border-slate-200 flex flex-wrap items-center justify-between gap-3 text-xs text-slate-600">
              <div className="flex items-center gap-2">
                <span>Rows:</span>
                <select
                  className="rounded border border-slate-300 bg-white px-2 py-1 text-xs"
                  value={perPage}
                  onChange={(e) => {
                    setPerPage(Number(e.target.value));
                    setPage(1);
                  }}
                >
                  {[8, 10, 20, 50].map((n) => (
                    <option key={n} value={n}>
                      {n}
                    </option>
                  ))}
                </select>
                <span className="ml-2">
                  Showing {(safePage - 1) * perPage + 1}–
                  {Math.min(safePage * perPage, filtered.length)} of {filtered.length}
                </span>
              </div>
              <div className="flex items-center gap-1.5">
                <button
                  type="button"
                  disabled={safePage <= 1}
                  onClick={() => setPage((p) => Math.max(1, p - 1))}
                  className="inline-flex items-center gap-1 rounded border border-slate-300 bg-white px-2.5 py-1 disabled:opacity-40"
                >
                  <ChevronLeft className="h-3.5 w-3.5" /> Prev
                </button>
                <span className="px-2 font-semibold">
                  {safePage} / {totalPages}
                </span>
                <button
                  type="button"
                  disabled={safePage >= totalPages}
                  onClick={() => setPage((p) => Math.min(totalPages, p + 1))}
                  className="inline-flex items-center gap-1 rounded border border-slate-300 bg-white px-2.5 py-1 disabled:opacity-40"
                >
                  Next <ChevronRight className="h-3.5 w-3.5" />
                </button>
              </div>
            </div>
          </>
        )}
      </div>

      {/* Record Quick Preview Slide-Over Panel */}
      {preview && (
        <div
          className="fixed inset-0 z-50 bg-slate-950/40 flex justify-end"
          onClick={(e) => {
            if (e.target === e.currentTarget) setPreview(null);
          }}
        >
          <div className="w-full max-w-md bg-white h-full shadow-2xl border-l border-slate-200 flex flex-col overflow-hidden">
            <div className="px-5 py-4 bg-[#071834] text-white flex items-center justify-between">
              <div>
                <p className="font-mono text-sm font-bold text-cyan-300">
                  {preview.application_id}
                </p>
                <p className="text-[11px] text-slate-300">{preview.owner_full_name}</p>
              </div>
              <button
                type="button"
                onClick={() => setPreview(null)}
                aria-label="Close preview panel"
                className="text-slate-300 hover:text-white p-1"
              >
                <X className="h-5 w-5" />
              </button>
            </div>
            <div className="flex-1 overflow-y-auto p-5 space-y-5 text-xs">
              <GovStatusBadge
                status={preview.workflow_status}
                duplicate={preview.is_duplicate_suspect}
              />
              <GovWorkflowTimeline
                status={preview.workflow_status}
                stateFlag={preview.state_monitoring_flag}
              />
              <dl className="grid grid-cols-2 gap-3">
                {[
                  ["Location", `${preview.village}, ${preview.mandal}`],
                  ["District", preview.district],
                  ["Survey No.", preview.survey_number],
                  ["Plot No.", preview.plot_number],
                  ["Area", `${preview.land_area} ${preview.land_unit}`],
                  ["Classification", preview.land_classification],
                  ["Doc Ref", preview.document_reference_number],
                  ["Documents", `${preview.document_count} file(s)`],
                  ["Submitted By", preview.submitted_by || "—"],
                  ["Updated", formatDateTime(preview.updated_at)],
                ].map(([label, val]) => (
                  <div key={label} className="rounded-lg border border-slate-200 bg-slate-50 p-2.5">
                    <dt className="text-[10px] font-semibold uppercase text-slate-500">{label}</dt>
                    <dd className="font-semibold text-slate-900 mt-0.5 break-words">{val}</dd>
                  </div>
                ))}
              </dl>
              {preview.current_remarks && (
                <div className="rounded-lg border border-slate-200 bg-slate-50 p-3">
                  <p className="font-semibold text-slate-700 mb-1">Latest Remarks</p>
                  <p className="text-slate-600">{preview.current_remarks}</p>
                </div>
              )}
            </div>
            <div className="p-4 border-t border-slate-200 bg-slate-50 flex items-center gap-2">
              <Link
                to={`/gov/properties/${preview.id}`}
                className="btn-primary flex-1 text-xs py-2"
              >
                Open Full Record <ExternalLink className="h-3.5 w-3.5" />
              </Link>
              <button
                type="button"
                onClick={() => setPreview(null)}
                className="btn-secondary text-xs py-2"
              >
                Close
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
};
