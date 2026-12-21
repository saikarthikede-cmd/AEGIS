export function formatDate(value: string): string {
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return value;
  return new Intl.DateTimeFormat(undefined, {
    year: "numeric",
    month: "short",
    day: "2-digit",
  }).format(date);
}

export function modeLabel(mode: string | undefined): string {
  if (mode === "controlled_external") return "Controlled External";
  if (mode === "strict_local") return "Strict Local";
  return "Unknown";
}

export function classificationLabel(classification: string | undefined): string {
  switch (classification) {
    case "protected":
      return "Protected";
    case "internal":
      return "Internal";
    case "public":
      return "Public";
    default:
      return "Unknown";
  }
}

// Mode and classification are independent knobs. Sending also requires the user
// to switch external egress on in Settings, so these describe local intent.
export function modeDescription(mode: string): string {
  return mode === "controlled_external"
    ? "Controlled external: sanitized excerpts may be approved and sent to the provider."
    : "Local only: documents are processed and searched on this PC and never sent.";
}

export function classificationDescription(classification: string): string {
  switch (classification) {
    case "protected":
      return "Protected: never sent, whatever the mode.";
    case "internal":
      return "Internal: may be sent in controlled external mode, after you approve it.";
    case "public":
      return "Public: lowest sensitivity; still requires approval to send.";
    default:
      return "";
  }
}

const CLASSIFICATION_RANK: Record<string, number> = {
  protected: 2,
  internal: 1,
  public: 0,
};

// True when moving from `before` to `after` loosens either knob: switching to
// controlled external, or lowering the classification.
export function isLessRestrictive(
  before: { mode: string; classification: string },
  after: { mode: string; classification: string },
): boolean {
  if (before.mode !== after.mode && after.mode === "controlled_external") return true;
  const beforeRank = CLASSIFICATION_RANK[before.classification] ?? 2;
  const afterRank = CLASSIFICATION_RANK[after.classification] ?? 2;
  return afterRank < beforeRank;
}

export function formatDateTime(value: string): string {
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return value;
  return new Intl.DateTimeFormat(undefined, {
    year: "numeric",
    month: "short",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
  }).format(date);
}

export function formatBytes(bytes: number): string {
  if (!Number.isFinite(bytes) || bytes < 0) return "—";
  if (bytes < 1024) return `${bytes} B`;
  const units = ["KB", "MB", "GB", "TB"];
  let value = bytes / 1024;
  let unit = 0;
  while (value >= 1024 && unit < units.length - 1) {
    value /= 1024;
    unit += 1;
  }
  return `${value.toFixed(value >= 10 ? 0 : 1)} ${units[unit]}`;
}

export function documentStatusLabel(status: string): string {
  switch (status) {
    case "uploaded":
      return "Uploaded";
    case "parsing":
      return "Parsing";
    case "parsed":
      return "Parsed";
    case "failed":
      return "Failed";
    default:
      return "Unknown";
  }
}
