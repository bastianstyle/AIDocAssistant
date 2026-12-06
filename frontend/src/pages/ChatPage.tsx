import { useQueryClient } from "@tanstack/react-query";
import {
  Bot,
  Loader2,
  MessageSquarePlus,
  Send,
  Trash2,
  User as UserIcon,
} from "lucide-react";
import { useEffect, useRef, useState, type FormEvent, type KeyboardEvent } from "react";

import { CitationCard } from "@/components/chat/CitationCard";
import {
  useConversationMessages,
  useConversations,
  useDeleteConversation,
} from "@/hooks/useChat";
import { useKnowledgeBases } from "@/hooks/useDocuments";
import { streamChatMessage } from "@/services/chat";
import type { ChatMessage } from "@/types/chat";

interface ChatPageProps {
  selectedConversationId: string | null;
  onSelectConversation: (conversationId: string | null) => void;
}

export function ChatPage({
  selectedConversationId,
  onSelectConversation,
}: ChatPageProps) {
  const queryClient = useQueryClient();
  const kbQuery = useKnowledgeBases();
  const convQuery = useConversations();
  const messagesQuery = useConversationMessages(selectedConversationId);
  const deleteConvMutation = useDeleteConversation();

  const [selectedKbId, setSelectedKbId] = useState<string>("");
  const [retrievalMode, setRetrievalMode] = useState<"hybrid" | "vector">(
    "hybrid"
  );
  const [question, setQuestion] = useState<string>("");
  const [isStreaming, setIsStreaming] = useState<boolean>(false);
  const [pendingUserQuestion, setPendingUserQuestion] = useState<string | null>(
    null
  );
  const [streamingText, setStreamingText] = useState<string>("");
  const [chatError, setChatError] = useState<string | null>(null);

  const threadEndRef = useRef<HTMLDivElement | null>(null);
  const knowledgeBases = kbQuery.data ?? [];
  const conversations = convQuery.data ?? [];
  const persistedMessages: ChatMessage[] = messagesQuery.data ?? [];

  useEffect(() => {
    if (!selectedKbId && knowledgeBases.length > 0) {
      setSelectedKbId(knowledgeBases[0].id);
    }
  }, [knowledgeBases, selectedKbId]);

  useEffect(() => {
    if (!selectedConversationId) return;
    const conv = conversations.find((c) => c.id === selectedConversationId);
    if (conv?.knowledge_base_id) {
      setSelectedKbId(conv.knowledge_base_id);
    }
  }, [conversations, selectedConversationId]);

  useEffect(() => {
    threadEndRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [persistedMessages.length, streamingText, pendingUserQuestion]);

  const handleNewConversation = () => {
    onSelectConversation(null);
    setChatError(null);
    setPendingUserQuestion(null);
    setStreamingText("");
  };

  const handleDeleteConversation = async (id: string) => {
    setChatError(null);
    try {
      await deleteConvMutation.mutateAsync(id);
      if (selectedConversationId === id) {
        onSelectConversation(null);
      }
    } catch (err) {
      setChatError(
        err instanceof Error ? err.message : "Failed to delete conversation."
      );
    }
  };

  const submitQuestion = async () => {
    const trimmed = question.trim();
    if (!trimmed || !selectedKbId || isStreaming) return;

    setChatError(null);
    setQuestion("");
    setPendingUserQuestion(trimmed);
    setStreamingText("");
    setIsStreaming(true);

    let activeConvId = selectedConversationId;

    try {
      await streamChatMessage(
        {
          knowledge_base_id: selectedKbId,
          question: trimmed,
          conversation_id: selectedConversationId,
          retrieval_mode: retrievalMode,
        },
        {
          onMeta: (convId) => {
            activeConvId = convId;
            if (!selectedConversationId) {
              onSelectConversation(convId);
            }
          },
          onDelta: (token) => {
            setStreamingText((prev) => prev + token);
          },
          onDone: (result) => {
            activeConvId = result.conversation_id;
            onSelectConversation(result.conversation_id);
          },
          onError: (detail) => {
            setChatError(detail);
          },
        }
      );
      await queryClient.invalidateQueries({ queryKey: ["conversations"] });
      if (activeConvId) {
        await queryClient.invalidateQueries({
          queryKey: ["conversation-messages", activeConvId],
        });
      }
    } catch (err) {
      setChatError(
        err instanceof Error ? err.message : "Failed to send message."
      );
    } finally {
      setIsStreaming(false);
      setPendingUserQuestion(null);
      setStreamingText("");
    }
  };

  const handleFormSubmit = (e: FormEvent) => {
    e.preventDefault();
    void submitQuestion();
  };

  const handleKeyDown = (e: KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      void submitQuestion();
    }
  };

  return (
    <div className="grid grid-cols-1 lg:grid-cols-12 gap-5 h-[calc(100vh-6rem)] min-h-[540px]">
      <aside className="lg:col-span-4 rounded-xl border border-slate-200 bg-white shadow-sm flex flex-col overflow-hidden">
        <div className="p-3.5 border-b border-slate-200 flex items-center justify-between gap-2">
          <h2 className="text-sm font-semibold text-slate-900">Conversations</h2>
          <button
            type="button"
            onClick={handleNewConversation}
            className="inline-flex items-center gap-1.5 rounded-lg bg-blue-600 px-3 py-1.5 text-xs font-medium text-white hover:bg-blue-700"
          >
            <MessageSquarePlus className="h-3.5 w-3.5" />
            New Chat
          </button>
        </div>

        <div className="flex-1 overflow-y-auto divide-y divide-slate-100">
          {convQuery.isLoading ? (
            <p className="p-4 text-xs text-slate-500">
              Loading conversations...
            </p>
          ) : conversations.length === 0 ? (
            <p className="p-4 text-xs text-slate-500">
              No conversations yet. Select a knowledge base and ask a question.
            </p>
          ) : (
            conversations.map((conv) => {
              const isSelected = conv.id === selectedConversationId;
              return (
                <div
                  key={conv.id}
                  className={`flex items-center justify-between gap-2 px-3.5 py-2.5 text-xs ${
                    isSelected ? "bg-blue-50" : "hover:bg-slate-50"
                  }`}
                >
                  <button
                    type="button"
                    onClick={() => {
                      onSelectConversation(conv.id);
                      setChatError(null);
                    }}
                    className="flex-1 text-left min-w-0"
                  >
                    <p
                      className={`font-medium truncate ${
                        isSelected ? "text-blue-700" : "text-slate-800"
                      }`}
                    >
                      {conv.title}
                    </p>
                    <p className="text-[11px] text-slate-400 mt-0.5">
                      {new Date(conv.updated_at).toLocaleString()}
                    </p>
                  </button>
                  <button
                    type="button"
                    aria-label={`Delete ${conv.title}`}
                    onClick={() => void handleDeleteConversation(conv.id)}
                    className="rounded p-1 text-slate-400 hover:bg-rose-50 hover:text-rose-600"
                  >
                    <Trash2 className="h-3.5 w-3.5" />
                  </button>
                </div>
              );
            })
          )}
        </div>
      </aside>

      <section className="lg:col-span-8 rounded-xl border border-slate-200 bg-white shadow-sm flex flex-col overflow-hidden">
        <div className="px-4 py-3 border-b border-slate-200 flex flex-col sm:flex-row sm:items-center justify-between gap-3">
          <div>
            <h1 className="text-sm font-semibold text-slate-900">
              Grounded AI Chat
            </h1>
            <p className="text-xs text-slate-500">
              Answers are grounded in your selected knowledge base with traceable
              citations.
            </p>
          </div>

          <div className="flex items-center gap-2 flex-wrap">
            <select
              aria-label="Select retrieval mode"
              value={retrievalMode}
              onChange={(e) =>
                setRetrievalMode(e.target.value as "hybrid" | "vector")
              }
              disabled={isStreaming}
              className="rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs font-medium text-slate-700"
            >
              <option value="hybrid">Hybrid (Vector + Keyword)</option>
              <option value="vector">Vector Baseline</option>
            </select>

            <div className="sm:w-56">
              <select
                aria-label="Select knowledge base"
                value={selectedKbId}
                onChange={(e) => setSelectedKbId(e.target.value)}
                disabled={knowledgeBases.length === 0 || isStreaming}
                className="w-full rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs font-medium text-slate-800"
              >
                {knowledgeBases.length === 0 ? (
                  <option value="">
                    No knowledge base — create one in Documents
                  </option>
                ) : (
                  knowledgeBases.map((kb) => (
                    <option key={kb.id} value={kb.id}>
                      KB: {kb.name}
                    </option>
                  ))
                )}
              </select>
            </div>
          </div>
        </div>

        <div className="flex-1 overflow-y-auto p-4 space-y-4">
          {messagesQuery.isLoading && selectedConversationId ? (
            <div className="py-8 text-center text-xs text-slate-500">
              Loading conversation history...
            </div>
          ) : persistedMessages.length === 0 && !pendingUserQuestion ? (
            <div className="h-full flex flex-col items-center justify-center text-center px-6 py-12">
              <Bot className="h-9 w-9 text-blue-600 mb-2" />
              <p className="text-sm font-medium text-slate-800">
                Ask a question about your documents
              </p>
              <p className="text-xs text-slate-500 mt-1 max-w-md">
                Supports English and Indonesian queries. Every material answer
                includes verifiable document and page citations when available.
              </p>
            </div>
          ) : (
            <>
              {persistedMessages.map((msg) => {
                const isUser = msg.role === "user";
                const citations = msg.citations_json ?? [];
                return (
                  <div
                    key={msg.id}
                    className={`flex gap-3 ${
                      isUser ? "justify-end" : "justify-start"
                    }`}
                  >
                    {!isUser && (
                      <div className="h-7 w-7 rounded-full bg-blue-100 text-blue-700 flex items-center justify-center shrink-0 mt-0.5">
                        <Bot className="h-4 w-4" />
                      </div>
                    )}

                    <div
                      className={`max-w-[85%] space-y-2 ${
                        isUser ? "items-end" : "items-start"
                      }`}
                    >
                      <div
                        className={`rounded-xl px-4 py-2.5 text-sm whitespace-pre-wrap ${
                          isUser
                            ? "bg-blue-600 text-white"
                            : "bg-slate-100 text-slate-900"
                        }`}
                      >
                        {msg.content}
                      </div>

                      {!isUser && citations.length > 0 && (
                        <div className="space-y-1.5">
                          <p className="text-[11px] font-semibold uppercase tracking-wide text-slate-500">
                            Sources ({citations.length})
                          </p>
                          {citations.map((cit) => (
                            <CitationCard
                              key={`${msg.id}-${cit.chunk_id}`}
                              citation={cit}
                            />
                          ))}
                        </div>
                      )}
                    </div>

                    {isUser && (
                      <div className="h-7 w-7 rounded-full bg-slate-200 text-slate-700 flex items-center justify-center shrink-0 mt-0.5">
                        <UserIcon className="h-4 w-4" />
                      </div>
                    )}
                  </div>
                );
              })}

              {pendingUserQuestion && (
                <div className="flex gap-3 justify-end">
                  <div className="max-w-[85%] rounded-xl bg-blue-600 px-4 py-2.5 text-sm text-white whitespace-pre-wrap">
                    {pendingUserQuestion}
                  </div>
                  <div className="h-7 w-7 rounded-full bg-slate-200 text-slate-700 flex items-center justify-center shrink-0 mt-0.5">
                    <UserIcon className="h-4 w-4" />
                  </div>
                </div>
              )}

              {isStreaming && (
                <div className="flex gap-3 justify-start">
                  <div className="h-7 w-7 rounded-full bg-blue-100 text-blue-700 flex items-center justify-center shrink-0 mt-0.5">
                    <Loader2 className="h-4 w-4 animate-spin" />
                  </div>
                  <div className="max-w-[85%] rounded-xl bg-slate-100 px-4 py-2.5 text-sm text-slate-900 whitespace-pre-wrap">
                    {streamingText || "Searching knowledge base and generating..."}
                  </div>
                </div>
              )}
            </>
          )}
          <div ref={threadEndRef} />
        </div>

        {chatError && (
          <div className="mx-4 mb-2 rounded-lg border border-rose-200 bg-rose-50 px-3 py-2 text-xs text-rose-700">
            {chatError}
          </div>
        )}

        <form
          onSubmit={handleFormSubmit}
          className="p-3 border-t border-slate-200 flex items-end gap-2 bg-white"
        >
          <textarea
            rows={2}
            value={question}
            onChange={(e) => setQuestion(e.target.value)}
            onKeyDown={handleKeyDown}
            disabled={!selectedKbId || isStreaming}
            placeholder={
              selectedKbId
                ? "Ask a question about the selected knowledge base..."
                : "Create a knowledge base and upload documents first..."
            }
            className="flex-1 resize-none rounded-lg border border-slate-300 px-3 py-2 text-sm focus:border-blue-500 focus:outline-none disabled:bg-slate-50"
          />
          <button
            type="submit"
            disabled={!selectedKbId || !question.trim() || isStreaming}
            className="inline-flex items-center gap-1.5 rounded-lg bg-blue-600 px-4 py-2.5 text-sm font-medium text-white hover:bg-blue-700 disabled:opacity-50"
          >
            {isStreaming ? (
              <Loader2 className="h-4 w-4 animate-spin" />
            ) : (
              <Send className="h-4 w-4" />
            )}
            Send
          </button>
        </form>
      </section>
    </div>
  );
}
