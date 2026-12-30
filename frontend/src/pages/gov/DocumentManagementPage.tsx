import React, { useCallback, useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { Download, FileText, FolderOpen, Search, Upload } from "lucide-react";
import { ErrorAlert } from "../../components/FeedbackStates";
import {
  GovEmptyState,
  GovPageHeader,
  GovTableSkeleton,
  GovToastBanner,
} from "../../components/gov/GovUiKit";
import { useGovAuth } from "../../context/GovAuthContext";
import {
  getRoleDashboardPath,
  govApi,
  type GovDocumentListItem,
  type GovProperty,
} from "../../services/govApi";
import { formatDateTime, truncateHash } from "../../utils/format";

const API_BASE = import.meta.env.VITE_API_BASE_URL || "";

export const DocumentManagementPage: React.FC = () => {
  const { user } = useGovAuth();
  const [docs, setDocs] = useState<GovDocumentListItem[]>([]);
  const [propsList, setPropsList] = useState<GovProperty[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [toast, setToast] = useState<{ type: "success" | "error"; message: string } | null>(null);
  const [search, setSearch] = useState("");
  const [typeFilter, setTypeFilter] = useState("");

  const [targetPropId, setTargetPropId] = useState<string>("");
  const [docType, setDocType] = useState("SUPPORTING_DEED");
  const [uploading, setUploading] = useState(false);

  const loadData = useCallback(async () => {
    setError(null);
    setLoading(true);
    try {
      const [dRes, pRes] = await Promise.all([govApi.listDocuments(), govApi.listProperties()]);
      setDocs(dRes.documents);
      const editable = pRes.properties.filter((p) => p.workflow_status !== "APPROVED_DISTRICT");
      setPropsList(editable);
      if (editable.length > 0 && !targetPropId) setTargetPropId(String(editable[0].id));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load supporting documents.");
    } finally {
      setLoading(false);
    }
  }, [targetPropId]);

  useEffect(() => {
    loadData();
  }, [loadData]);

  const filtered = useMemo(() => {
    const q = search.trim().toLowerCase();
    return docs.filter((d) => {
      if (typeFilter && d.document_type !== typeFilter) return false;
      if (q) {
        const hay = `${d.original_filename} ${d.application_id || ""} ${d.owner_full_name || ""} ${d.location || ""}`.toLowerCase();
        if (!hay.includes(q)) return false;
      }
      return true;
    });
  }, [docs, search, typeFilter]);

  const handleUpload = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file || !targetPropId) return;
    setUploading(true);
    setToast(null);
    try {
      await govApi.uploadDocument(Number(targetPropId), file, docType);
      setToast({ type: "success", message: `Uploaded '${file.name}' successfully with SHA-256 hash.` });
      await loadData();
    } catch (err) {
      setToast({ type: "error", message: err instanceof Error ? err.message : "Upload failed." });
    } finally {
      setUploading(false);
      e.target.value = "";
    }
  };

  if (!user) return null;
  const canUpload = user.permissions.includes("document.upload");

  return (
    <div className="space-y-6">
      <GovPageHeader
        breadcrumbs={[
          { label: "Dashboard", to: getRoleDashboardPath(user.role) },
          { label: "Document Management" },
        ]}
        title="Document Vault"
        badge={`${docs.length} file${docs.length === 1 ? "" : "s"}`}
        subtitle="Jurisdiction-scoped supporting land deeds, survey sketches, and tax receipts with SHA-256 integrity digests."
      />

      {error && <ErrorAlert message={error} onRetry={loadData} />}
      {toast && (
        <GovToastBanner
          type={toast.type}
          message={toast.message}
          onDismiss={() => setToast(null)}
        />
      )}

      {canUpload && propsList.length > 0 && (
        <div className="rounded-xl border border-blue-200 bg-white p-5 shadow-sm flex flex-col lg:flex-row lg:items-end gap-4 text-xs">
          <div className="flex-1">
            <label className="form-label">Target Application</label>
            <select
              className="form-input text-xs"
              value={targetPropId}
              onChange={(e) => setTargetPropId(e.target.value)}
            >
              {propsList.map((p) => (
                <option key={p.id} value={p.id}>
                  {p.application_id} — {p.owner_full_name} ({p.village})
                </option>
              ))}
            </select>
          </div>
          <div className="w-full lg:w-52">
            <label className="form-label">Document Category</label>
            <select
              className="form-input text-xs"
              value={docType}
              onChange={(e) => setDocType(e.target.value)}
            >
              <option value="SUPPORTING_DEED">Supporting Deed</option>
              <option value="SURVEY_SKETCH">Survey Sketch</option>
              <option value="TAX_RECEIPT">Tax Receipt</option>
              <option value="PASSBOOK_COPY">Passbook Copy</option>
            </select>
          </div>
          <label className="btn-primary text-xs px-4 py-2 cursor-pointer shrink-0">
            <Upload className="h-4 w-4" />
            {uploading ? "Uploading..." : "Upload Document"}
            <input
              type="file"
              className="hidden"
              accept=".pdf,.png,.jpg,.jpeg,.txt"
              onChange={handleUpload}
              disabled={uploading}
            />
          </label>
        </div>
      )}

      <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm flex flex-wrap gap-3">
        <div className="relative flex-1 min-w-[220px]">
          <Search className="h-4 w-4 text-slate-400 absolute left-3 top-2.5" />
          <input
            className="form-input pl-9 py-2 text-xs"
            placeholder="Search filename, application ID, owner, location..."
            value={search}
            onChange={(e) => setSearch(e.target.value)}
          />
        </div>
        <select
          className="form-input py-2 text-xs w-48"
          value={typeFilter}
          onChange={(e) => setTypeFilter(e.target.value)}
        >
          <option value="">All Categories</option>
          <option value="SUPPORTING_DEED">Supporting Deed</option>
          <option value="SURVEY_SKETCH">Survey Sketch</option>
          <option value="TAX_RECEIPT">Tax Receipt</option>
          <option value="PASSBOOK_COPY">Passbook Copy</option>
        </select>
      </div>

      <div className="rounded-xl border border-slate-200 bg-white shadow-sm overflow-hidden">
        {loading ? (
          <GovTableSkeleton rows={5} />
        ) : filtered.length === 0 ? (
          <div className="p-6">
            <GovEmptyState
              title="No supporting documents found"
              description="Upload PDF, PNG, JPG, or TXT deeds (max 5 MB) to any active property registration in your jurisdiction."
            />
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-xs text-left">
              <thead className="bg-slate-50 text-slate-500 uppercase tracking-wider border-b border-slate-200">
                <tr>
                  <th className="px-4 py-3">Document</th>
                  <th className="px-4 py-3">Application</th>
                  <th className="px-4 py-3">Category</th>
                  <th className="px-4 py-3">SHA-256 Digest</th>
                  <th className="px-4 py-3">Uploaded</th>
                  <th className="px-4 py-3 text-right">Download</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {filtered.map((doc) => (
                  <tr key={doc.id} className="hover:bg-slate-50">
                    <td className="px-4 py-3">
                      <div className="flex items-center gap-2.5">
                        <FileText className="h-4 w-4 text-blue-700 shrink-0" />
                        <div className="min-w-0">
                          <p className="font-semibold text-slate-900 truncate max-w-[220px]">
                            {doc.original_filename}
                          </p>
                          <p className="text-[11px] text-slate-500">
                            {(doc.size_bytes / 1024).toFixed(1)} KB
                          </p>
                        </div>
                      </div>
                    </td>
                    <td className="px-4 py-3">
                      <Link
                        to={`/gov/properties/${doc.registration_id}`}
                        className="font-mono font-bold text-blue-700 hover:underline"
                      >
                        {doc.application_id || "—"}
                      </Link>
                      <p className="text-[11px] text-slate-500">{doc.owner_full_name}</p>
                    </td>
                    <td className="px-4 py-3">
                      <span className="inline-flex items-center gap-1 rounded bg-slate-100 border border-slate-200 px-2 py-0.5 font-mono text-[10px]">
                        <FolderOpen className="h-3 w-3" /> {doc.document_type}
                      </span>
                    </td>
                    <td className="px-4 py-3 font-mono text-[11px] text-slate-600">
                      {truncateHash(doc.sha256_hash, 10, 8)}
                    </td>
                    <td className="px-4 py-3 text-slate-500 whitespace-nowrap">
                      <p>{formatDateTime(doc.uploaded_at)}</p>
                      <p className="text-[10px] text-slate-400">by {doc.uploaded_by || "—"}</p>
                    </td>
                    <td className="px-4 py-3 text-right">
                      <a
                        href={`${API_BASE}${doc.download_url}`}
                        className="btn-secondary text-[11px] px-3 py-1"
                      >
                        <Download className="h-3.5 w-3.5" /> File
                      </a>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
};
