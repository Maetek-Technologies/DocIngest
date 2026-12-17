import { Box, IconButton, Td, Text, Tooltip, Tr } from "@chakra-ui/react";
import { FiEye, FiRefreshCw, FiShare2, FiTrash2 } from "react-icons/fi";
import { Link } from "react-router-dom";
import type { DocumentResponse } from "../../api/types";
import { useRebuildGraph } from "../../hooks/useRebuildGraph";
import { formatDateTime, formatRelative } from "../../utils/dates";
import { formatBytes } from "../../utils/format";
import { canRebuildGraph } from "../../utils/graph";
import GraphBadge from "./GraphBadge";
import StatusBadge from "./StatusBadge";

interface DocumentRowProps {
  doc: DocumentResponse;
  onDelete: (doc: DocumentResponse) => void;
  onReprocess: (docId: string) => void;
  onViewMarkdown?: (docId: string) => void;
  isReprocessing: boolean;
  showGraph: boolean;
}

function graphTooltip(doc: DocumentResponse): string | undefined {
  if (doc.graph_status === "failed") {
    return (doc.error ?? "Graph build failed").slice(0, 120);
  }
  return doc.graph_built_at
    ? `Built: ${formatRelative(doc.graph_built_at)}`
    : undefined;
}

export default function DocumentRow({
  doc,
  onDelete,
  onReprocess,
  onViewMarkdown,
  isReprocessing,
  showGraph,
}: DocumentRowProps) {
  const rebuild = useRebuildGraph(doc.id);
  const canViewMarkdown =
    doc.status === "converted" || doc.status === "chunking" || doc.status === "complete";

  return (
    <Tr>
      <Td className="max-w-xs truncate" title={doc.source_ref}>
        <Link
          to={`/documents/${doc.id}`}
          className="text-blue-600 hover:underline"
        >
          {doc.source_ref}
        </Link>
      </Td>
      <Td>{doc.content_type}</Td>
      <Td>
        <StatusBadge status={doc.status} />
      </Td>
      {showGraph && (
        <Td>
          <Tooltip label={graphTooltip(doc)}>
            <Box display="inline-block">
              <GraphBadge status={doc.graph_status} />
              <Text fontSize="xs">
                {doc.entity_count}E / {doc.relationship_count}R
              </Text>
            </Box>
          </Tooltip>
        </Td>
      )}
      <Td className="text-xs">{formatBytes(doc.file_size_bytes)}</Td>
      <Td>{doc.chunk_count}</Td>
      <Td>v{doc.version}</Td>
      <Td className="text-xs text-gray-500">
        {formatDateTime(doc.created_at)}
      </Td>
      <Td>
        {canViewMarkdown && onViewMarkdown && (
          <Tooltip label="View Markdown">
            <IconButton
              aria-label="View Markdown"
              icon={<FiEye />}
              size="xs"
              variant="ghost"
              colorScheme="blue"
              onClick={() => onViewMarkdown(doc.id)}
            />
          </Tooltip>
        )}
        <Tooltip label="Reprocess">
          <IconButton
            aria-label="Reprocess"
            icon={<FiRefreshCw />}
            size="xs"
            variant="ghost"
            onClick={() => onReprocess(doc.id)}
            isLoading={isReprocessing}
            isDisabled={doc.status === "pending" || doc.status === "converting" || doc.status === "chunking"}
          />
        </Tooltip>
        {showGraph && (
          <Tooltip label="Rebuild graph">
            <IconButton
              aria-label="Rebuild graph"
              icon={<FiShare2 />}
              size="xs"
              variant="ghost"
              onClick={() => rebuild.mutate()}
              isLoading={rebuild.isPending}
              isDisabled={!canRebuildGraph(doc)}
            />
          </Tooltip>
        )}
        <Tooltip label="Delete">
          <IconButton
            aria-label="Delete"
            icon={<FiTrash2 />}
            size="xs"
            variant="ghost"
            colorScheme="red"
            onClick={() => onDelete(doc)}
            className="ml-1"
          />
        </Tooltip>
      </Td>
    </Tr>
  );
}
