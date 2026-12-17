import { Alert, AlertIcon, Box, Text } from "@chakra-ui/react";
import type { DocumentResponse } from "../../api/types";
import { formatDateTime } from "../../utils/dates";

interface ErrorDetailsProps {
  doc: DocumentResponse;
  fallback: string;
}

// The API has no failure timestamp, but a failure is the last write to the document.
export default function ErrorDetails({ doc, fallback }: ErrorDetailsProps) {
  return (
    <Alert status="error" borderRadius="md" className="mt-4" alignItems="start">
      <AlertIcon />
      <Box className="text-sm" minW={0}>
        <Text className="font-medium break-words">{doc.error ?? fallback}</Text>
        {doc.error_type && <Text>Type: {doc.error_type}</Text>}
        {doc.error_stage && <Text>Stage: {doc.error_stage}</Text>}
        <Text>Last attempt: {formatDateTime(doc.updated_at)}</Text>
      </Box>
    </Alert>
  );
}
