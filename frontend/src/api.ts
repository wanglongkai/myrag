import axios from "axios";
import type {
  ChatMessage,
  ChatRequest,
  ChatSession,
  ChatSessionDetail,
  Citation,
  KnowledgeBase,
  KnowledgeBasePayload,
  KnowledgeDocument,
  RetrievalResult,
} from "./types";

const API_BASE = import.meta.env.VITE_API_BASE_URL || "/api";
const http = axios.create({ baseURL: API_BASE });

http.interceptors.response.use(
  (response) => response,
  (error) => {
    const detail = error.response?.data?.detail;
    const message =
      typeof detail === "string" ? detail : error.message || "请求失败";
    return Promise.reject(new Error(message));
  },
);

export const knowledgeBaseApi = {
  list: async () => (await http.get<KnowledgeBase[]>("/knowledge-bases")).data,
  get: async (id: string) =>
    (await http.get<KnowledgeBase>(`/knowledge-bases/${id}`)).data,
  create: async (payload: KnowledgeBasePayload) =>
    (await http.post<KnowledgeBase>("/knowledge-bases", payload)).data,
  update: async (id: string, payload: KnowledgeBasePayload) =>
    (await http.put<KnowledgeBase>(`/knowledge-bases/${id}`, payload)).data,
  remove: async (id: string) => http.delete(`/knowledge-bases/${id}`),
};

export const documentApi = {
  list: async (knowledgeBaseId: string) =>
    (
      await http.get<KnowledgeDocument[]>(
        `/knowledge-bases/${knowledgeBaseId}/documents`,
      )
    ).data,
  upload: async (knowledgeBaseId: string, file: File) => {
    const data = new FormData();
    data.append("file", file);
    return (
      await http.post<KnowledgeDocument>(
        `/knowledge-bases/${knowledgeBaseId}/documents`,
        data,
      )
    ).data;
  },
  reindex: async (id: string) =>
    (await http.post<KnowledgeDocument>(`/documents/${id}/reindex`)).data,
  remove: async (id: string) => http.delete(`/documents/${id}`),
};

export const chatApi = {
  listSessions: async () =>
    (await http.get<ChatSession[]>("/chat/sessions")).data,
  createSession: async (knowledgeBaseIds: string[]) =>
    (
      await http.post<ChatSession>("/chat/sessions", {
        knowledge_base_ids: knowledgeBaseIds,
      })
    ).data,
  getSession: async (id: string) =>
    (await http.get<ChatSessionDetail>(`/chat/sessions/${id}`)).data,
  rename: async (id: string, title: string) =>
    (await http.patch<ChatSession>(`/chat/sessions/${id}`, { title })).data,
  remove: async (id: string) => http.delete(`/chat/sessions/${id}`),
};

interface StreamHandlers {
  onRetrieval: (result: RetrievalResult) => void;
  onToken: (token: string) => void;
  onDone: (messageId: string) => void;
  onError: (detail: string) => void;
}

type StreamEvent =
  | ({ type: "retrieval" } & RetrievalResult)
  | { type: "token"; content: string }
  | { type: "done"; message_id: string }
  | { type: "error"; detail: string };

export async function streamChat(
  sessionId: string,
  payload: ChatRequest,
  handlers: StreamHandlers,
  signal?: AbortSignal,
): Promise<void> {
  const response = await fetch(
    `${API_BASE}/chat/sessions/${sessionId}/stream`,
    {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
      signal,
    },
  );
  if (!response.ok) {
    const body = await response.json().catch(() => null);
    throw new Error(body?.detail || `请求失败（${response.status}）`);
  }
  if (!response.body) throw new Error("浏览器不支持流式响应");

  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  const consume = (rawEvent: string) => {
    const data = rawEvent
      .split("\n")
      .filter((line) => line.startsWith("data:"))
      .map((line) => line.slice(5).trimStart())
      .join("\n");
    if (!data) return;
    const event = JSON.parse(data) as StreamEvent;
    if (event.type === "retrieval") handlers.onRetrieval(event);
    if (event.type === "token") handlers.onToken(event.content);
    if (event.type === "done") handlers.onDone(event.message_id);
    if (event.type === "error") handlers.onError(event.detail);
  };

  while (true) {
    const { value, done } = await reader.read();
    buffer += decoder.decode(value, { stream: !done });
    while (buffer.includes("\n\n")) {
      const index = buffer.indexOf("\n\n");
      const rawEvent = buffer.slice(0, index);
      buffer = buffer.slice(index + 2);
      consume(rawEvent);
    }
    if (done) break;
  }
  if (buffer.trim()) consume(buffer);
}

export function messageFromError(error: unknown): string {
  return error instanceof Error ? error.message : "操作失败";
}

export type { ChatMessage, Citation };
