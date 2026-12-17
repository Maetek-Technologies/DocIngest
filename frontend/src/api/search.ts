import client from "./client";
import type { SearchConfig, SearchRequest, SearchResponse } from "./types";

export async function getSearchConfig(): Promise<SearchConfig> {
  const { data } = await client.get<SearchConfig>("/search/config");
  return data;
}

export async function searchDocuments(
  request: SearchRequest
): Promise<SearchResponse> {
  const { data } = await client.post<SearchResponse>("/search", request);
  return data;
}
