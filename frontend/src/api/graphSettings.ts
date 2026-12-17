import client from "./client";
import type {
  RelationshipSettings,
  RelationshipSettingsUpdate,
  RelationshipTestResult,
} from "./types";

const BASE = "/admin/graph";

export async function getRelationshipSettings(): Promise<RelationshipSettings> {
  const { data } = await client.get<RelationshipSettings>(
    `${BASE}/relationship-extraction`
  );
  return data;
}

export async function saveRelationshipSettings(
  update: RelationshipSettingsUpdate
): Promise<RelationshipSettings> {
  const { data } = await client.put<RelationshipSettings>(
    `${BASE}/relationship-extraction`,
    update
  );
  return data;
}

export async function listServerModels(
  baseUrl: string,
  apiKey: string | null
): Promise<string[]> {
  const { data } = await client.post<{ models: string[] }>(`${BASE}/models`, {
    base_url: baseUrl,
    api_key: apiKey,
  });
  return data.models;
}

export async function testRelationshipSettings(
  update: RelationshipSettingsUpdate
): Promise<RelationshipTestResult> {
  const { data } = await client.post<RelationshipTestResult>(
    `${BASE}/relationship-extraction/test`,
    update
  );
  return data;
}
