import {
  keepPreviousData,
  useMutation,
  useQuery,
  useQueryClient,
} from "@tanstack/react-query";
import {
  getCommunity,
  getCommunityRebuildStatus,
  listCommunities,
  rebuildCommunities,
  searchCommunities,
} from "../api/communities";
import type { CommunityListParams } from "../api/types";
import { isRebuildActive } from "../utils/communities";

export function useCommunities(
  params: CommunityListParams,
  options: { enabled?: boolean } = {}
) {
  return useQuery({
    queryKey: ["communities", params],
    queryFn: () => listCommunities(params),
    placeholderData: keepPreviousData,
    enabled: options.enabled ?? true,
  });
}

export function useCommunity(communityId: string) {
  return useQuery({
    queryKey: ["community", communityId],
    queryFn: () => getCommunity(communityId),
  });
}

export function useCommunityRebuildStatus() {
  return useQuery({
    queryKey: ["communityRebuildStatus"],
    queryFn: getCommunityRebuildStatus,
    refetchInterval: (query) =>
      isRebuildActive(query.state.data?.status) ? 3_000 : false,
  });
}

export function useRebuildCommunities() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: rebuildCommunities,
    onSettled: () => qc.invalidateQueries({ queryKey: ["communityRebuildStatus"] }),
  });
}

// Runs beside the passage search mutation; independent loading and errors (D-13).
export function useCommunitySearch() {
  return useMutation({ mutationFn: (query: string) => searchCommunities(query) });
}
