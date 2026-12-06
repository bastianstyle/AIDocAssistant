export interface HealthResponse {
  status: "ok";
  service: string;
  version: string;
  environment: string;
  timestamp: string;
}

export interface DatabaseHealthResponse {
  status: "ok" | "degraded" | "unhealthy";
  database: "connected" | "disconnected";
  pgvector_enabled: boolean;
  latency_ms: number | null;
  detail: string;
  timestamp: string;
}

export type NavSection =
  | "dashboard"
  | "chat"
  | "documents"
  | "knowledge-bases"
  | "history"
  | "settings";
