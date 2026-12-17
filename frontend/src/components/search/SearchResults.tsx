import { Box, HStack, Text, VStack } from "@chakra-ui/react";
import type { SearchResponse } from "../../api/types";
import SearchResultCard from "./SearchResultCard";

interface SearchResultsProps {
  data: SearchResponse;
  reranked: boolean;
}

export default function SearchResults({ data, reranked }: SearchResultsProps) {
  if (data.results.length === 0) {
    return (
      <Text className="text-gray-500 text-center py-8">
        No results found
      </Text>
    );
  }

  // Raw BM25 scores are unbounded, so a percentage would be meaningless. They also
  // come back when the reranker is unavailable and the server skips reranking.
  const rawScores =
    data.search_mode === "bm25" &&
    (!reranked || data.results.some((r) => r.score > 1));

  return (
    <VStack spacing={3} align="stretch">
      <HStack className="text-xs text-gray-500" spacing={4}>
        <Text>{data.results.length} results</Text>
        <Text>{data.search_time_ms}ms</Text>
        <Text>~{data.query_tokens} query tokens</Text>
      </HStack>
      <Box>
        <VStack spacing={3} align="stretch">
          {data.results.map((result, i) => (
            <SearchResultCard
              key={i}
              result={result}
              rank={i + 1}
              rawScore={rawScores}
            />
          ))}
        </VStack>
      </Box>
    </VStack>
  );
}
