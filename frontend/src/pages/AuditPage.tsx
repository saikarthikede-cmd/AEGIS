import { useCallback, useEffect, useState } from "react";
import { Badge, Card, EmptyState, ErrorBanner, PageHeader, Spinner } from "../components/ui";
import { Icon } from "../components/Icon";
import { listAuditEvents, verifyAuditChain } from "../services/audit";
import type { AuditChainStatus, AuditEvent } from "../services/audit";
import { formatDateTime } from "../lib/format";

const inputClass =
  "w-full rounded-lg border border-edge bg-surface-950 px-3 py-2 text-sm text-slate-200 outline-none focus:border-accent-500/60";

const PAGE_SIZE = 50;

export function AuditPage() {
  const [events, setEvents] = useState<AuditEvent[]>([]);
  const [total, setTotal] = useState(0);
  const [offset, setOffset] = useState(0);
  const [eventType, setEventType] = useState("");
  const [chain, setChain] = useState<AuditChainStatus | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [expanded, setExpanded] = useState<number | null>(null);

  const load = useCallback(async (nextOffset: number) => {
    setLoading(true);
    setError(null);
    try {
      const [page, status] = await Promise.all([
        listAuditEvents({
          eventType: eventType || undefined,
          limit: PAGE_SIZE,
          offset: nextOffset,
        }),
        verifyAuditChain(),
      ]);
      setEvents(page.items);
      setTotal(page.total);
      setOffset(page.offset);
      setChain(status);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Could not load audit events.");
    } finally {
      setLoading(false);
    }
  }, [eventType]);

  useEffect(() => {
    void load(0);
  }, [load]);

  const page = Math.floor(offset / PAGE_SIZE) + 1;
  const pageCount = Math.max(1, Math.ceil(total / PAGE_SIZE));

  return (
    <div>
      <PageHeader
        title="Audit Center"
        subtitle="Metadata-only review of recorded events. Payloads contain identifiers and hashes, never raw confidential content."
        actions={
          <button
            onClick={() => void load(offset)}
            className="flex items-center gap-2 rounded-lg border border-edge px-3 py-1.5 text-sm text-slate-300 hover:bg-surface-800"
          >
            <Icon name="refresh" size={15} />
            Refresh
          </button>
        }
      />

      <div className="space-y-5">
        {error ? <ErrorBanner message={error} onRetry={() => void load(offset)} /> : null}

        <Card className="p-4">
          <div className="flex flex-wrap items-center justify-between gap-4">
            <div>
              <h2 className="text-sm font-semibold text-slate-200">Hash-chain integrity</h2>
              <p className="mt-1 text-xs text-slate-500">
                {chain ? `${chain.event_count} recorded events` : "Checking…"}
              </p>
            </div>
            {chain ? (
              <Badge tone={chain.ok ? "accent" : "danger"}>
                {chain.ok
                  ? "Chain verified"
                  : `Tamper detected at seq ${chain.first_bad_seq ?? "?"}`}
              </Badge>
            ) : null}
          </div>
          <p className="mt-3 border-t border-edge pt-3 text-[11px] text-slate-500">
            The chain detects edits within the database; it does not anchor against a remote
            authority, so a full-database rollback by an administrator is out of scope.
          </p>
        </Card>

        <Card className="p-4">
          <label className="block max-w-xs text-xs text-slate-400">
            Filter by event type
            <input
              value={eventType}
              onChange={(event) => setEventType(event.target.value)}
              placeholder="e.g. document.uploaded"
              className={`${inputClass} mt-1`}
            />
          </label>
        </Card>

        {loading ? (
          <Spinner label="Loading audit events…" />
        ) : events.length === 0 ? (
          <EmptyState
            title="No audit events"
            description="Events are recorded as workspaces, documents, privacy scans and approvals occur."
          />
        ) : (
          <Card>
            <div className="overflow-x-auto">
              <table className="w-full text-left text-sm">
                <thead className="border-b border-edge text-[11px] uppercase tracking-wide text-slate-500">
                  <tr>
                    <th className="px-4 py-3 font-medium">Seq</th>
                    <th className="px-4 py-3 font-medium">When</th>
                    <th className="px-4 py-3 font-medium">Event</th>
                    <th className="px-4 py-3 font-medium">Actor</th>
                    <th className="px-4 py-3 font-medium">Workspace</th>
                    <th className="px-4 py-3 text-right font-medium">Payload</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-edge">
                  {events.map((event) => (
                    <tr key={event.id} className="align-top">
                      <td className="px-4 py-3 font-mono text-xs text-slate-500">{event.seq}</td>
                      <td className="px-4 py-3 text-xs text-slate-400">
                        {formatDateTime(event.occurred_at)}
                      </td>
                      <td className="px-4 py-3 font-mono text-xs text-slate-200">
                        {event.event_type}
                      </td>
                      <td className="px-4 py-3 text-xs text-slate-400">{event.actor}</td>
                      <td className="px-4 py-3 font-mono text-[11px] text-slate-600">
                        {event.workspace_id ? `${event.workspace_id.slice(0, 8)}…` : "—"}
                      </td>
                      <td className="px-4 py-3 text-right">
                        <button
                          onClick={() =>
                            setExpanded(expanded === event.seq ? null : event.seq)
                          }
                          className="rounded border border-edge px-2 py-1 text-xs text-slate-300 hover:bg-surface-800"
                        >
                          {expanded === event.seq ? "Hide" : "View"}
                        </button>
                        {expanded === event.seq ? (
                          <pre className="mt-2 max-h-60 overflow-auto whitespace-pre-wrap break-words rounded-lg border border-edge bg-surface-950 p-3 text-left font-mono text-[11px] text-slate-300">
                            {JSON.stringify(event.payload, null, 2)}
                          </pre>
                        ) : null}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <div className="flex items-center justify-between border-t border-edge px-4 py-3">
              <span className="text-xs text-slate-500">
                Page {page} of {pageCount} · {total} events
              </span>
              <div className="flex gap-2">
                <button
                  disabled={offset === 0}
                  onClick={() => void load(Math.max(0, offset - PAGE_SIZE))}
                  className="rounded border border-edge px-2 py-1 text-xs text-slate-300 hover:bg-surface-800 disabled:opacity-40"
                >
                  Previous
                </button>
                <button
                  disabled={offset + PAGE_SIZE >= total}
                  onClick={() => void load(offset + PAGE_SIZE)}
                  className="rounded border border-edge px-2 py-1 text-xs text-slate-300 hover:bg-surface-800 disabled:opacity-40"
                >
                  Next
                </button>
              </div>
            </div>
          </Card>
        )}
      </div>
    </div>
  );
}
