export function StatusRegion({ message, statusKind = "" }) {
  const className = message
    ? ["status-region", statusKind ? `is-${statusKind}` : ""].filter(Boolean).join(" ")
    : "status-region is-empty";

  return (
    <div
      className={className}
      role="status"
      aria-live="polite"
      data-status={statusKind || undefined}
      data-testid="status-region"
    >
      {message}
    </div>
  );
}
