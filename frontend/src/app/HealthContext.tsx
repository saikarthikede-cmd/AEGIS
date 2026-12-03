import { createContext, useCallback, useContext, useEffect, useState } from "react";
import type { ReactNode } from "react";
import { getHealth } from "../services/api";
import type { Health } from "../types/api";

interface HealthState {
  health: Health | null;
  loading: boolean;
  error: string | null;
  refresh: () => void;
}

const HealthContext = createContext<HealthState | null>(null);

export function HealthProvider({ children }: { children: ReactNode }) {
  const [health, setHealth] = useState<Health | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const refresh = useCallback(() => {
    setLoading(true);
    getHealth()
      .then((data) => {
        setHealth(data);
        setError(null);
      })
      .catch((cause: unknown) => {
        setHealth(null);
        setError(cause instanceof Error ? cause.message : "Backend unreachable");
      })
      .finally(() => setLoading(false));
  }, []);

  useEffect(() => {
    refresh();
    const timer = window.setInterval(refresh, 30_000);
    return () => window.clearInterval(timer);
  }, [refresh]);

  return (
    <HealthContext.Provider value={{ health, loading, error, refresh }}>
      {children}
    </HealthContext.Provider>
  );
}

export function useHealth(): HealthState {
  const context = useContext(HealthContext);
  if (!context) throw new Error("useHealth must be used inside HealthProvider");
  return context;
}
