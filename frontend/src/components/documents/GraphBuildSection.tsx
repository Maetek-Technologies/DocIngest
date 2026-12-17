import {
  Button,
  Card,
  CardBody,
  CardFooter,
  CardHeader,
  Heading,
  SimpleGrid,
} from "@chakra-ui/react";
import type { DocumentResponse } from "../../api/types";
import { useRebuildGraph } from "../../hooks/useRebuildGraph";
import { formatDateTime, formatRelative } from "../../utils/dates";
import { canRebuildGraph } from "../../utils/graph";
import DetailField from "./DetailField";
import ErrorDetails from "./ErrorDetails";
import GraphBadge from "./GraphBadge";

interface GraphBuildSectionProps {
  doc: DocumentResponse;
}

export default function GraphBuildSection({ doc }: GraphBuildSectionProps) {
  const rebuild = useRebuildGraph(doc.id);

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
          isDisabled={!canRebuildGraph(doc)}
        >
          Rebuild graph
        </Button>
      </CardFooter>
    </Card>
  );
}
