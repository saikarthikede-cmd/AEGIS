import { useCallback, useEffect, useState } from "react";
import { ApiError, apiRequest } from "../services/api";
import type { Workspace, WorkspaceInput, WorkspaceList } from "../types/api";

interface WorkspaceState {
  workspaces: Workspace[];
  loading: boolean;
  error: string | null;
}

export function useWorkspaces() {
  const [state, setState] = useState<WorkspaceState>({
    workspaces: [],
    loading: true,
    error: null,
  });

  const load = useCallback(async () => {
    setState((current) => ({ ...current, loading: true, error: null }));
    try {
      const data = await apiRequest<WorkspaceList>("/workspaces");
      setState({ workspaces: data.items, loading: false, error: null });
    } catch (error) {
      setState({
        workspaces: [],
        loading: false,
        error: error instanceof ApiError ? error.message : "Failed to load workspaces.",
      });
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  const create = useCallback(async (input: WorkspaceInput) => {
    const created = await apiRequest<Workspace>("/workspaces", {
      method: "POST",
      body: JSON.stringify(input),
    });
    setState((current) => ({ ...current, workspaces: [created, ...current.workspaces] }));
    return created;
  }, []);

  const remove = useCallback(async (id: string) => {
    await apiRequest<void>(`/workspaces/${id}`, { method: "DELETE" });
    setState((current) => ({
      ...current,
      workspaces: current.workspaces.filter((workspace) => workspace.id !== id),
    }));
  }, []);

  const rename = useCallback(async (id: string, name: string) => {
    const updated = await apiRequest<Workspace>(`/workspaces/${id}`, {
      method: "PATCH",
      body: JSON.stringify({ name }),
    });
    setState((current) => ({
      ...current,
      workspaces: current.workspaces.map((workspace) =>
        workspace.id === id ? updated : workspace,
      ),
    }));
    return updated;
  }, []);

  const update = useCallback(async (id: string, changes: Partial<WorkspaceInput>) => {
    const updated = await apiRequest<Workspace>(`/workspaces/${id}`, {
      method: "PATCH",
      body: JSON.stringify(changes),
    });
    setState((current) => ({
      ...current,
      workspaces: current.workspaces.map((workspace) =>
        workspace.id === id ? updated : workspace,
      ),
    }));
    return updated;
  }, []);

  return { ...state, reload: load, create, remove, rename, update };
}
