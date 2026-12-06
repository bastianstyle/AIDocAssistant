import { apiClient } from "@/services/api";
import type {
  DocumentContentResponse,
  DocumentItem,
  KnowledgeBase,
  KnowledgeBaseDetail,
} from "@/types/documents";

export async function fetchKnowledgeBases(): Promise<KnowledgeBase[]> {
  const { data } = await apiClient.get<KnowledgeBase[]>("/knowledge-bases");
  return data;
}

export async function fetchKnowledgeBaseDetail(
  knowledgeBaseId: string
): Promise<KnowledgeBaseDetail> {
  const { data } = await apiClient.get<KnowledgeBaseDetail>(
    `/knowledge-bases/${knowledgeBaseId}`
  );
  return data;
}

export async function createKnowledgeBase(payload: {
  name: string;
  description?: string;
}): Promise<KnowledgeBase> {
  const { data } = await apiClient.post<KnowledgeBase>(
    "/knowledge-bases",
    payload
  );
  return data;
}

export async function updateKnowledgeBase(
  knowledgeBaseId: string,
  payload: { name?: string; description?: string | null }
): Promise<KnowledgeBase> {
  const { data } = await apiClient.patch<KnowledgeBase>(
    `/knowledge-bases/${knowledgeBaseId}`,
    payload
  );
  return data;
}

export async function deleteKnowledgeBase(
  knowledgeBaseId: string
): Promise<void> {
  await apiClient.delete(`/knowledge-bases/${knowledgeBaseId}`);
}

export async function assignDocumentToKnowledgeBase(
  knowledgeBaseId: string,
  documentId: string
): Promise<DocumentItem> {
  const { data } = await apiClient.post<DocumentItem>(
    `/knowledge-bases/${knowledgeBaseId}/documents`,
    { document_id: documentId }
  );
  return data;
}

export async function removeDocumentFromKnowledgeBase(
  knowledgeBaseId: string,
  documentId: string
): Promise<void> {
  await apiClient.delete(
    `/knowledge-bases/${knowledgeBaseId}/documents/${documentId}`
  );
}

export async function fetchDocuments(
  knowledgeBaseId?: string
): Promise<DocumentItem[]> {
  const { data } = await apiClient.get<DocumentItem[]>("/documents", {
    params: knowledgeBaseId ? { knowledge_base_id: knowledgeBaseId } : undefined,
  });
  return data;
}

export async function uploadDocuments(
  knowledgeBaseId: string,
  files: File[]
): Promise<DocumentItem[]> {
  const formData = new FormData();
  formData.append("knowledge_base_id", knowledgeBaseId);
  files.forEach((file) => {
    formData.append("files", file);
  });

  const { data } = await apiClient.post<DocumentItem[]>(
    "/documents/upload",
    formData,
    {
      headers: {
        "Content-Type": "multipart/form-data",
      },
      timeout: 300000,
    }
  );
  return data;
}

export async function fetchDocumentContent(
  documentId: string
): Promise<DocumentContentResponse> {
  const { data } = await apiClient.get<DocumentContentResponse>(
    `/documents/${documentId}/content`
  );
  return data;
}

export async function reindexDocument(
  documentId: string
): Promise<DocumentItem> {
  const { data } = await apiClient.post<DocumentItem>(
    `/documents/${documentId}/reindex`,
    undefined,
    { timeout: 300000 }
  );
  return data;
}

export async function deleteDocument(documentId: string): Promise<void> {
  await apiClient.delete(`/documents/${documentId}`);
}
