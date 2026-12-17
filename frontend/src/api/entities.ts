import client from "./client";
import type {
  EntityDetail,
  EntityListParams,
  EntityListResponse,
} from "./types";

export async function listEntities(
  params: EntityListParams
): Promise<EntityListResponse> {
  const { data } = await client.get<EntityListResponse>("/graph/entities", {
    params,
  });
  return data;
}

export async function getEntity(entityId: string): Promise<EntityDetail> {
  const { data } = await client.get<EntityDetail>(
    `/graph/entities/${encodeURIComponent(entityId)}`
  );
  return data;
}
