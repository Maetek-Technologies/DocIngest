import {
  Alert,
  AlertIcon,
  Card,
  CardBody,
  CardHeader,
  Heading,
  SimpleGrid,
  Spinner,
  VStack,
} from "@chakra-ui/react";
import { isAxiosError } from "axios";
import { Link, useParams } from "react-router-dom";
import QueryErrorAlert from "../components/common/QueryErrorAlert";
import DetailField from "../components/documents/DetailField";
import ErrorDetails from "../components/documents/ErrorDetails";
import GraphBuildSection from "../components/documents/GraphBuildSection";
import StatusBadge from "../components/documents/StatusBadge";
import { useApiKey } from "../contexts/ApiKeyContext";
import { useAppConfig } from "../hooks/useAppConfig";
import { useDocument } from "../hooks/useDocuments";
import { formatDateTime } from "../utils/dates";
import { formatBytes } from "../utils/format";

export default function DocumentDetailPage() {
  const { id } = useParams<{ id: string }>();
  const { isSet } = useApiKey();
  const { graphRagEnabled } = useAppConfig();
  const { data: doc, error } = useDocument(isSet ? id : undefined);

  if (!isSet) {
    return (
      <Alert status="warning" borderRadius="md">
        <AlertIcon />
        API key required.{" "}
        <Link to="/config" className="ml-1 underline font-medium">
          Set one in Configuration
        </Link>
      </Alert>
    );
  }

  const notFound = isAxiosError(error) && error.response?.status === 404;

  return (
    <VStack spacing={6} align="stretch">
      <Link to="/documents" className="text-sm text-blue-600 hover:underline">
        &larr; Back to documents
      </Link>

      {!doc && !error && <Spinner />}
      {!doc && error && (
        <QueryErrorAlert
          error={error}
          fallback={
            notFound ? "Document not found." : "Could not load this document."
          }
        />
      )}

      {doc && (
        <>
          <Heading size="md" className="break-words">
            {doc.source_ref}
          </Heading>

          {graphRagEnabled && <GraphBuildSection doc={doc} />}

          <Card size="sm">
            <CardHeader>
              <Heading size="sm">Conversion</Heading>
            </CardHeader>
            <CardBody>
              <SimpleGrid columns={2} spacing={4}>
                <DetailField label="Status">
                  <StatusBadge status={doc.status} />
                </DetailField>
                <DetailField label="Type">{doc.content_type}</DetailField>
                <DetailField label="Chunks">{doc.chunk_count}</DetailField>
                <DetailField label="Size">
                  {formatBytes(doc.file_size_bytes)}
                </DetailField>
                <DetailField label="Version">v{doc.version}</DetailField>
                <DetailField label="Created">
                  {formatDateTime(doc.created_at)}
                </DetailField>
                <DetailField label="Updated">
                  {formatDateTime(doc.updated_at)}
                </DetailField>
              </SimpleGrid>
              {doc.status === "failed" && (
                <ErrorDetails doc={doc} fallback="Processing failed" />
              )}
            </CardBody>
          </Card>
        </>
      )}
    </VStack>
  );
}
