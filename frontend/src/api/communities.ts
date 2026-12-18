import client from "./client";
import {
  COMMUNITY_MATCH_LIMIT,
  COMMUNITY_MEMBER_PREVIEW,
} from "../utils/communities";
import type {
  CommunityDetail,
  CommunityListParams,
  CommunityListResponse,
  CommunityRebuildQueued,
  CommunityRebuildStatus,
  GraphSearchRequest,
  GraphSearchResponse,
} from "./types";

export async function listCommunities(
  params: CommunityListParams
): Promise<CommunityListResponse> {
  const { data } = await client.get<CommunityListResponse>("/graph/communities", {
    params,
  });
  return data;
}

export async function getCommunity(communityId: string): Promise<CommunityDetail> {
  const { data } = await client.get<CommunityDetail>(
    `/graph/communities/${encodeURIComponent(communityId)}`
  );
  return data;
}

export async function getCommunityRebuildStatus(): Promise<CommunityRebuildStatus> {
  const { data } = await client.get<CommunityRebuildStatus>(
    "/graph/communities/rebuild/status"
  );
  return data;
}

export async function rebuildCommunities(): Promise<CommunityRebuildQueued> {
  const { data } = await client.post<CommunityRebuildQueued>(
    "/graph/communities/rebuild"
  );
  return data;
}

// One request per search; the server filters, de-nests and limits (Phase 20 D-04).
export async function searchCommunities(query: string): Promise<GraphSearchResponse> {
  const body: GraphSearchRequest = {
    query,
    limit: COMMUNITY_MATCH_LIMIT,
    filter_matches: true,
    member_limit: COMMUNITY_MEMBER_PREVIEW,
  };
  const { data } = await client.post<GraphSearchResponse>("/graph/search", body);
  return data;
}
