import { useEffect, useState } from "react";
import {
  Box,
  Button,
  Card,
  CardBody,
  HStack,
  Input,
  Select,
  Spinner,
  Table,
  Tbody,
  Td,
  Text,
  Th,
  Thead,
  Tr,
} from "@chakra-ui/react";
import { Link, useLocation, useSearchParams } from "react-router-dom";
import { ENTITY_TYPES, type EntityType } from "../../api/types";
import { useEntities } from "../../hooks/useEntities";
import { isApiKeyRejected } from "../../utils/errors";
import QueryErrorAlert from "../common/QueryErrorAlert";
import EntityTypeBadge from "./EntityTypeBadge";

const PER_PAGE = 25;
const SEARCH_DELAY_MS = 300;
const ALL_TYPES = "all";

export default function EntityTable() {
  // Filters live in the URL, so Back from an entity returns to the same list.
  const [searchParams, setSearchParams] = useSearchParams();
  const q = searchParams.get("q") ?? "";
  const type = searchParams.get("type") ?? "";
  const page = Math.max(1, Math.floor(Number(searchParams.get("page"))) || 1);
  const datesHidden = type === "";

  const { search: listSearch } = useLocation();
  const [search, setSearch] = useState(q);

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

  useEffect(() => {
    const value = search.trim();
    if (value === q) return;
    const timer = setTimeout(
      () => update({ q: value, page: "" }),
      SEARCH_DELAY_MS
    );
    return () => clearTimeout(timer);
  }, [search]); // Only typing starts the timer.

  // The URL can change without typing, e.g. the sidebar link clears the filters.
  useEffect(() => {
    if (q !== search.trim()) setSearch(q);
  }, [q]); // eslint-disable-line react-hooks/exhaustive-deps

  const { data, error, isLoading, isPlaceholderData } = useEntities({
    page,
    per_page: PER_PAGE,
    sort: "documents",
    include_ids: false,
    ...(q && { q }),
    ...(datesHidden && { exclude_type: "date" as const }),
    ...(type && type !== ALL_TYPES && { entity_type: type as EntityType }),
  });

  const totalPages = data ? Math.ceil(data.total / PER_PAGE) : 0;

  return (
    <Box>
      <HStack spacing={3}>
        <Input
          size="sm"
          w="260px"
          type="search"
          aria-label="Search entities by name"
          placeholder="Search by name"
          value={search}
          onChange={(e) => setSearch(e.target.value)}
        />
        <Select
          size="sm"
          w="180px"
          aria-label="Entity type"
          value={type}
          onChange={(e) => update({ type: e.target.value, page: "" })}
        >
          <option value="">All except dates</option>
          <option value={ALL_TYPES}>All types</option>
          {ENTITY_TYPES.map((t) => (
            <option key={t} value={t}>
              {t[0].toUpperCase() + t.slice(1)}
            </option>
          ))}
        </Select>
        {data && (
          <Text className="text-sm text-gray-500">
            {data.total.toLocaleString()}{" "}
            {data.total === 1 ? "entity" : "entities"}
            {datesHidden && ", dates hidden"}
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
            <QueryErrorAlert error={error} fallback="Could not load entities." />
          ) : !data?.entities.length ? (
            <Text className="p-4 text-gray-500">
              No entities found.
              {datesHidden && (
                <>
                  {" "}
                  Dates are hidden.{" "}
                  <Button
                    variant="link"
                    size="sm"
                    colorScheme="blue"
                    onClick={() => update({ type: ALL_TYPES, page: "" })}
                  >
                    Show all types
                  </Button>
                </>
              )}
            </Text>
          ) : (
            <Table size="sm" opacity={isPlaceholderData ? 0.6 : 1}>
              <Thead>
                <Tr>
                  <Th>Name</Th>
                  <Th>Type</Th>
                  <Th isNumeric>Documents</Th>
                  <Th isNumeric>Passages</Th>
                </Tr>
              </Thead>
              <Tbody>
                {data.entities.map((entity) => (
                  <Tr key={entity.id}>
                    <Td className="max-w-md truncate" title={entity.name}>
                      <Link
                        to={`/entities/${entity.id}`}
                        state={{ listSearch }}
                        className="text-blue-600 hover:underline"
                      >
                        {entity.name}
                      </Link>
                    </Td>
                    <Td>
                      <EntityTypeBadge type={entity.entity_type} />
                    </Td>
                    <Td isNumeric>{entity.document_count}</Td>
                    <Td isNumeric>{entity.passage_count}</Td>
                  </Tr>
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
              // A stale link can point past the last page.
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
