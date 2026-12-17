import {
  Button,
  Card,
  CardBody,
  CardFooter,
  CardHeader,
  Heading,
  SimpleGrid,
  useToast,
} from "@chakra-ui/react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { isAxiosError } from "axios";
import { rebuildGraph } from "../../api/documents";
import type { DocumentResponse } from "../../api/types";
import { formatDateTime, formatRelative } from "../../utils/dates";
import { isGraphBuilding } from "../../utils/graph";
import DetailField from "./DetailField";
import ErrorDetails from "./ErrorDetails";
import GraphBadge from "./GraphBadge";

interface GraphBuildSectionProps {
  doc: DocumentResponse;
}

export default function GraphBuildSection({ doc }: GraphBuildSectionProps) {
  const toast = useToast();
  const qc = useQueryClient();

  const rebuild = useMutation({
    mutationFn: () => rebuildGraph(doc.id),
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
    onSettled: () => {
      qc.invalidateQueries({ queryKey: ["documents"] });
      return qc.invalidateQueries({ queryKey: ["document", doc.id] });
    },
  });

  return (
    <Card size="sm">
      <CardHeader>
        <Heading size="sm">Graph Build</Heading>
      </CardHeader>
      <CardBody>
        <SimpleGrid columns={2} spacing={4}>
          <DetailField label="Status">
            <GraphBadge status={doc.graph_status} size="md" />
          </DetailField>
          <DetailField label="Last built">
            {doc.graph_built_at
              ? `${formatDateTime(doc.graph_built_at)} (${formatRelative(doc.graph_built_at)})`
              : "—"}
          </DetailField>
          <DetailField label="Entities">{doc.entity_count}</DetailField>
          <DetailField label="Relationships">
            {doc.relationship_count}
          </DetailField>
        </SimpleGrid>
        {doc.graph_status === "failed" && (
          <ErrorDetails doc={doc} fallback="Graph build failed" />
        )}
      </CardBody>
      <CardFooter>
        <Button
          size="sm"
          colorScheme="blue"
          onClick={() => rebuild.mutate()}
          isLoading={rebuild.isPending}
          isDisabled={isGraphBuilding(doc) || doc.status !== "complete"}
        >
          Rebuild graph
        </Button>
      </CardFooter>
    </Card>
  );
}
