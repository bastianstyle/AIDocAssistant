export interface Citation {
  source_id: string;
  document_id: string;
  filename: string;
  page_number: number | null;
  chunk_id: string;
  chunk_index: number;
  section_title: string | null;
  excerpt: string;
  similarity_score: number;
}

export interface ChatMessage {
  id: string;
  conversation_id: string;
  role: "user" | "assistant" | "system";
  content: string;
  citations_json: Citation[] | null;
  model_name: string | null;
  created_at: string;
}

export interface Conversation {
  id: string;
  user_id: string;
  knowledge_base_id: string | null;
  title: string;
  created_at: string;
  updated_at: string;
}

export interface ChatRequest {
  knowledge_base_id: string;
  question: string;
  conversation_id?: string | null;
  top_k?: number;
  retrieval_mode?: "hybrid" | "vector";
}

export interface ChatResponse {
  conversation_id: string;
  message_id: string;
  answer: string;
  citations: Citation[];
  model_name: string;
  insufficient_evidence: boolean;
  retrieval_mode?: string;
  rewritten_query?: string | null;
}
