import type { ReactNode } from "react";

import type { PreviewItem } from "../services/approvals";

/**
 * Render a masked message, wrapping every `[[AEGIS:TOKEN:…]]` and
 * `[REDACTED:…]` marker in a highlight that names the item's category and label.
 * No raw values are ever included; only the category label from item metadata.
 */
export function highlightReview(text: string, items: PreviewItem[]): ReactNode[] {
  const marker = /\[\[AEGIS:TOKEN:[0-9a-f]{32}\]\]|\[REDACTED:[a-z0-9_]+\]/g;
  const parts: ReactNode[] = [];
  let cursor = 0;
  let index = 0;
  for (const match of text.matchAll(marker)) {
    const start = match.index ?? 0;
    const value = match[0];
    if (start > cursor) parts.push(text.slice(cursor, start));
    const item = items.find((entry) => value === entry.id || value.includes(entry.category));
    parts.push(
      <mark
        key={`review-mark-${index++}`}
        title={item ? `${item.label} · ${item.category}` : "Sensitive item"}
        className="rounded bg-warn-400/20 px-0.5 text-warn-200"
      >
        {value}
        {item ? ` (${item.label})` : ""}
      </mark>,
    );
    cursor = start + value.length;
  }
  if (cursor < text.length) parts.push(text.slice(cursor));
  return parts;
}
