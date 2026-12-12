// Small helpers to show numbers and dates the same way on every page.

export function formatNumber(value) {
  return value == null ? "–" : value.toLocaleString("en-US");
}

// All times in IncidentIQ are UTC, so they are shown in UTC too.
export function formatTime(iso) {
  if (!iso) return "–";
  return new Date(iso).toLocaleString("en-GB", {
    timeZone: "UTC",
    day: "2-digit",
    month: "short",
    year: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  }) + " UTC";
}

// "restart_service" -> "Restart service", "executed_simulated" -> "Executed (simulated)"
export function formatLabel(value) {
  if (value === "executed_simulated") return "Executed (simulated)";
  const words = value.replaceAll("_", " ");
  return words.charAt(0).toUpperCase() + words.slice(1);
}

// Only the time of day, in UTC: "14:05".
export function formatClock(iso) {
  return new Date(iso).toLocaleTimeString("en-GB", {
    timeZone: "UTC",
    hour: "2-digit",
    minute: "2-digit",
  });
}