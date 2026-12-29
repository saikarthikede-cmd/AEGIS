import { Link } from "react-router-dom";

import { Badge, Spinner } from "./ui";
import { highlightReview } from "../lib/highlightReview";
import type { ReviewSession } from "../hooks/useReviewSession";

/**
 * One review panel shared by the Ask page and the Approval Center, so both always
 * offer the same D6/D7 actions: a readable message with labelled highlights, "Also
 * hide this", "Always hide this (add to Company words)", "Show it for this send",
 * "Check what this was" (never for secrets), a collapsed exact-bytes view, and the
 * restored/masked answer switch with copy.
 */
export function ReviewPanel({
  session,
  canSend,
  onReject,
  sendDisabledReason,
  answerTitle = "Answer (untrusted)",
}: {
  session: ReviewSession;
  canSend: boolean;
  onReject?: () => void;
  sendDisabledReason?: string;
  answerTitle?: string;
}) {
  const {
    preview,
    stage,
    result,
    busy,
    selectedText,
    unmaskIds,
    revealed,
    alwaysHide,
    showExactBytes,
    resultShowMasked,
    setSelectedText,
    setAlwaysHide,
    setShowExactBytes,
    setResultShowMasked,
  } = session;

  if (!preview) return null;

  return (
    <div className="mt-4 space-y-3">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <p className="font-mono text-[11px] text-slate-500">SHA-256: {preview.payload_hash}</p>
        <Badge tone={preview.policy.allowed ? "accent" : "danger"}>
          {preview.policy.decision}: {preview.policy.reason}
        </Badge>
      </div>
      {session.unmatchedMasks.length ? (
        <p role="status" className="rounded border border-warn-400/30 bg-warn-400/10 px-3 py-2 text-xs text-warn-200">
          Not found in the question or sources (nothing hidden): {session.unmatchedMasks.join(", ")}
        </p>
      ) : null}
      <div className="grid gap-2 text-xs text-slate-400 sm:grid-cols-2">
        <p>Provider/model: {preview.provider} / {preview.model}</p>
        <p>Agent/task: {preview.agent} / {preview.task}</p>
        <p>Policy version: {preview.policy.policy_version}</p>
        <p>Approval expires: {preview.expires_at ?? "not approvable"}</p>
      </div>

      <section className="space-y-3" aria-label="Readable message review">
        <div>
          <h3 className="text-xs font-semibold text-slate-300">System message</h3>
          <pre className="mt-1 whitespace-pre-wrap break-words rounded-lg border border-edge bg-surface-950 p-3 text-xs text-slate-200">
            {preview.review?.system_message ?? ""}
          </pre>
        </div>
        <div>
          <h3 className="text-xs font-semibold text-slate-300">User message (masked)</h3>
          <pre
            onMouseUp={() => setSelectedText(window.getSelection()?.toString() ?? "")}
            className="mt-1 whitespace-pre-wrap break-words rounded-lg border border-edge bg-surface-950 p-3 text-xs text-slate-200 selection:bg-accent-500/40"
          >
            {highlightReview(preview.review?.user_message ?? "", preview.items ?? [])}
          </pre>
          <p className="mt-1 text-[11px] text-slate-500">
            Select text to add another mask. Highlights show category labels only; raw values are
            not included in item metadata.
          </p>
        </div>
      </section>

      {selectedText ? (
        <div className="rounded-lg border border-edge p-3">
          <p className="text-xs text-slate-300">
            Selected text: <span className="font-mono">{selectedText.slice(0, 200)}</span>
          </p>
          <label className="mt-2 flex items-center gap-2 text-xs text-slate-400">
            <input
              type="checkbox"
              checked={alwaysHide}
              onChange={(event) => setAlwaysHide(event.target.checked)}
            />
            Always hide this (add to Company words)
          </label>
          <button
            disabled={busy}
            onClick={() => void session.hideSelected(selectedText, alwaysHide)}
            className="mt-2 rounded-lg border border-edge px-3 py-1.5 text-xs text-slate-200 disabled:opacity-50"
          >
            Also hide this
          </button>
        </div>
      ) : null}

      {preview.items?.length ? (
        <div className="rounded-lg border border-edge p-3">
          <h3 className="text-xs font-semibold text-slate-300">Detected items</h3>
          <ul className="mt-2 space-y-2">
            {preview.items.map((item) => (
              <li key={item.id} className="flex flex-wrap items-center justify-between gap-2 text-xs">
                <span className="text-slate-300">
                  {item.label} · {item.category} · {item.action}
                  {item.count > 1 ? ` ×${item.count}` : ""}
                </span>
                <span className="flex items-center gap-3">
                  {item.can_unmask ? (
                    <>
                      <label className="flex items-center gap-1 text-slate-400">
                        <input
                          type="checkbox"
                          checked={unmaskIds.includes(item.id)}
                          disabled={busy || stage !== "pending"}
                          onChange={(event) => void session.setItemUnmasked(item.id, event.target.checked)}
                        />
                        Show it for this send
                      </label>
                      <button
                        type="button"
                        onClick={() => void session.revealItem(item.id)}
                        className="text-accent-300 hover:underline"
                      >
                        Check what this was
                      </button>
                      {revealed[item.id] ? (
                        <span role="status" className="font-mono text-warn-300">
                          {revealed[item.id]}
                        </span>
                      ) : null}
                    </>
                  ) : (
                    <span className="text-slate-500">Secrets can never be shown</span>
                  )}
                </span>
              </li>
            ))}
          </ul>
        </div>
      ) : null}

      <details
        className="rounded-lg border border-edge"
        open={showExactBytes}
        onToggle={(event) => setShowExactBytes((event.currentTarget as HTMLDetailsElement).open)}
      >
        <summary className="cursor-pointer px-3 py-2 text-xs text-slate-400">
          Exact bytes (source of SHA-256)
        </summary>
        <pre className="max-h-[28rem] overflow-auto whitespace-pre-wrap break-words border-t border-edge bg-surface-950 p-4 font-mono text-xs text-slate-200">
          {preview.payload}
        </pre>
      </details>

      {preview.source_refs?.length ? (
        <ul className="space-y-1 text-[11px] text-slate-500">
          {preview.source_refs.map((source, index) => (
            <li key={`${String(source.chunk_id)}-${index}`}>
              {String(source.filename)} · {String(source.chunk_id)} · chars{" "}
              {String(source.char_start)}–{String(source.char_end)}
            </li>
          ))}
        </ul>
      ) : null}

      {stage === "sending" ? <Spinner label="Sending approved request… Do not close AEGIS." /> : null}

      <div className="flex flex-wrap gap-2 border-t border-edge pt-3">
        <button
          disabled={busy || stage !== "pending" || !preview.approval_required || !preview.approval_id || !preview.challenge_b64}
          onClick={() => void session.approve()}
          className="rounded-lg bg-accent-500 px-3 py-1.5 text-sm font-medium text-surface-950 disabled:cursor-not-allowed disabled:opacity-40"
        >
          Approve this exact payload
        </button>
        <button
          disabled={busy || stage !== "pending" || !preview.approval_id}
          onClick={() => (onReject ? onReject() : void session.reject())}
          className="rounded-lg border border-danger-400/40 px-3 py-1.5 text-sm text-danger-300 disabled:opacity-40"
        >
          Reject
        </button>
        <button
          disabled={busy || !canSend || stage !== "approved"}
          onClick={() => void session.execute()}
          title={canSend ? undefined : sendDisabledReason}
          className="rounded-lg border border-warn-400/40 px-3 py-1.5 text-sm text-warn-300 disabled:cursor-not-allowed disabled:opacity-40"
        >
          {stage === "sending" ? "Sending…" : "Send approved request"}
        </button>
      </div>
      {!canSend && sendDisabledReason ? (
        <p className="text-[11px] text-warn-300">{sendDisabledReason}</p>
      ) : null}

      {result ? (
        <div className="rounded-lg border border-edge bg-surface-950 p-4">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <h3 className="text-sm font-semibold text-slate-200">{answerTitle}</h3>
            <div className="flex items-center gap-3">
              <Badge tone={result.status === "suggested" ? "warn" : "danger"}>{result.status}</Badge>
              <Link to="/audit" className="text-xs font-medium text-accent-400 hover:underline">
                Open the audit entry
              </Link>
            </div>
          </div>
          <p className="mt-1 text-[11px] text-slate-500">
            Untrusted model output. Verify claims against local sources; nothing was executed.
          </p>
          {result.leak_categories.length || result.injection_signals.length ? (
            <div className="mt-3 rounded border border-danger-400/30 bg-danger-400/10 p-2 text-xs text-danger-300">
              Flags: {[...result.leak_categories, ...result.injection_signals].join(", ")}
            </div>
          ) : null}
          {result.restored_text ? (
            <div className="mt-2 flex flex-wrap items-center justify-between gap-2 text-xs text-slate-400">
              <span>
                Real values restored on this computer only · {result.restored_count ?? 0} restored ·{" "}
                {result.unresolved_count ?? 0} unresolved
              </span>
              <span className="flex items-center gap-3">
                <button
                  type="button"
                  onClick={() => setResultShowMasked(!resultShowMasked)}
                  className="text-accent-300 hover:underline"
                >
                  {resultShowMasked ? "Show restored values" : "Show masked version"}
                </button>
                <button
                  type="button"
                  onClick={() =>
                    void navigator.clipboard.writeText(
                      resultShowMasked ? result.text : result.restored_text ?? result.text,
                    )
                  }
                  className="text-slate-300 hover:underline"
                >
                  Copy
                </button>
              </span>
            </div>
          ) : null}
          <pre className="mt-3 max-h-96 overflow-auto whitespace-pre-wrap break-words text-xs text-slate-200">
            {result.restored_text && !resultShowMasked ? result.restored_text : result.text}
          </pre>
          <p className="mt-2 text-[11px] text-slate-500">
            Result {result.result_id} · payload {result.payload_hash}
          </p>
        </div>
      ) : null}
    </div>
  );
}
