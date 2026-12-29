import { useNameDetectionStatus } from "../hooks/useNameDetectionStatus";

/**
 * A small, value-free banner that shows the offline name-detection status. While
 * the model warms it reads "Preparing name detection"; if the model is
 * unavailable it explains that preview and scanning are refused (fail closed).
 * Nothing is shown once detection is ready.
 */
export function NameDetectionBanner() {
  const status = useNameDetectionStatus();
  if (!status || status.status === "ready") return null;

  const tone =
    status.status === "unavailable"
      ? "border-danger-400/30 bg-danger-400/10 text-danger-300"
      : "border-warn-400/30 bg-warn-400/10 text-warn-200";

  return (
    <div role="status" className={`mb-4 rounded-lg border px-4 py-2 text-xs ${tone}`}>
      {status.status === "loading" ? "Preparing name detection… " : ""}
      {status.message}
    </div>
  );
}
