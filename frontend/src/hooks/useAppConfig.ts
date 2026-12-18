import { useQuery } from "@tanstack/react-query";
import { getConfig } from "../api/config";

// Graph UI stays hidden until the flag is known.
export function useAppConfig() {
  const { data, isLoading } = useQuery({
    queryKey: ["config"],
    queryFn: getConfig,
    staleTime: Infinity,
  });
  return {
    graphRagEnabled: data?.graph_rag_enabled ?? false,
    version: data?.version,
    isLoading,
  };
}
