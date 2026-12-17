// The API sends UTC timestamps without an offset, which `new Date` would read as local time.
export function parseApiDate(value: string): Date {
  return new Date(/(Z|[+-]\d{2}:\d{2})$/.test(value) ? value : `${value}Z`);
}

export function formatDateTime(value: string): string {
  return parseApiDate(value).toLocaleString();
}

export function formatRelative(value: string): string {
  const minutes = Math.floor((Date.now() - parseApiDate(value).getTime()) / 60_000);
  if (minutes < 1) return "just now";
  if (minutes < 60) return `${minutes}m ago`;
  const hours = Math.floor(minutes / 60);
  if (hours < 24) return `${hours}h ago`;
  return `${Math.floor(hours / 24)}d ago`;
}
