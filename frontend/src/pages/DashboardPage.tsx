import {
  BookOpen,
  Cpu,
  Database,
  FileText,
  Layers,
  MessageSquare,
  RefreshCw,
  Server,
} from "lucide-react";

import { StatusBadge } from "@/components/ui/StatusBadge";
import { useDashboardSummary } from "@/hooks/useDashboard";
import { useApiHealth, useDatabaseHealth } from "@/hooks/useHealth";
import type { User } from "@/types/auth";
import type { NavSection } from "@/types/health";

interface DashboardPageProps {
  user: User;
  onNavigate: (section: NavSection) => void;
  onOpenConversation: (conversationId: string) => void;
}

export function DashboardPage({
  user,
  onNavigate,
  onOpenConversation,
}: DashboardPageProps) {
  const summaryQuery = useDashboardSummary();
  const apiHealth = useApiHealth();
  const dbHealth = useDatabaseHealth();

  const handleRefresh = () => {
    void summaryQuery.refetch();
    void apiHealth.refetch();
    void dbHealth.refetch();
  };

  const isRefreshing =
    summaryQuery.isFetching || apiHealth.isFetching || dbHealth.isFetching;

  const summary = summaryQuery.data;

  const dbTone = dbHealth.isError
    ? "error"
    : dbHealth.data?.status === "ok"
      ? "success"
      : dbHealth.data?.status === "degraded"
        ? "warning"
        : "error";

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-slate-900">
            Welcome back, {user.full_name}
          </h1>
          <p className="text-sm text-slate-600 mt-1">
            Live database statistics, processing status, recent activity, and
            system health.
          </p>
        </div>

        <button
          type="button"
          onClick={handleRefresh}
          disabled={isRefreshing}
          className="inline-flex items-center gap-2 rounded-lg border border-slate-300 bg-white px-4 py-2 text-sm font-medium text-slate-700 shadow-sm hover:bg-slate-50 disabled:opacity-50"
        >
          <RefreshCw
            className={`h-4 w-4 ${isRefreshing ? "animate-spin" : ""}`}
          />
          Refresh
        </button>
      </div>

      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
          <div className="flex items-center justify-between text-slate-500 text-xs font-medium">
            <span>Total Documents</span>
            <FileText className="h-4 w-4 text-blue-600" />
          </div>
          <p className="mt-2 text-2xl font-semibold text-slate-900">
            {summary ? summary.documents.total : "—"}
          </p>
          <p className="mt-1 text-xs text-slate-500">
            {summary
              ? `${summary.documents.indexed} indexed • ${summary.documents.failed} failed`
              : "Loading..."}
          </p>
        </div>

        <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
          <div className="flex items-center justify-between text-slate-500 text-xs font-medium">
            <span>Knowledge Bases</span>
            <BookOpen className="h-4 w-4 text-indigo-600" />
          </div>
          <p className="mt-2 text-2xl font-semibold text-slate-900">
            {summary ? summary.total_knowledge_bases : "—"}
          </p>
          <button
            type="button"
            onClick={() => onNavigate("knowledge-bases")}
            className="mt-1 text-xs text-blue-600 hover:underline"
          >
            Manage knowledge bases
          </button>
        </div>

        <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
          <div className="flex items-center justify-between text-slate-500 text-xs font-medium">
            <span>Conversations</span>
            <MessageSquare className="h-4 w-4 text-emerald-600" />
          </div>
          <p className="mt-2 text-2xl font-semibold text-slate-900">
            {summary ? summary.total_conversations : "—"}
          </p>
          <button
            type="button"
            onClick={() => onNavigate("chat")}
            className="mt-1 text-xs text-blue-600 hover:underline"
          >
            Open AI Chat
          </button>
        </div>

        <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
          <div className="flex items-center justify-between text-slate-500 text-xs font-medium">
            <span>Vector Chunks</span>
            <Layers className="h-4 w-4 text-amber-600" />
          </div>
          <p className="mt-2 text-2xl font-semibold text-slate-900">
            {summary ? summary.total_chunks : "—"}
          </p>
          <p className="mt-1 text-xs text-slate-500">
            Stored in pgvector schema
          </p>
        </div>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
          <div className="flex items-center justify-between mb-3">
            <h2 className="text-sm font-semibold text-slate-900">
              Recent Documents
            </h2>
            <button
              type="button"
              onClick={() => onNavigate("documents")}
              className="text-xs text-blue-600 hover:underline"
            >
              View all
            </button>
          </div>

          {summaryQuery.isLoading ? (
            <p className="text-xs text-slate-500">Loading recent documents...</p>
          ) : !summary || summary.recent_documents.length === 0 ? (
            <p className="text-xs text-slate-500">
              No documents uploaded yet.
            </p>
          ) : (
            <div className="divide-y divide-slate-100">
              {summary.recent_documents.map((doc) => (
                <div
                  key={doc.id}
                  className="py-2.5 flex items-center justify-between gap-2 text-xs"
                >
                  <div className="min-w-0">
                    <p className="font-medium text-slate-800 truncate">
                      {doc.filename}
                    </p>
                    <p className="text-[11px] text-slate-400">
                      {doc.chunk_count} chunk(s) •{" "}
                      {new Date(doc.updated_at).toLocaleString()}
                    </p>
                  </div>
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
              ))}
            </div>
          )}
        </section>

        <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
          <div className="flex items-center justify-between mb-3">
            <h2 className="text-sm font-semibold text-slate-900">
              Recent Conversations
            </h2>
            <button
              type="button"
              onClick={() => onNavigate("history")}
              className="text-xs text-blue-600 hover:underline"
            >
              View all
            </button>
          </div>

          {summaryQuery.isLoading ? (
            <p className="text-xs text-slate-500">
              Loading recent conversations...
            </p>
          ) : !summary || summary.recent_conversations.length === 0 ? (
            <p className="text-xs text-slate-500">
              No conversations started yet.
            </p>
          ) : (
            <div className="divide-y divide-slate-100">
              {summary.recent_conversations.map((conv) => (
                <button
                  key={conv.id}
                  type="button"
                  onClick={() => onOpenConversation(conv.id)}
                  className="w-full py-2.5 flex items-center justify-between gap-2 text-left text-xs hover:bg-slate-50 rounded px-1"
                >
                  <div className="min-w-0">
                    <p className="font-medium text-slate-800 truncate">
                      {conv.title}
                    </p>
                    <p className="text-[11px] text-slate-400">
                      {conv.message_count} message(s) •{" "}
                      {new Date(conv.updated_at).toLocaleString()}
                    </p>
                  </div>
                  <span className="text-blue-600 shrink-0">Open</span>
                </button>
              ))}
            </div>
          )}
        </section>
      </div>

      <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
        <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
          <div className="flex items-center justify-between mb-3">
            <div className="flex items-center gap-2">
              <Cpu className="h-4 w-4 text-blue-600" />
              <h2 className="text-sm font-semibold text-slate-900">
                Model & Pipeline Config
              </h2>
            </div>
            <button
              type="button"
              onClick={() => onNavigate("settings")}
              className="text-xs text-blue-600 hover:underline"
            >
              Edit
            </button>
          </div>
          {summary ? (
            <dl className="grid grid-cols-2 gap-1.5 text-xs">
              <dt className="text-slate-500">LLM</dt>
              <dd className="font-medium text-slate-800 text-right truncate">
                {summary.provider_config.llm_provider}:
                {summary.provider_config.llm_model}
              </dd>
              <dt className="text-slate-500">Embedding</dt>
              <dd className="font-medium text-slate-800 text-right truncate">
                {summary.provider_config.embedding_model}
              </dd>
              <dt className="text-slate-500">Chunk / Overlap</dt>
              <dd className="font-medium text-slate-800 text-right">
                {summary.provider_config.chunk_size_tokens} /{" "}
                {summary.provider_config.chunk_overlap_tokens}
              </dd>
              <dt className="text-slate-500">Top K</dt>
              <dd className="font-medium text-slate-800 text-right">
                {summary.provider_config.top_k}
              </dd>
            </dl>
          ) : (
            <p className="text-xs text-slate-500">Loading configuration...</p>
          )}
        </section>

        <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
          <div className="flex items-start justify-between gap-3">
            <div className="flex items-center gap-2">
              <Server className="h-4 w-4 text-blue-600" />
              <h2 className="text-sm font-semibold text-slate-900">
                Backend API
              </h2>
            </div>
            {apiHealth.isLoading ? (
              <StatusBadge tone="neutral" label="Checking..." />
            ) : apiHealth.isError ? (
              <StatusBadge tone="error" label="Unreachable" />
            ) : (
              <StatusBadge tone="success" label="Healthy" />
            )}
          </div>
          {apiHealth.data ? (
            <dl className="mt-3 grid grid-cols-2 gap-1.5 text-xs">
              <dt className="text-slate-500">Version</dt>
              <dd className="font-medium text-slate-800 text-right">
                {apiHealth.data.version}
              </dd>
              <dt className="text-slate-500">Environment</dt>
              <dd className="font-medium text-slate-800 text-right">
                {apiHealth.data.environment}
              </dd>
            </dl>
          ) : (
            <p className="mt-3 text-xs text-slate-500">
              Checking API health...
            </p>
          )}
        </section>

        <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
          <div className="flex items-start justify-between gap-3">
            <div className="flex items-center gap-2">
              <Database className="h-4 w-4 text-indigo-600" />
              <h2 className="text-sm font-semibold text-slate-900">
                PostgreSQL + pgvector
              </h2>
            </div>
            {dbHealth.isLoading ? (
              <StatusBadge tone="neutral" label="Checking..." />
            ) : (
              <StatusBadge
                tone={dbTone}
                label={
                  dbHealth.isError
                    ? "Error"
                    : dbHealth.data?.status === "ok"
                      ? "Connected"
                      : dbHealth.data?.status === "degraded"
                        ? "Degraded"
                        : "Disconnected"
                }
              />
            )}
          </div>
          {dbHealth.data ? (
            <p className="mt-3 text-xs text-slate-600">
              {dbHealth.data.detail}
            </p>
          ) : (
            <p className="mt-3 text-xs text-slate-500">
              Checking database readiness...
            </p>
          )}
        </section>
      </div>
    </div>
  );
}
