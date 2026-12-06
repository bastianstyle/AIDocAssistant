import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import {
  assignDocumentToKnowledgeBase,
  createKnowledgeBase,
  deleteDocument,
  deleteKnowledgeBase,
  fetchDocumentContent,
  fetchDocuments,
  fetchKnowledgeBaseDetail,
  fetchKnowledgeBases,
  reindexDocument,
  removeDocumentFromKnowledgeBase,
  updateKnowledgeBase,
  uploadDocuments,
} from "@/services/documents";

export function useKnowledgeBases() {
  return useQuery({
    queryKey: ["knowledge-bases"],
    queryFn: fetchKnowledgeBases,
  });
}

export function useKnowledgeBaseDetail(knowledgeBaseId: string | null) {
  return useQuery({
    queryKey: ["knowledge-base-detail", knowledgeBaseId],
    queryFn: () => fetchKnowledgeBaseDetail(knowledgeBaseId!),
    enabled: Boolean(knowledgeBaseId),
  });
}

export function useCreateKnowledgeBase() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: createKnowledgeBase,
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["knowledge-bases"] });
    },
  });
}

export function useUpdateKnowledgeBase() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({
      knowledgeBaseId,
      name,
      description,
    }: {
      knowledgeBaseId: string;
      name?: string;
      description?: string | null;
    }) => updateKnowledgeBase(knowledgeBaseId, { name, description }),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["knowledge-bases"] });
      void queryClient.invalidateQueries({ queryKey: ["knowledge-base-detail"] });
    },
  });
}

export function useDeleteKnowledgeBase() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (knowledgeBaseId: string) =>
      deleteKnowledgeBase(knowledgeBaseId),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["knowledge-bases"] });
      void queryClient.invalidateQueries({ queryKey: ["knowledge-base-detail"] });
      void queryClient.invalidateQueries({ queryKey: ["documents"] });
    },
  });
}

export function useAssignDocumentToKnowledgeBase() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({
      knowledgeBaseId,
      documentId,
    }: {
      knowledgeBaseId: string;
      documentId: string;
    }) => assignDocumentToKnowledgeBase(knowledgeBaseId, documentId),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["knowledge-bases"] });
      void queryClient.invalidateQueries({ queryKey: ["knowledge-base-detail"] });
      void queryClient.invalidateQueries({ queryKey: ["documents"] });
    },
  });
}

export function useRemoveDocumentFromKnowledgeBase() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({
      knowledgeBaseId,
      documentId,
    }: {
      knowledgeBaseId: string;
      documentId: string;
    }) => removeDocumentFromKnowledgeBase(knowledgeBaseId, documentId),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["knowledge-bases"] });
      void queryClient.invalidateQueries({ queryKey: ["knowledge-base-detail"] });
      void queryClient.invalidateQueries({ queryKey: ["documents"] });
    },
  });
}

export function useDocuments(knowledgeBaseId?: string) {
  return useQuery({
    queryKey: ["documents", knowledgeBaseId ?? "all"],
    queryFn: () => fetchDocuments(knowledgeBaseId),
  });
}

export function useDocumentContent(documentId: string | null) {
  return useQuery({
    queryKey: ["document-content", documentId],
    queryFn: () => fetchDocumentContent(documentId!),
    enabled: Boolean(documentId),
  });
}

export function useUploadDocuments() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({
      knowledgeBaseId,
      files,
    }: {
      knowledgeBaseId: string;
      files: File[];
    }) => uploadDocuments(knowledgeBaseId, files),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["documents"] });
    },
  });
}

export function useReindexDocument() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (documentId: string) => reindexDocument(documentId),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["documents"] });
      void queryClient.invalidateQueries({ queryKey: ["document-content"] });
    },
  });
}

export function useDeleteDocument() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (documentId: string) => deleteDocument(documentId),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["documents"] });
    },
  });
}
