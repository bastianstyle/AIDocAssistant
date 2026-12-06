import axios from "axios";
import {
  BookOpen,
  Check,
  FilePlus2,
  FolderPlus,
  Pencil,
  Trash2,
  UploadCloud,
  X,
} from "lucide-react";
import { useEffect, useMemo, useRef, useState, type FormEvent } from "react";

import { StatusBadge } from "@/components/ui/StatusBadge";
import {
  useAssignDocumentToKnowledgeBase,
  useCreateKnowledgeBase,
  useDeleteKnowledgeBase,
  useDocuments,
  useKnowledgeBaseDetail,
  useKnowledgeBases,
  useRemoveDocumentFromKnowledgeBase,
  useUpdateKnowledgeBase,
  useUploadDocuments,
} from "@/hooks/useDocuments";

function getErrorDetail(error: unknown): string {
  if (axios.isAxiosError(error)) {
    const detail = error.response?.data?.detail;
    if (typeof detail === "string") return detail;
    return error.message;
  }
  return "Operation failed.";
}

export function KnowledgeBasesPage() {
  const kbListQuery = useKnowledgeBases();
  const allDocsQuery = useDocuments();
  const createKb = useCreateKnowledgeBase();
  const updateKb = useUpdateKnowledgeBase();
  const deleteKb = useDeleteKnowledgeBase();
  const uploadMutation = useUploadDocuments();
  const assignDocMutation = useAssignDocumentToKnowledgeBase();
  const removeDocMutation = useRemoveDocumentFromKnowledgeBase();

  const [selectedKbId, setSelectedKbId] = useState<string | null>(null);
  const [newName, setNewName] = useState("");
  const [newDesc, setNewDesc] = useState("");
  const [editingName, setEditingName] = useState("");
  const [editingDesc, setEditingDesc] = useState("");
  const [isEditing, setIsEditing] = useState(false);
  const [docToAttach, setDocToAttach] = useState("");
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const fileInputRef = useRef<HTMLInputElement | null>(null);
  const detailQuery = useKnowledgeBaseDetail(selectedKbId);

  const knowledgeBases = kbListQuery.data ?? [];

  useEffect(() => {
    if (!selectedKbId && knowledgeBases.length > 0) {
      setSelectedKbId(knowledgeBases[0].id);
    }
    if (
      selectedKbId &&
      knowledgeBases.length > 0 &&
      !knowledgeBases.some((kb) => kb.id === selectedKbId)
    ) {
      setSelectedKbId(knowledgeBases[0].id);
    }
  }, [knowledgeBases, selectedKbId]);

  const attachableDocuments = useMemo(() => {
    if (!selectedKbId) return [];
    return (allDocsQuery.data ?? []).filter(
      (doc) => doc.knowledge_base_id !== selectedKbId
    );
  }, [allDocsQuery.data, selectedKbId]);

  const handleCreate = async (e: FormEvent) => {
    e.preventDefault();
    if (!newName.trim()) return;
    setErrorMsg(null);
    try {
      const created = await createKb.mutateAsync({
        name: newName.trim(),
        description: newDesc.trim() || undefined,
      });
      setNewName("");
      setNewDesc("");
      setSelectedKbId(created.id);
    } catch (err) {
      setErrorMsg(getErrorDetail(err));
    }
  };

  const startEditing = () => {
    if (!detailQuery.data) return;
    setEditingName(detailQuery.data.knowledge_base.name);
    setEditingDesc(detailQuery.data.knowledge_base.description ?? "");
    setIsEditing(true);
    setErrorMsg(null);
  };

  const handleRenameSubmit = async (e: FormEvent) => {
    e.preventDefault();
    if (!selectedKbId || !editingName.trim()) return;
    setErrorMsg(null);
    try {
      await updateKb.mutateAsync({
        knowledgeBaseId: selectedKbId,
        name: editingName.trim(),
        description: editingDesc.trim() || null,
      });
      setIsEditing(false);
    } catch (err) {
      setErrorMsg(getErrorDetail(err));
    }
  };

  const handleDeleteKb = async (kbId: string) => {
    setErrorMsg(null);
    try {
      await deleteKb.mutateAsync(kbId);
      if (selectedKbId === kbId) {
        setSelectedKbId(null);
        setIsEditing(false);
      }
    } catch (err) {
      setErrorMsg(getErrorDetail(err));
    }
  };

  const handleUploadIntoKb = async (files: FileList | null) => {
    if (!selectedKbId || !files || files.length === 0) return;
    setErrorMsg(null);
    try {
      await uploadMutation.mutateAsync({
        knowledgeBaseId: selectedKbId,
        files: Array.from(files),
      });
      await detailQuery.refetch();
      await kbListQuery.refetch();
      if (fileInputRef.current) fileInputRef.current.value = "";
    } catch (err) {
      setErrorMsg(getErrorDetail(err));
    }
  };

  const handleAttachExisting = async (e: FormEvent) => {
    e.preventDefault();
    if (!selectedKbId || !docToAttach) return;
    setErrorMsg(null);
    try {
      await assignDocMutation.mutateAsync({
        knowledgeBaseId: selectedKbId,
        documentId: docToAttach,
      });
      setDocToAttach("");
    } catch (err) {
      setErrorMsg(getErrorDetail(err));
    }
  };

  const handleRemoveDoc = async (docId: string) => {
    if (!selectedKbId) return;
    setErrorMsg(null);
    try {
      await removeDocMutation.mutateAsync({
        knowledgeBaseId: selectedKbId,
        documentId: docId,
      });
    } catch (err) {
      setErrorMsg(getErrorDetail(err));
    }
  };

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight text-slate-900">
          Knowledge Bases
        </h1>
        <p className="text-sm text-slate-600 mt-1">
          Create, rename, organize, and isolate document collections for RAG
          retrieval.
        </p>
      </div>

      {errorMsg && (
        <div className="rounded-lg border border-rose-200 bg-rose-50 px-3 py-2 text-xs text-rose-700">
          {errorMsg}
        </div>
      )}

      <form
        onSubmit={handleCreate}
        className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm grid grid-cols-1 md:grid-cols-12 gap-3 items-end"
      >
        <div className="md:col-span-4">
          <label
            htmlFor="kb-create-name"
            className="block text-xs font-medium text-slate-700"
          >
            New Knowledge Base Name
          </label>
          <input
            id="kb-create-name"
            type="text"
            required
            value={newName}
            onChange={(e) => setNewName(e.target.value)}
            placeholder="e.g., Product Specs"
            className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm focus:border-blue-500 focus:outline-none"
          />
        </div>
        <div className="md:col-span-6">
          <label
            htmlFor="kb-create-desc"
            className="block text-xs font-medium text-slate-700"
          >
            Description (Optional)
          </label>
          <input
            id="kb-create-desc"
            type="text"
            value={newDesc}
            onChange={(e) => setNewDesc(e.target.value)}
            placeholder="Scope of documents inside this knowledge base"
            className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm focus:border-blue-500 focus:outline-none"
          />
        </div>
        <div className="md:col-span-2">
          <button
            type="submit"
            disabled={createKb.isPending}
            className="w-full inline-flex items-center justify-center gap-1.5 rounded-lg bg-blue-600 px-4 py-2 text-sm font-medium text-white hover:bg-blue-700 disabled:opacity-50"
          >
            <FolderPlus className="h-4 w-4" />
            Create
          </button>
        </div>
      </form>

      <div className="grid grid-cols-1 lg:grid-cols-12 gap-5">
        <aside className="lg:col-span-5 rounded-xl border border-slate-200 bg-white shadow-sm overflow-hidden">
          <div className="px-4 py-3 border-b border-slate-200">
            <h2 className="text-sm font-semibold text-slate-900">
              Your Knowledge Bases ({knowledgeBases.length})
            </h2>
          </div>

          {kbListQuery.isLoading ? (
            <p className="p-4 text-xs text-slate-500">Loading...</p>
          ) : knowledgeBases.length === 0 ? (
            <div className="p-8 text-center">
              <BookOpen className="h-8 w-8 text-slate-400 mx-auto" />
              <p className="mt-2 text-sm font-medium text-slate-800">
                No knowledge bases yet
              </p>
              <p className="mt-1 text-xs text-slate-500">
                Create a knowledge base above to group your documents.
              </p>
            </div>
          ) : (
            <div className="divide-y divide-slate-100">
              {knowledgeBases.map((kb) => {
                const isSelected = kb.id === selectedKbId;
                return (
                  <div
                    key={kb.id}
                    className={`p-3.5 flex items-center justify-between gap-2 ${
                      isSelected ? "bg-blue-50" : "hover:bg-slate-50"
                    }`}
                  >
                    <button
                      type="button"
                      onClick={() => {
                        setSelectedKbId(kb.id);
                        setIsEditing(false);
                        setErrorMsg(null);
                      }}
                      className="flex-1 text-left min-w-0"
                    >
                      <p
                        className={`text-sm font-medium truncate ${
                          isSelected ? "text-blue-700" : "text-slate-900"
                        }`}
                      >
                        {kb.name}
                      </p>
                      <p className="text-xs text-slate-500 truncate mt-0.5">
                        {kb.document_count} document(s)
                        {kb.description ? ` • ${kb.description}` : ""}
                      </p>
                    </button>

                    <button
                      type="button"
                      aria-label={`Delete ${kb.name}`}
                      onClick={() => void handleDeleteKb(kb.id)}
                      className="rounded p-1.5 text-slate-400 hover:bg-rose-50 hover:text-rose-600"
                    >
                      <Trash2 className="h-4 w-4" />
                    </button>
                  </div>
                );
              })}
            </div>
          )}
        </aside>

        <section className="lg:col-span-7 rounded-xl border border-slate-200 bg-white shadow-sm p-5 space-y-5">
          {!selectedKbId ? (
            <p className="text-sm text-slate-500">
              Select a knowledge base to inspect, rename, or manage its
              documents.
            </p>
          ) : detailQuery.isLoading ? (
            <p className="text-sm text-slate-500">
              Loading knowledge base details...
            </p>
          ) : detailQuery.data ? (
            <>
              <div className="border-b border-slate-200 pb-4">
                {isEditing ? (
                  <form onSubmit={handleRenameSubmit} className="space-y-3">
                    <input
                      type="text"
                      required
                      value={editingName}
                      onChange={(e) => setEditingName(e.target.value)}
                      className="w-full rounded-lg border border-slate-300 px-3 py-1.5 text-sm font-medium"
                    />
                    <input
                      type="text"
                      value={editingDesc}
                      onChange={(e) => setEditingDesc(e.target.value)}
                      placeholder="Description"
                      className="w-full rounded-lg border border-slate-300 px-3 py-1.5 text-xs"
                    />
                    <div className="flex items-center gap-2">
                      <button
                        type="submit"
                        disabled={updateKb.isPending}
                        className="inline-flex items-center gap-1 rounded-lg bg-blue-600 px-3 py-1.5 text-xs font-medium text-white hover:bg-blue-700"
                      >
                        <Check className="h-3.5 w-3.5" />
                        Save
                      </button>
                      <button
                        type="button"
                        onClick={() => setIsEditing(false)}
                        className="inline-flex items-center gap-1 rounded-lg border border-slate-300 px-3 py-1.5 text-xs font-medium text-slate-700"
                      >
                        <X className="h-3.5 w-3.5" />
                        Cancel
                      </button>
                    </div>
                  </form>
                ) : (
                  <div className="flex items-start justify-between gap-3">
                    <div>
                      <h2 className="text-lg font-semibold text-slate-900">
                        {detailQuery.data.knowledge_base.name}
                      </h2>
                      <p className="text-xs text-slate-500 mt-0.5">
                        {detailQuery.data.knowledge_base.description ||
                          "No description provided."}
                      </p>
                    </div>
                    <button
                      type="button"
                      onClick={startEditing}
                      className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
                    >
                      <Pencil className="h-3.5 w-3.5" />
                      Rename
                    </button>
                  </div>
                )}
              </div>

              <div className="flex flex-col sm:flex-row gap-3 items-stretch sm:items-center justify-between">
                <div>
                  <input
                    ref={fileInputRef}
                    type="file"
                    multiple
                    accept=".pdf,.docx,.txt,.md"
                    onChange={(e) => void handleUploadIntoKb(e.target.files)}
                    className="hidden"
                    id="kb-direct-upload"
                  />
                  <label
                    htmlFor="kb-direct-upload"
                    className="inline-flex items-center gap-2 rounded-lg bg-blue-600 px-3.5 py-2 text-xs font-medium text-white hover:bg-blue-700 cursor-pointer"
                  >
                    <UploadCloud className="h-4 w-4" />
                    {uploadMutation.isPending
                      ? "Uploading..."
                      : "Upload Documents Here"}
                  </label>
                </div>

                {attachableDocuments.length > 0 && (
                  <form
                    onSubmit={handleAttachExisting}
                    className="flex items-center gap-2"
                  >
                    <select
                      aria-label="Move existing document to this knowledge base"
                      value={docToAttach}
                      onChange={(e) => setDocToAttach(e.target.value)}
                      className="rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs max-w-[200px]"
                    >
                      <option value="">Move existing doc...</option>
                      {attachableDocuments.map((doc) => (
                        <option key={doc.id} value={doc.id}>
                          {doc.filename}
                        </option>
                      ))}
                    </select>
                    <button
                      type="submit"
                      disabled={!docToAttach || assignDocMutation.isPending}
                      className="inline-flex items-center gap-1 rounded-lg border border-slate-300 px-2.5 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-50"
                    >
                      <FilePlus2 className="h-3.5 w-3.5" />
                      Move
                    </button>
                  </form>
                )}
              </div>

              <div className="divide-y divide-slate-200 border border-slate-200 rounded-lg overflow-hidden">
                {detailQuery.data.documents.length === 0 ? (
                  <p className="p-6 text-center text-xs text-slate-500">
                    No documents in this knowledge base yet.
                  </p>
                ) : (
                  detailQuery.data.documents.map((doc) => (
                    <div
                      key={doc.id}
                      className="px-3.5 py-2.5 flex items-center justify-between gap-3 bg-white"
                    >
                      <div className="min-w-0 flex items-center gap-2">
                        <span className="text-xs font-medium text-slate-800 truncate">
                          {doc.filename}
                        </span>
                        <StatusBadge
                          tone={
                            doc.status === "indexed"
                              ? "success"
                              : doc.status === "failed"
                                ? "error"
                                : "warning"
                          }
                          label={doc.status}
                        />
                      </div>
                      <button
                        type="button"
                        onClick={() => void handleRemoveDoc(doc.id)}
                        disabled={removeDocMutation.isPending}
                        className="inline-flex items-center gap-1 text-xs text-rose-600 hover:underline shrink-0"
                      >
                        <Trash2 className="h-3.5 w-3.5" />
                        Remove
                      </button>
                    </div>
                  ))
                )}
              </div>
            </>
          ) : null}
        </section>
      </div>
    </div>
  );
}
