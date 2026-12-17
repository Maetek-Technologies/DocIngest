import { useQuery } from "@tanstack/react-query";
import { getDocument, listDocuments } from "../api/documents";
import type {
  DocumentListParams,
  DocumentResponse,
  DocumentStatus,
} from "../api/types";
import { isGraphBuilding, isGraphQueued } from "../utils/graph";
import { useAppConfig } from "./useAppConfig";

const PROCESSING_STATUSES: DocumentStatus[] = [
  "pending",
  "converting",
  "converted",
  "chunking",
];

function pollInterval(
  docs: DocumentResponse[],
  graphEnabled: boolean
): number | false {
  if (graphEnabled && docs.some((d) => isGraphBuilding(d) || isGraphQueued(d))) {
    return 3_000;
  }
  if (docs.some((d) => PROCESSING_STATUSES.includes(d.status))) return 5_000;
  return false;
}

export function useDocuments(params: DocumentListParams = {}) {
  const { graphRagEnabled } = useAppConfig();
  return useQuery({
    queryKey: ["documents", params],
    queryFn: () => listDocuments(params),
    refetchInterval: (query) =>
      pollInterval(query.state.data?.documents ?? [], graphRagEnabled),
  });
}

export function useDocument(docId: string | undefined) {
  const { graphRagEnabled } = useAppConfig();
  return useQuery({
    queryKey: ["document", docId],
    queryFn: () => getDocument(docId!),
    enabled: !!docId,
    refetchInterval: (query) =>
      pollInterval(query.state.data ? [query.state.data] : [], graphRagEnabled),
  });
}
