import { useState } from "react";
import {
  Box,
  Button,
  Card,
  CardBody,
  FormLabel,
  HStack,
  Spinner,
  Switch,
  Table,
  Tbody,
  Td,
  Text,
  Th,
  Thead,
  Tr,
} from "@chakra-ui/react";
import { FiChevronDown, FiChevronRight } from "react-icons/fi";
import { Link, useLocation, useSearchParams } from "react-router-dom";
import type { CommunitySummary } from "../../api/types";
import { useCommunities } from "../../hooks/useCommunities";
import { MIN_SHOWN_ENTITIES } from "../../utils/communities";
import { apiErrorMessage, isApiKeyRejected } from "../../utils/errors";
import QueryErrorAlert from "../common/QueryErrorAlert";

const PER_PAGE = 25;
const CHILDREN_PER_PAGE = 200;

interface RowProps {
  community: CommunitySummary;
  depth: number;
  minEntities: number;
  listSearch: string;
}

function CommunityChildren({
  parentId,
  depth,
  minEntities,
  childCount,
  listSearch,
}: {
  parentId: string;
  depth: number;
  minEntities: number;
  childCount: number;
  listSearch: string;
}) {
  const { data, error, isLoading } = useCommunities({
    page: 1,
    per_page: CHILDREN_PER_PAGE,
    parent_id: parentId,
    sort: "size",
    ...(minEntities && { min_entities: minEntities }),
  });

  if (isLoading) {
    return (
      <Tr>
        <Td colSpan={3}>
          <Spinner size="sm" />
        </Td>
      </Tr>
    );
  }
  if (error && !data) {
    return (
      <Tr>
        <Td colSpan={3} className="text-sm text-red-600">
          {apiErrorMessage(error, "Could not load smaller communities.")}
        </Td>
      </Tr>
    );
  }
  if (!data) return null;

  return (
    <>
      {data.communities.map((child) => (
        <CommunityRow
          key={child.id}
          community={child}
          depth={depth}
          minEntities={minEntities}
          listSearch={listSearch}
        />
      ))}
      {minEntities > 0 && data.total < childCount && (
        <Tr>
          <Td colSpan={3}>
            <Text pl={depth * 6} fontSize="sm" color="gray.500">
              Smaller communities hidden
            </Text>
          </Td>
        </Tr>
      )}
      {data.total > CHILDREN_PER_PAGE && (
        <Tr>
          <Td colSpan={3}>
            <Text pl={depth * 6} fontSize="sm" color="gray.500">
              Showing the largest {CHILDREN_PER_PAGE}
            </Text>
          </Td>
        </Tr>
      )}
    </>
  );
}

function CommunityRow({ community, depth, minEntities, listSearch }: RowProps) {
  const [expanded, setExpanded] = useState(false);
  const { id, title, entity_count, summary, child_count } = community;

  return (
    <>
      <Tr>
        <Td>
          <HStack pl={depth * 6} spacing={1} align="center">
            {child_count > 0 ? (
              <Button
                size="xs"
                variant="ghost"
                leftIcon={expanded ? <FiChevronDown /> : <FiChevronRight />}
                aria-expanded={expanded}
                aria-label={
                  expanded
                    ? "Hide smaller communities"
                    : `Show ${child_count} smaller communities`
                }
                onClick={() => setExpanded((v) => !v)}
              >
                {child_count}
              </Button>
            ) : (
              <Box w="44px" flexShrink={0} />
            )}
            <Link
              to={`/communities/${id}`}
              state={{ listSearch }}
              className="text-blue-600 hover:underline"
            >
              {title}
            </Link>
          </HStack>
        </Td>
        <Td isNumeric>{entity_count}</Td>
        <Td>
          <Text noOfLines={2} fontSize="sm" color="gray.600" maxW="lg" whiteSpace="normal">
            {summary || "No summary"}
          </Text>
        </Td>
      </Tr>
      {expanded && (
        <CommunityChildren
          parentId={id}
          depth={depth + 1}
          minEntities={minEntities}
          childCount={child_count}
          listSearch={listSearch}
        />
      )}
    </>
  );
}

export default function CommunityTree() {
  const [searchParams, setSearchParams] = useSearchParams();
  const page = Math.max(1, Math.floor(Number(searchParams.get("page"))) || 1);
  const showAll = searchParams.get("all") === "1";
  const minEntities = showAll ? 0 : MIN_SHOWN_ENTITIES;
  const { search: listSearch } = useLocation();

  const update = (changes: Record<string, string>) => {
    setSearchParams(
      (current) => {
        const next = new URLSearchParams(current);
        for (const [key, value] of Object.entries(changes)) {
          if (value) next.set(key, value);
          else next.delete(key);
        }
        return next;
      },
      { replace: true }
    );
  };

  const { data, error, isLoading, isPlaceholderData } = useCommunities({
    page,
    per_page: PER_PAGE,
    level: 0,
    sort: "size",
    ...(minEntities && { min_entities: minEntities }),
  });

  const totalPages = data ? Math.ceil(data.total / PER_PAGE) : 0;

  return (
    <Box>
      <HStack spacing={3}>
        <Switch
          id="show-all-communities"
          size="sm"
          isChecked={showAll}
          onChange={(e) => update({ all: e.target.checked ? "1" : "", page: "" })}
        />
        <FormLabel htmlFor="show-all-communities" mb={0} fontSize="sm">
          Show all
        </FormLabel>
        {data && (
          <Text className="text-sm text-gray-500">
            {data.total.toLocaleString()}{" "}
            {data.total === 1 ? "community" : "communities"}
            {!showAll && ", communities with 2 entities hidden"}
          </Text>
        )}
      </HStack>

      <Card className="mt-4" size="sm">
        <CardBody className="p-0">
          {isLoading ? (
            <Box className="p-8 text-center">
              <Spinner />
            </Box>
          ) : error && (!data || isApiKeyRejected(error)) ? (
            <QueryErrorAlert error={error} fallback="Could not load communities." />
          ) : !data?.communities.length ? (
            <Text className="p-4 text-gray-500">
              No communities yet.
              {!showAll && (
                <>
                  {" "}
                  <Button
                    variant="link"
                    size="sm"
                    colorScheme="blue"
                    onClick={() => update({ all: "1", page: "" })}
                  >
                    Show all
                  </Button>
                </>
              )}
            </Text>
          ) : (
            <Table size="sm" opacity={isPlaceholderData ? 0.6 : 1}>
              <Thead>
                <Tr>
                  <Th>Title</Th>
                  <Th isNumeric>Entities</Th>
                  <Th>Summary</Th>
                </Tr>
              </Thead>
              <Tbody>
                {data.communities.map((community) => (
                  <CommunityRow
                    key={community.id}
                    community={community}
                    depth={0}
                    minEntities={minEntities}
                    listSearch={listSearch}
                  />
                ))}
              </Tbody>
            </Table>
          )}
        </CardBody>
      </Card>

      {(totalPages > 1 || page > 1) && (
        <HStack className="mt-4" justify="center" spacing={2}>
          <Button
            size="sm"
            isDisabled={page <= 1}
            onClick={() =>
              update({ page: String(Math.max(1, Math.min(page - 1, totalPages))) })
            }
          >
            Previous
          </Button>
          <Text className="text-sm text-gray-600">
            Page {page} of {totalPages}
          </Text>
          <Button
            size="sm"
            isDisabled={page >= totalPages}
            onClick={() => update({ page: String(page + 1) })}
          >
            Next
          </Button>
        </HStack>
      )}
    </Box>
  );
}
