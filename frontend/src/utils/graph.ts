import type { DocumentResponse } from "../api/types";
import { parseApiDate } from "./dates";

// Mirror GRAPH_BUILD_STALE_AFTER and GRAPH_QUEUE_STALE_AFTER in
// src/docingest/api/routes/documents.py.
const GRAPH_BUILD_STALE_MS = 30 * 60_000;
const GRAPH_QUEUE_STALE_MS = 24 * 60 * 60_000;
// The graph worker picks a document up shortly after chunking completes.
const GRAPH_QUEUED_MS = 2 * 60_000;

function updatedWithin(doc: DocumentResponse, ms: number): boolean {
  return Date.now() - parseApiDate(doc.updated_at).getTime() < ms;
}

/**
 * A build is queued or running. A running build with no update for 30 minutes, or a
 * queued one older than 24 hours, has stalled and can be rebuilt.
 */
export function isGraphBuilding(doc: DocumentResponse): boolean {
  if (doc.graph_status === "queued") return updatedWithin(doc, GRAPH_QUEUE_STALE_MS);
  return doc.graph_status === "building" && updatedWithin(doc, GRAPH_BUILD_STALE_MS);
}

export function canRebuildGraph(doc: DocumentResponse): boolean {
  return doc.status === "complete" && !isGraphBuilding(doc);
}

/** Processing just finished, so a first build is probably about to start. */
export function isGraphQueued(doc: DocumentResponse): boolean {
  return (
    doc.status === "complete" &&
    doc.graph_status === null &&
    updatedWithin(doc, GRAPH_QUEUED_MS)
  );
}
