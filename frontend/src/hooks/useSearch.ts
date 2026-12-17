import { useMutation, useQuery } from "@tanstack/react-query";
import { getSearchConfig, searchDocuments } from "../api/search";
import type { SearchRequest } from "../api/types";

// Requires an API key; the query is only enabled once one is configured.
export function useSearchConfig(enabled: boolean) {
  return useQuery({
    queryKey: ["searchConfig"],
    queryFn: getSearchConfig,
    enabled,
  });
}

export function useSearch() {
  return useMutation({
    mutationFn: (request: SearchRequest) => searchDocuments(request),
  });
}
