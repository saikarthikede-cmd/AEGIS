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
