import { ArrowUpRight, History as HistoryIcon, Search, Trash2 } from "lucide-react";
import { useMemo, useState } from "react";

import { useConversations, useDeleteConversation } from "@/hooks/useChat";
import { useKnowledgeBases } from "@/hooks/useDocuments";

interface HistoryPageProps {
  onOpenConversation: (conversationId: string) => void;
}

export function HistoryPage({ onOpenConversation }: HistoryPageProps) {
  const convQuery = useConversations();
  const kbQuery = useKnowledgeBases();
  const deleteMutation = useDeleteConversation();
  const [search, setSearch] = useState("");
  const [error, setError] = useState<string | null>(null);

  const kbNames = useMemo(() => {
    const map = new Map<string, string>();
    (kbQuery.data ?? []).forEach((kb) => map.set(kb.id, kb.name));
    return map;
  }, [kbQuery.data]);

  const filtered = useMemo(() => {
    const list = convQuery.data ?? [];
    if (!search.trim()) return list;
    const q = search.trim().toLowerCase();
    return list.filter((c) => c.title.toLowerCase().includes(q));
  }, [convQuery.data, search]);

  const handleDelete = async (id: string) => {
    setError(null);
    try {
      await deleteMutation.mutateAsync(id);
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Failed to delete conversation."
      );
    }
  };

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight text-slate-900">
          Conversation History
        </h1>
        <p className="text-sm text-slate-600 mt-1">
          Reopen past RAG conversations or remove threads you no longer need.
        </p>
      </div>

      {error && (
        <div className="rounded-lg border border-rose-200 bg-rose-50 px-3 py-2 text-xs text-rose-700">
          {error}
        </div>
      )}

      <section className="rounded-xl border border-slate-200 bg-white shadow-sm overflow-hidden">
        <div className="p-4 border-b border-slate-200">
          <div className="relative">
            <Search className="h-4 w-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
            <input
              type="text"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Search conversations by title..."
              className="w-full rounded-lg border border-slate-300 pl-9 pr-3 py-1.5 text-sm focus:border-blue-500 focus:outline-none"
            />
          </div>
        </div>

        {convQuery.isLoading ? (
          <div className="p-8 text-center text-sm text-slate-500">
            Loading conversation history...
          </div>
        ) : filtered.length === 0 ? (
          <div className="p-10 text-center">
            <HistoryIcon className="h-8 w-8 text-slate-400 mx-auto" />
            <p className="mt-2 text-sm font-medium text-slate-800">
              No conversations found
            </p>
            <p className="mt-1 text-xs text-slate-500">
              Start a conversation in AI Chat to see your history here.
            </p>
          </div>
        ) : (
          <div className="divide-y divide-slate-200">
            {filtered.map((conv) => (
              <div
                key={conv.id}
                className="p-4 flex flex-col sm:flex-row sm:items-center justify-between gap-3 hover:bg-slate-50"
              >
                <div className="min-w-0">
                  <p className="text-sm font-medium text-slate-900 truncate">
                    {conv.title}
                  </p>
                  <p className="text-xs text-slate-500 mt-1">
                    {conv.knowledge_base_id
                      ? kbNames.get(conv.knowledge_base_id) ?? "Knowledge Base"
                      : "Unassigned KB"}{" "}
                    • Updated {new Date(conv.updated_at).toLocaleString()}
                  </p>
                </div>

                <div className="flex items-center gap-2 shrink-0">
                  <button
                    type="button"
                    onClick={() => onOpenConversation(conv.id)}
                    className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
                  >
                    Open in Chat
                    <ArrowUpRight className="h-3.5 w-3.5" />
                  </button>
                  <button
                    type="button"
                    onClick={() => void handleDelete(conv.id)}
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
    </div>
  );
}
