import { useCallback, useEffect, useRef, useState } from "react";

import { ApiError, apiRequest } from "../services/api";
import {
  approveExactPreview,
  createApprovalPreview,
  executeApprovedPreview,
  rejectPreview,
  revealToken,
} from "../services/approvals";
import type { ApprovalPreview } from "../services/approvals";
import { getBrokeredResult } from "../services/history";
import type { BrokeredResult } from "../services/history";

/** The backend accepts at most 50 extra masks per preview request. */
export const MAX_EXTRA_MASKS = 50;
const MAX_UNMASK = 200;

export type ReviewStage = "pending" | "approved" | "sending" | "attempted";

export interface ReviewContext {
  workspaceId: string;
  query: string;
  task: string;
  agent: "architecture_analysis" | "security_analysis";
  provider: string;
  limit?: number;
  maxTokens?: number;
  completionTokens?: number;
}

export interface ReviewSession {
  preview: ApprovalPreview | null;
  stage: ReviewStage;
  result: BrokeredResult | null;
  error: string | null;
  errorCode: string | null;
  notice: string | null;
  unmatchedMasks: string[];
  busy: boolean;
  selectedText: string;
  extraMasks: string[];
  unmaskIds: string[];
  revealed: Record<string, string>;
  alwaysHide: boolean;
  showExactBytes: boolean;
  resultShowMasked: boolean;
  setSelectedText: (value: string) => void;
  setAlwaysHide: (value: boolean) => void;
  setShowExactBytes: (value: boolean) => void;
  setResultShowMasked: (value: boolean) => void;
  setError: (value: string | null) => void;
  setNotice: (value: string | null) => void;
  build: () => Promise<ApprovalPreview | null>;
  hideSelected: (term: string, alwaysHideThis: boolean) => Promise<void>;
  setItemUnmasked: (itemId: string, checked: boolean) => Promise<void>;
  revealItem: (itemId: string) => Promise<void>;
  approve: () => Promise<void>;
  execute: () => Promise<void>;
  reject: () => Promise<void>;
  /** Clear the preview/result/stage and unmask choices; keep the hidden-item list. */
  reset: () => void;
  /** Clear the hidden-item list (on question/document/workspace change) and say so. */
  clearMasks: (reason: string) => void;
}

/**
 * Shared review-session logic for the Ask page and the Approval Center.
 *
 * Both pages use this one hook so the two cannot drift apart again. It keeps the
 * hidden-item list (`extraMasks`) in state and sends the **full** list on every
 * preview request, so hiding a second item never re-reveals the first. A request
 * sequence guard means a slower, older response can never replace a newer one.
 */
