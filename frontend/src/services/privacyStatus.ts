import { apiRequest } from "./api";

export interface NameDetectionStatus {
  status: "loading" | "ready" | "unavailable" | "disabled";
  message: string;
}

export function getNameDetectionStatus(): Promise<NameDetectionStatus> {
  return apiRequest<NameDetectionStatus>("/privacy/name-detection-status");
}
