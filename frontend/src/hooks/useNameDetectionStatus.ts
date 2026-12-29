import { useEffect, useState } from "react";

import { getNameDetectionStatus } from "../services/privacyStatus";
import type { NameDetectionStatus } from "../services/privacyStatus";

/**
 * Poll the backend's safe name-detection status. Returns ``null`` until the first
 * response. Loading is retried until it settles (ready/unavailable/disabled), so
 * the "Preparing name detection" message disappears once the model is warm.
 */
export function useNameDetectionStatus(): NameDetectionStatus | null {
  const [status, setStatus] = useState<NameDetectionStatus | null>(null);

  useEffect(() => {
    let cancelled = false;
    let timer: number | undefined;

    async function poll() {
      try {
        const next = await getNameDetectionStatus();
        if (cancelled) return;
        setStatus(next);
        if (next.status === "loading") {
          timer = window.setTimeout(poll, 2_000);
        }
      } catch {
        // Leave the previous value; the next navigation will retry.
      }
    }

    void poll();
    return () => {
      cancelled = true;
      if (timer) window.clearTimeout(timer);
    };
  }, []);

  return status;
}
