import client from "./client";
import type {
  CommunityDetail,
  CommunityListParams,
  CommunityListResponse,
  CommunityRebuildQueued,
  CommunityRebuildStatus,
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
