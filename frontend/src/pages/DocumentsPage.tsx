import axios from "axios";
import {
  Eye,
  FileText,
  FolderPlus,
  Loader2,
  RefreshCw,
  Search,
  Trash2,
  UploadCloud,
  X,
} from "lucide-react";
import { useEffect, useMemo, useRef, useState, type FormEvent } from "react";

import { StatusBadge } from "@/components/ui/StatusBadge";
import {
  useCreateKnowledgeBase,
  useDeleteDocument,
  useDocumentContent,
  useDocuments,
  useKnowledgeBases,
  useReindexDocument,
  useUploadDocuments,
} from "@/hooks/useDocuments";
import type { DocumentItem, DocumentStatus } from "@/types/documents";

function formatFileSize(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
}

function getStatusTone(
  status: DocumentStatus
): "success" | "warning" | "error" | "neutral" {
  if (status === "indexed") return "success";
  if (status === "processing" || status === "uploaded") return "warning";
  return "error";
}

function getErrorDetail(error: unknown): string {
  if (axios.isAxiosError(error)) {
    const detail = error.response?.data?.detail;
    if (typeof detail === "string") return detail;
    return error.message;
  }
  return "Operation failed.";
}

export function DocumentsPage() {
  const kbQuery = useKnowledgeBases();
  const createKb = useCreateKnowledgeBase();
  const uploadMutation = useUploadDocuments();
  const reindexMutation = useReindexDocument();
  const deleteMutation = useDeleteDocument();

  const [selectedKbFilter, setSelectedKbFilter] = useState<string>("");
  const [uploadKbId, setUploadKbId] = useState<string>("");
  const [statusFilter, setStatusFilter] = useState<string>("all");
  const [searchTerm, setSearchTerm] = useState<string>("");
  const [newKbName, setNewKbName] = useState<string>("");
  const [showNewKbForm, setShowNewKbForm] = useState<boolean>(false);
  const [uploadFeedback, setUploadFeedback] = useState<string | null>(null);
  const [uploadError, setUploadError] = useState<string | null>(null);
  const [inspectDocId, setInspectDocId] = useState<string | null>(null);

  const fileInputRef = useRef<HTMLInputElement | null>(null);

  const docsQuery = useDocuments(selectedKbFilter || undefined);
  const contentQuery = useDocumentContent(inspectDocId);

  const knowledgeBases = kbQuery.data ?? [];

  useEffect(() => {
    if (!uploadKbId && knowledgeBases.length > 0) {
      setUploadKbId(knowledgeBases[0].id);
    }
  }, [knowledgeBases, uploadKbId]);

  const kbNameById = useMemo(() => {
    const map = new Map<string, string>();
    knowledgeBases.forEach((kb) => map.set(kb.id, kb.name));
    return map;
  }, [knowledgeBases]);

  const filteredDocuments = useMemo(() => {
    const items = docsQuery.data ?? [];
    return items.filter((doc) => {
      const matchesStatus =
        statusFilter === "all" || doc.status === statusFilter;
      const matchesSearch =
        !searchTerm.trim() ||
        doc.filename.toLowerCase().includes(searchTerm.trim().toLowerCase());
      return matchesStatus && matchesSearch;
    });
  }, [docsQuery.data, searchTerm, statusFilter]);

  const handleCreateKb = async (e: FormEvent) => {
    e.preventDefault();
    if (!newKbName.trim()) return;
    setUploadError(null);
    try {
      const created = await createKb.mutateAsync({ name: newKbName.trim() });
      setUploadKbId(created.id);
      setNewKbName("");
      setShowNewKbForm(false);
    } catch (err) {
      setUploadError(getErrorDetail(err));
    }
  };

  const handleFileChange = async (files: FileList | null) => {
    if (!files || files.length === 0) return;
    if (!uploadKbId) {
      setUploadError("Please create or select a knowledge base before uploading.");
      return;
    }

    setUploadError(null);
    setUploadFeedback(null);

    try {
      const uploaded = await uploadMutation.mutateAsync({
        knowledgeBaseId: uploadKbId,
        files: Array.from(files),
      });
      const failedCount = uploaded.filter((d) => d.status === "failed").length;
      if (failedCount > 0) {
        setUploadFeedback(
          `Uploaded ${uploaded.length} file(s); ${failedCount} failed parsing (check row details).`
        );
      } else {
        setUploadFeedback(
          `Uploaded and parsed ${uploaded.length} document(s) successfully.`
        );
      }
      if (fileInputRef.current) {
        fileInputRef.current.value = "";
      }
    } catch (err) {
      setUploadError(getErrorDetail(err));
    }
  };

  const handleReindex = async (doc: DocumentItem) => {
    setUploadError(null);
    try {
      await reindexMutation.mutateAsync(doc.id);
    } catch (err) {
      setUploadError(getErrorDetail(err));
    }
  };

  const handleDelete = async (doc: DocumentItem) => {
    setUploadError(null);
    try {
      if (inspectDocId === doc.id) {
        setInspectDocId(null);
      }
      await deleteMutation.mutateAsync(doc.id);
    } catch (err) {
      setUploadError(getErrorDetail(err));
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-slate-900">
            Document Library
          </h1>
          <p className="text-sm text-slate-600 mt-1">
            Upload PDF, DOCX, TXT, or Markdown documents and inspect extracted
            page metadata.
          </p>
        </div>

        <button
          type="button"
          onClick={() => setShowNewKbForm((prev) => !prev)}
          className="inline-flex items-center gap-2 rounded-lg border border-slate-300 bg-white px-3.5 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50"
        >
          <FolderPlus className="h-4 w-4" />
          New Knowledge Base
        </button>
      </div>

      {showNewKbForm && (
        <form
          onSubmit={handleCreateKb}
          className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm flex flex-col sm:flex-row gap-3 items-stretch sm:items-end"
        >
          <div className="flex-1">
            <label
              htmlFor="new-kb-name"
              className="block text-xs font-medium text-slate-700"
            >
              Knowledge Base Name
            </label>
            <input
              id="new-kb-name"
              type="text"
              required
              value={newKbName}
              onChange={(e) => setNewKbName(e.target.value)}
              placeholder="e.g., Engineering Handbook"
              className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm focus:border-blue-500 focus:outline-none"
            />
          </div>
          <button
            type="submit"
            disabled={createKb.isPending}
            className="rounded-lg bg-blue-600 px-4 py-2 text-sm font-medium text-white hover:bg-blue-700 disabled:opacity-50"
          >
            {createKb.isPending ? "Creating..." : "Create"}
          </button>
        </form>
      )}

      <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm space-y-4">
        <div className="flex flex-col md:flex-row md:items-end gap-4">
          <div className="flex-1">
            <label
              htmlFor="upload-kb-select"
              className="block text-xs font-medium text-slate-700"
            >
              Target Knowledge Base
            </label>
            <select
              id="upload-kb-select"
              value={uploadKbId}
              onChange={(e) => setUploadKbId(e.target.value)}
              disabled={knowledgeBases.length === 0}
              className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm focus:border-blue-500 focus:outline-none"
            >
              {knowledgeBases.length === 0 ? (
                <option value="">No knowledge bases yet — create one first</option>
              ) : (
                knowledgeBases.map((kb) => (
                  <option key={kb.id} value={kb.id}>
                    {kb.name}
                  </option>
                ))
              )}
            </select>
          </div>

          <div>
            <input
              ref={fileInputRef}
              type="file"
              multiple
              accept=".pdf,.docx,.txt,.md"
              onChange={(e) => void handleFileChange(e.target.files)}
              className="hidden"
              id="document-upload-input"
            />
            <label
              htmlFor="document-upload-input"
              className={`inline-flex items-center justify-center gap-2 rounded-lg px-4 py-2 text-sm font-medium text-white cursor-pointer ${
                !uploadKbId || uploadMutation.isPending
                  ? "bg-slate-400 pointer-events-none"
                  : "bg-blue-600 hover:bg-blue-700"
              }`}
            >
              {uploadMutation.isPending ? (
                <Loader2 className="h-4 w-4 animate-spin" />
              ) : (
                <UploadCloud className="h-4 w-4" />
              )}
              {uploadMutation.isPending ? "Uploading..." : "Upload Files"}
            </label>
          </div>
        </div>

        {uploadFeedback && (
          <p className="text-xs text-emerald-700 bg-emerald-50 border border-emerald-200 rounded-lg px-3 py-2">
            {uploadFeedback}
          </p>
        )}
        {uploadError && (
          <p className="text-xs text-rose-700 bg-rose-50 border border-rose-200 rounded-lg px-3 py-2">
            {uploadError}
          </p>
        )}
      </section>

      <section className="rounded-xl border border-slate-200 bg-white shadow-sm overflow-hidden">
        <div className="p-4 border-b border-slate-200 flex flex-col md:flex-row gap-3">
          <div className="relative flex-1">
            <Search className="h-4 w-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
            <input
              type="text"
              value={searchTerm}
              onChange={(e) => setSearchTerm(e.target.value)}
              placeholder="Search documents by filename..."
              className="w-full rounded-lg border border-slate-300 pl-9 pr-3 py-1.5 text-sm focus:border-blue-500 focus:outline-none"
            />
          </div>

          <select
            aria-label="Filter by knowledge base"
            value={selectedKbFilter}
            onChange={(e) => setSelectedKbFilter(e.target.value)}
            className="rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-sm"
          >
            <option value="">All Knowledge Bases</option>
            {knowledgeBases.map((kb) => (
              <option key={kb.id} value={kb.id}>
                {kb.name}
              </option>
            ))}
          </select>

          <select
            aria-label="Filter by status"
            value={statusFilter}
            onChange={(e) => setStatusFilter(e.target.value)}
            className="rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-sm"
          >
            <option value="all">All Statuses</option>
            <option value="indexed">Indexed</option>
            <option value="processing">Processing</option>
            <option value="uploaded">Uploaded</option>
            <option value="failed">Failed</option>
          </select>
        </div>

        {docsQuery.isLoading ? (
          <div className="p-8 text-center text-sm text-slate-500">
            Loading documents...
          </div>
        ) : docsQuery.isError ? (
          <div className="p-8 text-center text-sm text-rose-600">
            Failed to load documents: {getErrorDetail(docsQuery.error)}
          </div>
        ) : filteredDocuments.length === 0 ? (
          <div className="p-10 text-center">
            <FileText className="h-8 w-8 text-slate-400 mx-auto" />
            <p className="mt-2 text-sm font-medium text-slate-800">
              No documents found
            </p>
            <p className="mt-1 text-xs text-slate-500">
              Upload PDF, DOCX, TXT, or Markdown files above to get started.
            </p>
          </div>
        ) : (
          <div className="divide-y divide-slate-200">
            {filteredDocuments.map((doc) => (
              <div
                key={doc.id}
                className="p-4 flex flex-col sm:flex-row sm:items-center justify-between gap-3 hover:bg-slate-50"
              >
                <div className="min-w-0">
                  <div className="flex items-center gap-2 flex-wrap">
                    <span className="text-sm font-medium text-slate-900 truncate">
                      {doc.filename}
                    </span>
                    <StatusBadge
                      tone={getStatusTone(doc.status)}
                      label={doc.status}
                    />
                  </div>
                  <p className="text-xs text-slate-500 mt-1">
                    {kbNameById.get(doc.knowledge_base_id) ?? "Knowledge Base"} •{" "}
                    {formatFileSize(doc.file_size_bytes)}
                    {doc.page_count !== null
                      ? ` • ${doc.page_count} page(s)`
                      : ""}
                  </p>
                  {doc.error_message && (
                    <p className="text-xs text-rose-600 mt-1">
                      {doc.error_message}
                    </p>
                  )}
                </div>

                <div className="flex items-center gap-2 shrink-0">
                  <button
                    type="button"
                    onClick={() => setInspectDocId(doc.id)}
                    className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
                  >
                    <Eye className="h-3.5 w-3.5" />
                    Inspect
                  </button>
                  <button
                    type="button"
                    onClick={() => void handleReindex(doc)}
                    disabled={reindexMutation.isPending}
                    className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-50"
                  >
                    <RefreshCw className="h-3.5 w-3.5" />
                    Reindex
                  </button>
                  <button
                    type="button"
                    onClick={() => void handleDelete(doc)}
                    disabled={deleteMutation.isPending}
                    className="inline-flex items-center gap-1.5 rounded-lg border border-rose-200 bg-white px-2.5 py-1.5 text-xs font-medium text-rose-600 hover:bg-rose-50 disabled:opacity-50"
                  >
                    <Trash2 className="h-3.5 w-3.5" />
                    Delete
                  </button>
                </div>
              </div>
            ))}
          </div>
        )}
      </section>

      {inspectDocId && (
        <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm space-y-3">
          <div className="flex items-center justify-between gap-3 border-b border-slate-200 pb-3">
            <div>
              <h2 className="text-sm font-semibold text-slate-900">
                Extracted Text & Page Metadata
              </h2>
              {contentQuery.data && (
                <p className="text-xs text-slate-500">
                  {contentQuery.data.document.filename} •{" "}
                  {contentQuery.data.pages.length} extracted segment(s)
                </p>
              )}
            </div>
            <button
              type="button"
              onClick={() => setInspectDocId(null)}
              className="rounded-lg p-1.5 text-slate-500 hover:bg-slate-100"
            >
              <X className="h-4 w-4" />
            </button>
          </div>

          {contentQuery.isLoading ? (
            <p className="text-xs text-slate-500">Loading extracted text...</p>
          ) : contentQuery.isError ? (
            <p className="text-xs text-rose-600">
              {getErrorDetail(contentQuery.error)}
            </p>
          ) : contentQuery.data && contentQuery.data.pages.length === 0 ? (
            <p className="text-xs text-slate-500">
              No extracted text available for this document.
            </p>
          ) : (
            <div className="space-y-3 max-h-96 overflow-y-auto pr-1">
              {contentQuery.data?.pages.map((page) => (
                <div
                  key={page.id}
                  className="rounded-lg border border-slate-200 bg-slate-50 p-3"
                >
                  <p className="text-[11px] font-semibold text-slate-600 mb-1">
                    {page.page_number !== null
                      ? `Page ${page.page_number}`
                      : page.section_title
                        ? `Section: ${page.section_title}`
                        : "Extracted Content"}{" "}
                    ({page.char_count} chars)
                  </p>
                  <pre className="whitespace-pre-wrap text-xs text-slate-800 font-sans">
                    {page.content}
                  </pre>
                </div>
              ))}
            </div>
          )}
        </section>
      )}
    </div>
  );
}
