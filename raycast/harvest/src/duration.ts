// Quick-add durations: "30m", "1h", "1h30", "1h30m", "1:30", "1.5", "1.5h", "90m".
// A bare number means hours, like Harvest's own duration field.
export function parseDuration(text: string): number | undefined {
  const value = text.trim().toLowerCase();
  let minutes: number | undefined;
  let match: RegExpMatchArray | null;
  if ((match = value.match(/^(\d+):([0-5]\d)$/))) minutes = Number(match[1]) * 60 + Number(match[2]);
  else if ((match = value.match(/^(\d+)h(?:([0-5]?\d)m?)?$/))) minutes = Number(match[1]) * 60 + Number(match[2] || 0);
  else if ((match = value.match(/^(\d+)m(?:in)?$/))) minutes = Number(match[1]);
  else if ((match = value.match(/^(\d*\.?\d+)h?$/))) minutes = Math.round(Number(match[1]) * 60);
  if (minutes === undefined || minutes <= 0 || minutes > 24 * 60) return undefined;
  return minutes / 60;
}

// "shortcut 30m" → { name: "shortcut", hours: 0.5 }. Only the last word can be a duration.
export function splitDuration(query: string): { name: string; hours: number } | undefined {
  const match = query.trim().match(/^(.*\S)\s+(\S+)$/);
  const hours = match ? parseDuration(match[2]) : undefined;
  return match && hours !== undefined ? { name: match[1], hours } : undefined;
}

export function formatDuration(hours: number): string {
  const minutes = Math.round(hours * 60);
  return `${Math.floor(minutes / 60)}:${String(minutes % 60).padStart(2, "0")}`;
}
