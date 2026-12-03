import { useState } from "react";
import { Badge, Card, EmptyState, ErrorBanner, PageHeader, Spinner } from "../components/ui";
import { Icon } from "../components/Icon";
import { ConfirmDialog } from "../components/ConfirmDialog";
import { useWorkspaces } from "../hooks/useWorkspaces";
import { formatDate, modeLabel } from "../lib/format";
import type { Workspace } from "../types/api";

export function WorkspacesPage() {
  const { workspaces, loading, error, create, remove, rename, reload } = useWorkspaces();
  const [showForm, setShowForm] = useState(false);
  const [name, setName] = useState("");
  const [description, setDescription] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [formError, setFormError] = useState<string | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);
  const [deleteTarget, setDeleteTarget] = useState<Workspace | null>(null);
  const [editingId, setEditingId] = useState<string | null>(null);
  const [editName, setEditName] = useState("");

  async function handleCreate(event: React.FormEvent) {
    event.preventDefault();
    setSubmitting(true);
    setFormError(null);
    try {
      await create({ name, description: description || null });
      setName("");
      setDescription("");
      setShowForm(false);
    } catch (cause) {
      setFormError(cause instanceof Error ? cause.message : "Could not create workspace.");
    } finally {
      setSubmitting(false);
    }
  }

  async function handleDelete() {
    if (!deleteTarget) return;
    setActionError(null);
    try {
      await remove(deleteTarget.id);
    } catch (cause) {
      setActionError(cause instanceof Error ? cause.message : "Could not delete workspace.");
    } finally {
      setDeleteTarget(null);
    }
  }

  async function handleRename(workspace: Workspace) {
    const next = editName.trim();
    if (!next || next === workspace.name) {
      setEditingId(null);
      return;
    }
    setActionError(null);
    try {
      await rename(workspace.id, next);
      setEditingId(null);
    } catch (cause) {
      setActionError(cause instanceof Error ? cause.message : "Could not rename workspace.");
    }
  }

  return (
    <div>
      <PageHeader
        title="Workspaces"
        subtitle="Isolated namespaces for documents, indexes, disclosure records and policies."
        actions={
          <button
            onClick={() => setShowForm((value) => !value)}
            className="flex items-center gap-2 rounded-lg bg-accent-500 px-3 py-1.5 text-sm font-medium text-surface-950 hover:bg-accent-400"
          >
            <Icon name="plus" size={15} />
            New workspace
          </button>
        }
      />

      <div className="space-y-4">
        {error ? <ErrorBanner message={error} onRetry={reload} /> : null}
        {actionError ? <ErrorBanner message={actionError} /> : null}

        {showForm ? (
          <Card className="p-4">
            <form onSubmit={handleCreate} className="space-y-3">
              <div className="grid gap-3 md:grid-cols-2">
                <label className="block">
                  <span className="mb-1 block text-xs font-medium text-slate-400">Name</span>
                  <input
                    autoFocus
                    value={name}
                    onChange={(event) => setName(event.target.value)}
                    maxLength={120}
                    required
                    placeholder="e.g. Payments Platform Review"
                    className="w-full rounded-lg border border-edge bg-surface-950 px-3 py-2 text-sm text-slate-200 outline-none placeholder:text-slate-600 focus:border-accent-500/60"
                  />
                </label>
                <label className="block">
                  <span className="mb-1 block text-xs font-medium text-slate-400">
                    Description <span className="text-slate-600">(optional)</span>
                  </span>
                  <input
                    value={description}
                    onChange={(event) => setDescription(event.target.value)}
                    maxLength={2000}
                    placeholder="Scope and sensitivity notes"
                    className="w-full rounded-lg border border-edge bg-surface-950 px-3 py-2 text-sm text-slate-200 outline-none placeholder:text-slate-600 focus:border-accent-500/60"
                  />
                </label>
              </div>
              {formError ? <p className="text-xs text-danger-400">{formError}</p> : null}
              <div className="flex justify-end gap-2">
                <button
                  type="button"
                  onClick={() => setShowForm(false)}
                  className="rounded-lg border border-edge px-3 py-1.5 text-sm text-slate-300 hover:bg-surface-800"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={submitting || !name.trim()}
                  className="rounded-lg bg-accent-500 px-3 py-1.5 text-sm font-medium text-surface-950 hover:bg-accent-400 disabled:cursor-not-allowed disabled:opacity-50"
                >
                  {submitting ? "Creating…" : "Create workspace"}
                </button>
              </div>
            </form>
          </Card>
        ) : null}

        {loading ? (
          <Card className="p-6">
            <Spinner label="Loading workspaces…" />
          </Card>
        ) : workspaces.length === 0 ? (
          <EmptyState
            title="No workspaces"
            description="A workspace keeps its own encrypted blobs, indexes and disclosure history. Create one to begin."
          />
        ) : (
          <div className="grid grid-cols-1 gap-4 lg:grid-cols-2 2xl:grid-cols-3">
            {workspaces.map((workspace) => (
              <Card key={workspace.id} className="flex flex-col p-4">
                <div className="flex items-start justify-between gap-3">
                  <div className="min-w-0 flex-1">
                    {editingId === workspace.id ? (
                      <div className="flex items-center gap-2">
                        <input
                          autoFocus
                          value={editName}
                          onChange={(event) => setEditName(event.target.value)}
                          onKeyDown={(event) => {
                            if (event.key === "Enter") void handleRename(workspace);
                            if (event.key === "Escape") setEditingId(null);
                          }}
                          className="w-full rounded border border-edge bg-surface-950 px-2 py-1 text-sm text-slate-200 outline-none focus:border-accent-500/60"
                        />
                        <button
                          onClick={() => void handleRename(workspace)}
                          className="rounded bg-accent-500 px-2 py-1 text-xs font-medium text-surface-950"
                        >
                          Save
                        </button>
                      </div>
                    ) : (
                      <button
                        className="truncate text-left text-sm font-medium text-slate-100 hover:text-accent-400"
                        title="Rename"
                        onClick={() => {
                          setEditingId(workspace.id);
                          setEditName(workspace.name);
                        }}
                      >
                        {workspace.name}
                      </button>
                    )}
                    <p className="mt-1 line-clamp-2 min-h-[2rem] text-xs text-slate-500">
                      {workspace.description || "No description"}
                    </p>
                  </div>
                  <Badge tone={workspace.mode === "strict_local" ? "accent" : "warn"}>
                    {modeLabel(workspace.mode)}
                  </Badge>
                </div>

                <div className="mt-3 flex items-center justify-between border-t border-edge pt-3">
                  <span className="text-[11px] text-slate-600">
                    Created {formatDate(workspace.created_at)}
                  </span>
                  <button
                    onClick={() => setDeleteTarget(workspace)}
                    className="flex items-center gap-1.5 rounded px-2 py-1 text-[11px] text-slate-500 hover:bg-danger-400/10 hover:text-danger-400"
                  >
                    <Icon name="trash" size={13} />
                    Delete
                  </button>
                </div>
              </Card>
            ))}
          </div>
        )}
      </div>

      <ConfirmDialog
        open={Boolean(deleteTarget)}
        title={`Delete “${deleteTarget?.name ?? ""}”?`}
        description="Encrypted blobs for this workspace are destroyed immediately. Metadata is retained for audit continuity. This cannot be undone."
        confirmLabel="Delete workspace"
        destructive
        onConfirm={() => void handleDelete()}
        onCancel={() => setDeleteTarget(null)}
      />
    </div>
  );
}
