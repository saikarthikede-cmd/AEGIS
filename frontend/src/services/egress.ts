import { isTauri, invoke } from "@tauri-apps/api/core";
import { apiRequest } from "./api";

export interface EgressStatus {
  enabled: boolean;
  user_controlled: boolean;
}

export function getEgressStatus(): Promise<EgressStatus> {
  return apiRequest<EgressStatus>("/egress");
}

/**
 * Turn external sending on. The backend issues a single-use challenge, the
 * desktop shell shows a native confirmation and signs it, and the backend
 * verifies the signature before persisting the choice. Requires the desktop app.
 */
export async function enableEgress(): Promise<EgressStatus> {
  if (!isTauri()) throw new Error("Changing sending requires the AEGIS desktop application.");
  const challenge = await apiRequest<{ challenge_b64: string }>("/egress/challenge", {
    method: "POST",
  });
  const signature = await invoke<string>("sign_egress_challenge", {
    challengeB64: challenge.challenge_b64,
  });
  return apiRequest<EgressStatus>("/egress/enable", {
    method: "POST",
    body: JSON.stringify({ signature_b64: signature }),
  });
}

/** Turn external sending off. Immediate; no confirmation needed. */
export function disableEgress(): Promise<EgressStatus> {
  return apiRequest<EgressStatus>("/egress/disable", { method: "POST" });
}
