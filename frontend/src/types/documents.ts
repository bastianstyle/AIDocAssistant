export interface KnowledgeBase {
  id: string;
  user_id: string;
  name: string;
  description: string | null;
  document_count: number;
  created_at: string;
  updated_at: string;
}

export interface KnowledgeBaseDetail {
  knowledge_base: KnowledgeBase;
  documents: DocumentItem[];
}

export type DocumentStatus = "uploaded" | "processing" | "indexed" | "failed";

export interface DocumentItem {
  id: string;
  user_id: string;
  knowledge_base_id: string;
  filename: string;
  mime_type: string;
  file_size_bytes: number;
  status: DocumentStatus;
  error_message: string | null;
  page_count: number | null;
  chunk_count: number;
  created_at: string;
  updated_at: string;
}

export interface DocumentPageItem {
  id: string;
  document_id: string;
  page_index: number;
  page_number: number | null;
  section_title: string | null;
  content: string;
  char_count: number;
}

export interface DocumentContentResponse {
  document: DocumentItem;
  pages: DocumentPageItem[];
}
