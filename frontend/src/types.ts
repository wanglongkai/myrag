export interface KnowledgeBase {
  id: string;
  name: string;
  description: string;
  chunk_size: number;
  chunk_overlap: number;
  embedding_model: string;
  document_count: number;
  created_at: string;
  updated_at: string;
}

export interface KnowledgeBasePayload {
  name: string;
  description: string;
  chunk_size: number;
  chunk_overlap: number;
}

export type DocumentStatus = "pending" | "processing" | "indexed" | "failed";

export interface KnowledgeDocument {
  id: string;
  knowledge_base_id: string;
  filename: string;
  content_type: string;
  size: number;
  status: DocumentStatus;
  error_message: string;
  chunk_count: number;
  created_at: string;
  updated_at: string;
}

export interface Citation {
  vector_id: string;
  knowledge_base_id: string;
  document_id: string;
  document_name: string;
  chunk_index: number;
  content: string;
  score: number;
  vector_score: number;
}

export interface ChatSession {
  id: string;
  title: string;
  knowledge_base_ids: string[];
  created_at: string;
  updated_at: string;
}

export interface ChatMessage {
  id: string;
  session_id: string;
  role: "user" | "assistant";
  content: string;
  citations: Citation[];
  created_at: string;
}

export interface ChatSessionDetail extends ChatSession {
  messages: ChatMessage[];
}

export interface ChatRequest {
  query: string;
  knowledge_base_ids: string[];
  top_k: number;
  candidate_k: number;
  score_threshold: number;
  use_rerank: boolean;
}

export interface RetrievalResult {
  rewritten_query: string;
  rerank_used: boolean;
  citations: Citation[];
}