export function useReviewSession(context: ReviewContext): ReviewSession {
  const [preview, setPreview] = useState<ApprovalPreview | null>(null);
  const [stage, setStage] = useState<ReviewStage>("pending");
  const [result, setResult] = useState<BrokeredResult | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [errorCode, setErrorCode] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [unmatchedMasks, setUnmatchedMasks] = useState<string[]>([]);
  const [busy, setBusy] = useState(false);
  const [selectedText, setSelectedText] = useState("");
  const [extraMasks, setExtraMasks] = useState<string[]>([]);
  const [unmaskIds, setUnmaskIds] = useState<string[]>([]);
  const [revealed, setRevealed] = useState<Record<string, string>>({});
  const [alwaysHide, setAlwaysHide] = useState(false);
  const [showExactBytes, setShowExactBytes] = useState(false);
  const [resultShowMasked, setResultShowMasked] = useState(false);

  // Monotonic request id: an older response must never replace a newer one.
  const requestSeq = useRef(0);
  const contextRef = useRef(context);
  const masksRef = useRef(extraMasks);
  const unmaskRef = useRef(unmaskIds);
  const previewRef = useRef(preview);

  // Keep the latest context available to the stable callbacks without reading
  // refs during render (which the React rules forbid). The mask/unmask/preview
  // refs are updated synchronously in the mutators below, so a quick second
  // action never reads a stale value.
  useEffect(() => {
    contextRef.current = context;
  }, [context]);

  const requestPreview = useCallback(
    async (masks: string[], unmask: string[]): Promise<ApprovalPreview | null> => {
      const ctx = contextRef.current;
      if (!ctx.workspaceId || !ctx.query.trim() || !ctx.task.trim()) return null;
      const seq = ++requestSeq.current;
      setBusy(true);
      setError(null);
      setErrorCode(null);
      setNotice(null);
      setResult(null);
      setRevealed({});
      setShowExactBytes(false);
      // The preview on screen is out of date from here on: never leave it approved.
      setStage("pending");
      try {
        const updated = await createApprovalPreview({
          workspace_id: ctx.workspaceId,
          query: ctx.query.trim(),
          provider: ctx.provider,
          agent: ctx.agent,
          task: ctx.task.trim(),
          limit: ctx.limit ?? 8,
          max_tokens: ctx.maxTokens ?? 2048,
          completion_tokens: ctx.completionTokens ?? 4096,
          extra_masks: masks,
          unmask,
        });
        if (seq !== requestSeq.current) return null;
        previewRef.current = updated;
        setPreview(updated);
        // Keep the checkboxes matching what this preview was built with.
        setUnmaskIds(unmask);
        setUnmatchedMasks(updated.unmatched_masks ?? []);
        return updated;
      } catch (cause) {
        if (seq !== requestSeq.current) return null;
        // The old preview may show text the user just asked to hide, so drop it.
        previewRef.current = null;
        setPreview(null);
        if (cause instanceof ApiError) setErrorCode(cause.code);
        setError(cause instanceof Error ? cause.message : "Could not build the preview.");
        return null;
      } finally {
        if (seq === requestSeq.current) setBusy(false);
      }
    },
    [],
  );

  const build = useCallback(
    () => requestPreview(masksRef.current, unmaskRef.current),
    [requestPreview],
  );

  const hideSelected = useCallback(
    async (term: string, alwaysHideThis: boolean) => {
      const trimmed = term.trim();
      if (trimmed.length < 2 || trimmed.length > 200) {
        setError("Select between 2 and 200 characters to hide.");
        return;
      }
      setError(null);
      if (alwaysHideThis) {
        // Add the company word first, then build, so the preview on screen is
        // valid (adding a word cancels existing approvals).
        setBusy(true);
        try {
          await apiRequest("/company-terms", {
            method: "POST",
            body: JSON.stringify({ terms: [trimmed] }),
          });
        } catch (cause) {
          setError(cause instanceof Error ? cause.message : "Could not add the company word.");
          setBusy(false);
          return;
        }
        // Stay busy: requestPreview takes over without a gap.
        const ctx = contextRef.current;
        if (!ctx.workspaceId || !ctx.query.trim() || !ctx.task.trim()) setBusy(false);
        const updated = await requestPreview(masksRef.current, unmaskRef.current);
        if (updated) {
          setSelectedText("");
          setNotice("Added to Company words and rebuilt the preview. Earlier approvals were invalidated.");
        }
        return;
      }
      const current = masksRef.current;
      if (current.includes(trimmed)) {
        if (await requestPreview(current, unmaskRef.current)) setSelectedText("");
        return;
      }
      if (current.length >= MAX_EXTRA_MASKS) {
        setError(
          `You can hide at most ${MAX_EXTRA_MASKS} items. Remove one before adding another; nothing was hidden.`,
        );
        return;
      }
      // The list changes only here, before the request, and below, for the newest
      // response. An outdated or failed request leaves it alone, so text the user
      // asked to hide can never come back.
      const next = [...current, trimmed];
      masksRef.current = next;
      setExtraMasks(next);
      const updated = await requestPreview(next, unmaskRef.current);
      if (!updated) return;
      if (updated.unmatched_masks.includes(trimmed)) {
        // Do not keep a term that hides nothing.
        const kept = masksRef.current.filter((value) => value !== trimmed);
        masksRef.current = kept;
        setExtraMasks(kept);
        setError(
          "That text was not found in the question or the sources, so nothing was hidden. Select text from the message above.",
        );
        return;
      }
      setSelectedText("");
    },
    [requestPreview],
  );

  const setItemUnmasked = useCallback(
    async (itemId: string, checked: boolean) => {
      const next = checked
        ? [...new Set([...unmaskRef.current, itemId])].slice(0, MAX_UNMASK)
        : unmaskRef.current.filter((value) => value !== itemId);
      unmaskRef.current = next;
      setUnmaskIds(next);
      await requestPreview(masksRef.current, next);
    },
    [requestPreview],
  );

  const revealItem = useCallback(
    async (itemId: string) => {
      const ctx = contextRef.current;
      try {
        const value = await revealToken(ctx.workspaceId, itemId);
        setRevealed((current) => ({ ...current, [itemId]: value.value }));
      } catch (cause) {
        setError(cause instanceof Error ? cause.message : "This item cannot be revealed.");
      }
    },
    [],
  );

  const approve = useCallback(async () => {
    const current = previewRef.current;
    if (!current?.approval_id) return;
    setBusy(true);
    setError(null);
    try {
      await approveExactPreview(current);
      setStage("approved");
      setNotice(
        current.egress_enabled
          ? "Approved for this exact payload. Sending is on; use Send only after reviewing."
          : "Approved for this exact payload. Sending is off, so no request was sent.",
      );
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Approval failed.");
    } finally {
      setBusy(false);
    }
  }, []);

  const execute = useCallback(async () => {
    const current = previewRef.current;
    if (!current?.approval_id || stage !== "approved") return;
    setBusy(true);
    setError(null);
    setNotice(null);
    setStage("sending");
    try {
      const execution = await executeApprovedPreview(current);
      const brokered = await getBrokeredResult(
        contextRef.current.workspaceId,
        execution.result_id,
        true,
      );
      setResult(brokered);
      setNotice(`Answer received. Validation: ${brokered.status}. Treat it as untrusted output.`);
    } catch (cause) {
      if (cause instanceof ApiError && cause.code === "timeout") {
        setError(
          "The request may have been sent, but the response did not arrive before the UI timed out. Check Task Monitor and Results before trying again; this approval is single-use.",
        );
      } else {
        setError(cause instanceof Error ? cause.message : "The approved request could not be sent.");
      }
    } finally {
      // "Show it for this send": the next preview masks the value again.
      unmaskRef.current = [];
      setStage("attempted");
      setBusy(false);
    }
  }, [stage]);

  const reject = useCallback(async () => {
    const current = previewRef.current;
    if (!current) return;
    setBusy(true);
    try {
      await rejectPreview(current);
      // An unmask choice belongs to the preview it was made on.
      unmaskRef.current = [];
      setUnmaskIds([]);
      previewRef.current = null;
      setPreview(null);
      setStage("pending");
      setResult(null);
      setRevealed({});
      setNotice("Preview rejected. No request was sent.");
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Rejection failed.");
    } finally {
      setBusy(false);
    }
  }, []);

  const reset = useCallback(() => {
    // Bump the sequence so an in-flight response cannot repopulate a reset view.
    requestSeq.current += 1;
    // Unmask choices belong to the preview being discarded.
    unmaskRef.current = [];
    setUnmaskIds([]);
    setPreview(null);
    setStage("pending");
    setResult(null);
    setErrorCode(null);
    setUnmatchedMasks([]);
    setSelectedText("");
    setRevealed({});
    setShowExactBytes(false);
    setResultShowMasked(false);
  }, []);

  const clearMasks = useCallback((reason: string) => {
    if (masksRef.current.length > 0) {
      setNotice(`Hidden items were cleared because ${reason}.`);
    }
    masksRef.current = [];
    unmaskRef.current = [];
    setExtraMasks([]);
    setUnmaskIds([]);
  }, []);

  return {
    preview,
    stage,
    result,
    error,
    errorCode,
    notice,
    unmatchedMasks,
    busy,
    selectedText,
    extraMasks,
    unmaskIds,
    revealed,
    alwaysHide,
    showExactBytes,
    resultShowMasked,
    setSelectedText,
    setAlwaysHide,
    setShowExactBytes,
    setResultShowMasked,
    setError,
    setNotice,
    build,
    hideSelected,
    setItemUnmasked,
    revealItem,
    approve,
    execute,
    reject,
    reset,
    clearMasks,
  };
}
