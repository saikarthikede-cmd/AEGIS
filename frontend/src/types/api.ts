export type OperatingMode = "strict_local" | "controlled_external";

export interface HealthChecks {
  database: "ok" | "failed";
  keyring: "ok" | "failed";
}

export interface Health {
  status: "ok" | "degraded";
  service: string;
  version: string;
  operating_mode: OperatingMode;
  uptime_seconds: number;
  checks: HealthChecks;
}

export interface Workspace {
  id: string;
  name: string;
  description: string | null;
  mode: OperatingMode;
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
}

export interface ApiErrorBody {
  error: {
    code: string;
    message: string;
    details?: Record<string, unknown>;
  };
}
