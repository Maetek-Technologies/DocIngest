import type { CommunityRebuildState } from "../api/types";

// Levels 0/1/2 are Broad/Medium/Fine; extra COMMUNITY_RESOLUTIONS show as "Level N".
export const LEVEL_NAMES = ["Broad", "Medium", "Fine"];

export function levelName(level: number): string {
  return LEVEL_NAMES[level] ?? `Level ${level}`;
}

// Communities with fewer entities are hidden unless "Show all" is on.
export const MIN_SHOWN_ENTITIES = 3;

// Search page community context (Phase 20 D-01, D-10).
export const COMMUNITY_MATCH_LIMIT = 3;
export const COMMUNITY_MEMBER_PREVIEW = 8;

export function isRebuildActive(status?: CommunityRebuildState): boolean {
  return status === "queued" || status === "running";
}

export function formatRebuildStats(stats: Record<string, number>): string {
  const levels = Object.entries(stats)
    .map(([key, count]) => ({ match: /^level_(\d+)$/.exec(key), count }))
    .filter((e): e is { match: RegExpExecArray; count: number } => e.match !== null)
    .map((e) => ({ level: Number(e.match[1]), count: e.count }))
    .sort((a, b) => a.level - b.level);
  if (!levels.length || stats.total_communities === 0) return "No communities found";
  return levels
    .map((e) => `${levelName(e.level)}: ${e.count.toLocaleString()}`)
    .join(", ");
}
