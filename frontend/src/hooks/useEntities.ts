import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { getEntity, listEntities } from "../api/entities";
import type { EntityListParams } from "../api/types";

export function useEntities(params: EntityListParams) {
  return useQuery({
    queryKey: ["entities", params],
    queryFn: () => listEntities(params),
    // Keep the table on screen while the next page or search loads.
    placeholderData: keepPreviousData,
  });
}

export function useEntity(entityId: string) {
  return useQuery({
    queryKey: ["entity", entityId],
    queryFn: () => getEntity(entityId),
  });
}
