import { Alert, AlertIcon, VStack } from "@chakra-ui/react";
import { isAxiosError } from "axios";
import { Link } from "react-router-dom";
import { useApiKey } from "../contexts/ApiKeyContext";
import { useSearch, useSearchConfig } from "../hooks/useSearch";
import SearchForm from "../components/search/SearchForm";
import SearchResults from "../components/search/SearchResults";

function searchErrorMessage(error: unknown): string {
  if (isAxiosError(error)) {
    if (error.response?.status === 409) {
      return (
        "Your documents haven't been indexed for keyword search yet. Use Vector mode, " +
        "or ask an administrator to run scripts/reindex_hybrid.py."
      );
    }
    const detail = error.response?.data?.detail;
    if (typeof detail === "string") return `Search failed: ${detail}`;
  }
  return "Search failed. Please check your query and try again.";
}

export default function SearchPage() {
  const { isSet } = useApiKey();
  const search = useSearch();
  const { data: config } = useSearchConfig(isSet);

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

  return (
    <VStack spacing={6} align="stretch">
      <SearchForm
        onSearch={search.mutate}
        isLoading={search.isPending}
        config={config}
      />
      {search.data && (
        <SearchResults
          data={search.data}
          reranked={search.variables?.rerank ?? true}
        />
      )}
      {search.isError && (
        <Alert status="error" borderRadius="md">
          <AlertIcon />
          {searchErrorMessage(search.error)}
        </Alert>
      )}
    </VStack>
  );
}
