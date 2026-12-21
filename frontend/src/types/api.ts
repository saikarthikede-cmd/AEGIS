export type OperatingMode = "strict_local" | "controlled_external";

export type WorkspaceClassification = "protected" | "internal" | "public";

export interface HealthChecks {
  database: "ok" | "failed";
  keyring: "ok" | "failed";
}

export interface Health {
  status: "ok" | "degraded";
  service: string;
  version: string;
  commit: string;
  operating_mode: OperatingMode;
  uptime_seconds: number;
  checks: HealthChecks;
}

export interface Workspace {
  id: string;
  name: string;
  description: string | null;
  mode: OperatingMode;
  classification: WorkspaceClassification;
  created_at: string;
  updated_at: string;
}

export interface WorkspaceList {
  items: Workspace[];
  total: number;
}

export interface WorkspaceInput {
  name: string;
  description?: string | null;
  mode?: OperatingMode;
  classification?: WorkspaceClassification;
}

export interface ApiErrorBody {
  error: {
    code: string;
    message: string;
    details?: Record<string, unknown>;
  };
}

export type DocumentStatus = "uploaded" | "parsing" | "parsed" | "failed";

export interface DocumentSummary {
  id: string;
  workspace_id: string;
  original_filename: string;
  media_type: string;
  size_bytes: number;
  sha256: string;
  status: DocumentStatus;
  page_count: number | null;
  chunk_count: number | null;
  error_code: string | null;
  created_at: string;
  updated_at: string;
}

export interface DocumentList {
  items: DocumentSummary[];
  total: number;
}

export interface ExtractedContent {
  format_version: number;
  text: string;
  page_count: number | null;
  provenance: Array<Record<string, string | number>>;
}

export interface Chunk {
  chunk_id: string;
  ordinal: number;
  text: string;
  char_start: number;
  char_end: number;
  page_start: number | null;
  page_end: number | null;
  heading_path: string[];
  kind: string;
  token_estimate: number;
}

export interface ChunkList {
  document_id: string;
  chunk_count: number;
  items: Chunk[];
  total: number;
}

export interface ModelStatus {
  available: boolean;
  model_name: string;
  dimension: number;
}

export interface IndexBuild {
  workspace_id: string;
  chunk_count: number;
  generation: string;
}

export interface SearchHit {
  workspace_id: string;
  document_id: string;
  chunk_id: string;
  score: number;
  text: string;
  char_start: number;
  char_end: number;
  page_start: number | null;
  page_end: number | null;
  heading_path: string[];
  original_filename: string;
}

export interface SearchResponse {
  query: string;
  hits: SearchHit[];
}

export interface ContextResponse {
  query: string;
  text: string;
  estimated_tokens: number;
  source_refs: Array<Record<string, string | number>>;
  included_chunk_ids: string[];
  excluded_chunk_ids: string[];
}

export interface PrivacyFinding {
  category: string;
  start: number;
  end: number;
  detector: string;
  confidence: number;
  line: number;
  action?: string | null;
}

export interface PrivacyReport {
  document_id: string;
  finding_count: number;
  by_category: Record<string, number>;
  findings: PrivacyFinding[];
  has_secrets: boolean;
}

export interface SanitizedContent {
  document_id: string;
  text: string;
  redacted_count: number;
  tokenized_count: number;
  replacements: Array<Record<string, string | number>>;
}
