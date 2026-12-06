export interface DocumentStatusCounts {
  total: number;
  uploaded: number;
  processing: number;
  indexed: number;
  failed: number;
}

export interface RecentDocumentSummary {
  id: string;
  filename: string;
  status: "uploaded" | "processing" | "indexed" | "failed";
  knowledge_base_id: string;
  page_count: number | null;
  chunk_count: number;
  updated_at: string;
}

export interface RecentConversationSummary {
  id: string;
  title: string;
  knowledge_base_id: string | null;
  message_count: number;
  updated_at: string;
}

export interface ProviderConfig {
  llm_provider: "openai" | "gemini";
  llm_model: string;
  embedding_provider: "sentence-transformers" | "openai";
  embedding_model: string;
  chunk_size_tokens: number;
  chunk_overlap_tokens: number;
  top_k: number;
  openai_configured: boolean;
  gemini_configured: boolean;
}

export interface ProviderConfigUpdate {
  llm_provider?: "openai" | "gemini";
  llm_model?: string;
  embedding_provider?: "sentence-transformers" | "openai";
  embedding_model?: string;
  chunk_size_tokens?: number;
  chunk_overlap_tokens?: number;
  top_k?: number;
}

export interface DashboardSummary {
  documents: DocumentStatusCounts;
  total_knowledge_bases: number;
  total_conversations: number;
  total_chunks: number;
  recent_documents: RecentDocumentSummary[];
  recent_conversations: RecentConversationSummary[];
  provider_config: ProviderConfig;
}
