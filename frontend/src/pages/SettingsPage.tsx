import axios from "axios";
import { CheckCircle2, Save } from "lucide-react";
import { useEffect, useState, type FormEvent } from "react";

import { StatusBadge } from "@/components/ui/StatusBadge";
import {
  useProviderConfig,
  useUpdateProviderConfig,
} from "@/hooks/useDashboard";

type LLMProviderName = "openai" | "gemini";

const defaultLlmModels: Record<LLMProviderName, string> = {
  openai: "gpt-4o-mini",
  gemini: "gemini-3.5-flash-lite",
};

export function SettingsPage() {
  const configQuery = useProviderConfig();
  const updateMutation = useUpdateProviderConfig();

  const [llmProvider, setLlmProvider] = useState<LLMProviderName>("gemini");
  const [llmModel, setLlmModel] = useState("");
  const [embeddingProvider, setEmbeddingProvider] = useState<
    "sentence-transformers" | "openai"
  >("sentence-transformers");
  const [embeddingModel, setEmbeddingModel] = useState("");
  const [chunkSize, setChunkSize] = useState(800);
  const [chunkOverlap, setChunkOverlap] = useState(150);
  const [topK, setTopK] = useState(5);
  const [savedNotice, setSavedNotice] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  useEffect(() => {
    if (!configQuery.data) return;
    const c = configQuery.data;
    const provider = c.llm_provider;
    const model = c.llm_model.trim().toLowerCase();
    const matchesProvider =
      provider === "gemini"
        ? model.startsWith("gemini-")
        : model.startsWith("gpt-") ||
          model.startsWith("o1") ||
          model.startsWith("o3") ||
          model.startsWith("o4") ||
          model.startsWith("chatgpt-");
    setLlmProvider(provider);
    setLlmModel(matchesProvider ? c.llm_model : defaultLlmModels[provider]);
    setEmbeddingProvider(c.embedding_provider);
    setEmbeddingModel(c.embedding_model);
    setChunkSize(c.chunk_size_tokens);
    setChunkOverlap(c.chunk_overlap_tokens);
    setTopK(c.top_k);
  }, [configQuery.data]);

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setErrorMsg(null);
    setSavedNotice(false);
    try {
      await updateMutation.mutateAsync({
        llm_provider: llmProvider,
        llm_model: llmModel,
        embedding_provider: embeddingProvider,
        embedding_model: embeddingModel,
        chunk_size_tokens: chunkSize,
        chunk_overlap_tokens: chunkOverlap,
        top_k: topK,
      });
      setSavedNotice(true);
    } catch (err) {
      if (axios.isAxiosError(err) && typeof err.response?.data?.detail === "string") {
        setErrorMsg(err.response.data.detail);
      } else {
        setErrorMsg("Failed to update settings.");
      }
    }
  };

  const apiKeyConfigured =
    llmProvider === "gemini"
      ? configQuery.data?.gemini_configured
      : configQuery.data?.openai_configured;

  return (
    <div className="space-y-6 max-w-2xl">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight text-slate-900">
          Settings & Model Configuration
        </h1>
        <p className="text-sm text-slate-600 mt-1">
          Choose OpenAI or Gemini and its model. Set OPENAI_API_KEY or GOOGLE_API_KEY
          in the backend .env; embedding and retrieval settings are separate.
        </p>
      </div>

      {configQuery.isLoading ? (
        <p className="text-sm text-slate-500">Loading settings...</p>
      ) : (
        <form
          onSubmit={handleSubmit}
          className="rounded-xl border border-slate-200 bg-white p-6 shadow-sm space-y-5"
        >
          <div className="flex items-center justify-between pb-3 border-b border-slate-200">
            <span className="text-xs font-medium text-slate-600">
              {llmProvider === "gemini"
                ? "Gemini API Key Status"
                : "OpenAI API Key Status"}
            </span>
            <StatusBadge
              tone={apiKeyConfigured ? "success" : "neutral"}
              label={apiKeyConfigured ? "Configured via .env" : "Not configured"}
            />
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <div>
              <label
                htmlFor="llm-provider"
                className="block text-xs font-medium text-slate-700"
              >
                LLM Provider
              </label>
              <select
                id="llm-provider"
                value={llmProvider}
                onChange={(e) => {
                  const provider = e.target.value as LLMProviderName;
                  setLlmProvider(provider);
                  setLlmModel(defaultLlmModels[provider]);
                }}
                className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm"
              >
                <option value="openai">OpenAI</option>
                <option value="gemini">Google Gemini</option>
              </select>
            </div>

            <div>
              <label
                htmlFor="llm-model"
                className="block text-xs font-medium text-slate-700"
              >
                LLM Model
              </label>
              <input
                id="llm-model"
                type="text"
                required
                value={llmModel}
                onChange={(e) => setLlmModel(e.target.value)}
                className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
              />
            </div>

            <div>
              <label
                htmlFor="embedding-provider"
                className="block text-xs font-medium text-slate-700"
              >
                Embedding Provider
              </label>
              <select
                id="embedding-provider"
                value={embeddingProvider}
                onChange={(e) =>
                  setEmbeddingProvider(
                    e.target.value as
                      | "sentence-transformers"
                      | "openai"
                  )
                }
                className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm"
              >
                <option value="sentence-transformers">
                  Sentence Transformers
                </option>
                <option value="openai">OpenAI</option>
              </select>
            </div>

            <div>
              <label
                htmlFor="embedding-model"
                className="block text-xs font-medium text-slate-700"
              >
                Embedding Model
              </label>
              <input
                id="embedding-model"
                type="text"
                required
                value={embeddingModel}
                onChange={(e) => setEmbeddingModel(e.target.value)}
                className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
              />
            </div>

            <div>
              <label
                htmlFor="chunk-size"
                className="block text-xs font-medium text-slate-700"
              >
                Chunk Size (tokens)
              </label>
              <input
                id="chunk-size"
                type="number"
                min={100}
                max={4000}
                required
                value={chunkSize}
                onChange={(e) => setChunkSize(Number(e.target.value))}
                className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
              />
            </div>

            <div>
              <label
                htmlFor="chunk-overlap"
                className="block text-xs font-medium text-slate-700"
              >
                Chunk Overlap (tokens)
              </label>
              <input
                id="chunk-overlap"
                type="number"
                min={0}
                max={1000}
                required
                value={chunkOverlap}
                onChange={(e) => setChunkOverlap(Number(e.target.value))}
                className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
              />
            </div>

            <div>
              <label
                htmlFor="top-k"
                className="block text-xs font-medium text-slate-700"
              >
                Retrieval Top K
              </label>
              <input
                id="top-k"
                type="number"
                min={1}
                max={20}
                required
                value={topK}
                onChange={(e) => setTopK(Number(e.target.value))}
                className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
              />
            </div>
          </div>

          {errorMsg && (
            <p className="text-xs text-rose-700 bg-rose-50 border border-rose-200 rounded-lg px-3 py-2">
              {errorMsg}
            </p>
          )}
          {savedNotice && (
            <p className="inline-flex items-center gap-1.5 text-xs text-emerald-700 bg-emerald-50 border border-emerald-200 rounded-lg px-3 py-2">
              <CheckCircle2 className="h-4 w-4" />
              Configuration saved to database.
            </p>
          )}

          <div>
            <button
              type="submit"
              disabled={updateMutation.isPending}
              className="inline-flex items-center gap-2 rounded-lg bg-blue-600 px-4 py-2 text-sm font-medium text-white hover:bg-blue-700 disabled:opacity-50"
            >
              <Save className="h-4 w-4" />
              {updateMutation.isPending ? "Saving..." : "Save Configuration"}
            </button>
          </div>
        </form>
      )}
    </div>
  );
}
