import { useToast } from "@chakra-ui/react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { isAxiosError } from "axios";
import { rebuildGraph } from "../api/documents";

export function useRebuildGraph(docId: string) {
  const toast = useToast();
  const qc = useQueryClient();

  return useMutation({
    mutationFn: () => rebuildGraph(docId),
    onSuccess: () => {
      toast({ title: "Graph rebuild started", status: "info", duration: 2000 });
    },
    onError: (error) => {
      const detail = isAxiosError(error) ? error.response?.data?.detail : null;
      toast({
        title: "Graph rebuild failed",
        description: typeof detail === "string" ? detail : undefined,
        status: "error",
        duration: 4000,
      });
    },
    // Also after an error: the document may have changed since it was loaded.
    onSettled: () =>
      Promise.all([
        qc.invalidateQueries({ queryKey: ["documents"] }),
        qc.invalidateQueries({ queryKey: ["document", docId] }),
      ]),
  });
}
