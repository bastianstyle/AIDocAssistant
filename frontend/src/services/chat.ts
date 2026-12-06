import { AUTH_TOKEN_KEY, apiClient } from "@/services/api";
import type {
  ChatMessage,
  ChatRequest,
  ChatResponse,
  Conversation,
} from "@/types/chat";

const apiBaseUrl =
  import.meta.env.VITE_API_BASE_URL || "http://localhost:8000";

export async function fetchConversations(): Promise<Conversation[]> {
  const { data } = await apiClient.get<Conversation[]>("/conversations");
  return data;
}

export async function fetchConversationMessages(
  conversationId: string
): Promise<ChatMessage[]> {
  const { data } = await apiClient.get<ChatMessage[]>(
    `/conversations/${conversationId}/messages`
  );
  return data;
}

export async function deleteConversation(conversationId: string): Promise<void> {
  await apiClient.delete(`/conversations/${conversationId}`);
}

export async function sendChatMessage(
  payload: ChatRequest
): Promise<ChatResponse> {
  const { data } = await apiClient.post<ChatResponse>("/chat", payload, {
    timeout: 60000,
  });
  return data;
}

export interface StreamHandlers {
  onMeta?: (conversationId: string) => void;
  onDelta: (token: string) => void;
  onDone: (result: ChatResponse) => void;
  onError: (message: string) => void;
}

export async function streamChatMessage(
  payload: ChatRequest,
  handlers: StreamHandlers
): Promise<void> {
  const token = localStorage.getItem(AUTH_TOKEN_KEY);
  const response = await fetch(`${apiBaseUrl}/api/v1/chat/stream`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
    },
    body: JSON.stringify(payload),
  });

  if (!response.ok) {
    let detail = `Request failed (${response.status})`;
    try {
      const errJson = (await response.json()) as { detail?: string };
      if (errJson.detail) detail = errJson.detail;
    } catch {
      // keep generic detail
    }
    throw new Error(detail);
  }

  if (!response.body) {
    throw new Error("Streaming response body is unavailable.");
  }

  const reader = response.body.getReader();
  const decoder = new TextDecoder("utf-8");
  let buffer = "";

  while (true) {
    const { done, value } = await reader.read();
    if (done) break;

    buffer += decoder.decode(value, { stream: true });
    const frames = buffer.split("\n\n");
    buffer = frames.pop() ?? "";

    for (const frame of frames) {
      let eventName = "";
      let dataRaw = "";
      for (const line of frame.split("\n")) {
        if (line.startsWith("event:")) {
          eventName = line.slice(6).trim();
        } else if (line.startsWith("data:")) {
          dataRaw += line.slice(5).trim();
        }
      }
      if (!eventName || !dataRaw) continue;

      const parsed = JSON.parse(dataRaw) as Record<string, unknown>;
      if (eventName === "meta" && typeof parsed.conversation_id === "string") {
        handlers.onMeta?.(parsed.conversation_id);
      } else if (eventName === "delta" && typeof parsed.content === "string") {
        handlers.onDelta(parsed.content);
      } else if (eventName === "done") {
        handlers.onDone(parsed as unknown as ChatResponse);
      } else if (eventName === "error") {
        handlers.onError(
          typeof parsed.detail === "string"
            ? parsed.detail
            : "Streaming error occurred."
        );
      }
    }
  }
}
