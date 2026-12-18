import { useState } from "react";
import {
  Box,
  Button,
  Card,
  CardBody,
  Checkbox,
  FormControl,
  FormLabel,
  HStack,
  Input,
  Select,
  Slider,
  SliderFilledTrack,
  SliderThumb,
  SliderTrack,
  Switch,
  Text,
  VStack,
} from "@chakra-ui/react";
import type { SearchConfig, SearchMode, SearchRequest } from "../../api/types";

interface SearchFormProps {
  onSearch: (request: SearchRequest) => void;
  isLoading: boolean;
  /** Undefined while loading or unavailable: the mode selector stays hidden. */
  config?: SearchConfig;
  /** Shown only when provided (graph features on). */
  communityContext?: { checked: boolean; onChange: (checked: boolean) => void };
}

export default function SearchForm({
  onSearch,
  isLoading,
  config,
  communityContext,
}: SearchFormProps) {
  const [query, setQuery] = useState("");
  const [limit, setLimit] = useState(10);
  const [contentType, setContentType] = useState("");
  const [rerank, setRerank] = useState(true);
  const [mode, setMode] = useState<SearchMode>("vector");
  // null until the user moves the slider, so the server default applies.
  const [alphaOverride, setAlphaOverride] = useState<number | null>(null);

  const hybridEnabled = config?.hybrid_enabled ?? false;
  const alpha = alphaOverride ?? config?.hybrid_alpha ?? 0.7;
  const vectorPercent = Math.round(alpha * 100);

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    if (!query.trim()) return;
    const request: SearchRequest = {
      query: query.trim(),
      limit,
      rerank,
    };
    if (contentType) {
      request.filters = { content_type: [contentType] };
    }
    if (hybridEnabled) {
      request.search_mode = mode;
      if (mode === "hybrid") request.hybrid_alpha = alpha;
    }
    onSearch(request);
  };

  return (
    <Card size="sm">
      <CardBody>
        <form onSubmit={handleSubmit}>
          <VStack spacing={4} align="stretch">
            <FormControl>
              <FormLabel className="text-sm">Search Query</FormLabel>
              <Input
                placeholder="Enter your search query..."
                value={query}
                onChange={(e) => setQuery(e.target.value)}
              />
            </FormControl>
            <HStack spacing={4}>
              {hybridEnabled && (
                <FormControl w="160px">
                  <FormLabel className="text-xs">Search Mode</FormLabel>
                  <Select
                    size="sm"
                    value={mode}
                    onChange={(e) => setMode(e.target.value as SearchMode)}
                  >
                    <option value="vector">Vector</option>
                    <option value="bm25">Keyword (BM25)</option>
                    <option value="hybrid">Hybrid</option>
                  </Select>
                </FormControl>
              )}
              <FormControl w="120px">
                <FormLabel className="text-xs">Limit</FormLabel>
                <Select
                  size="sm"
                  value={limit}
                  onChange={(e) => setLimit(Number(e.target.value))}
                >
                  <option value={5}>5</option>
                  <option value={10}>10</option>
                  <option value={20}>20</option>
                  <option value={50}>50</option>
                </Select>
              </FormControl>
              <FormControl w="140px">
                <FormLabel className="text-xs">Content Type</FormLabel>
                <Select
                  size="sm"
                  value={contentType}
                  onChange={(e) => setContentType(e.target.value)}
                >
                  <option value="">All</option>
                  <option value="pdf">PDF</option>
                  <option value="html">HTML</option>
                  <option value="docx">DOCX</option>
                  <option value="txt">TXT</option>
                  <option value="md">Markdown</option>
                </Select>
              </FormControl>
              <Box className="pt-5">
                <Checkbox
                  isChecked={rerank}
                  onChange={(e) => setRerank(e.target.checked)}
                  size="sm"
                >
                  Rerank
                </Checkbox>
              </Box>
              {communityContext && (
                <HStack className="pt-5" spacing={2}>
                  <Switch
                    id="include-community-context"
                    size="sm"
                    isChecked={communityContext.checked}
                    onChange={(e) => communityContext.onChange(e.target.checked)}
                  />
                  <FormLabel
                    htmlFor="include-community-context"
                    mb={0}
                    fontSize="sm"
                  >
                    Include community context
                  </FormLabel>
                </HStack>
              )}
            </HStack>
            {hybridEnabled && mode === "hybrid" && (
              <Box maxW="400px">
                <HStack justify="space-between" className="text-xs">
                  <Text>Keyword {100 - vectorPercent}%</Text>
                  <Text>Vector {vectorPercent}%</Text>
                </HStack>
                {/* The thumb is inset so it stays inside the track at 0 and 1. */}
                <Box px={2}>
                  <Slider
                    aria-label="Hybrid weighting, from keyword to vector"
                    aria-valuetext={`${vectorPercent}% vector`}
                    min={0}
                    max={1}
                    step={0.05}
                    value={alpha}
                    onChange={setAlphaOverride}
                  >
                    <SliderTrack>
                      <SliderFilledTrack />
                    </SliderTrack>
                    <SliderThumb />
                  </Slider>
                </Box>
              </Box>
            )}
            <Button
              type="submit"
              colorScheme="blue"
              isLoading={isLoading}
              isDisabled={!query.trim()}
            >
              Search
            </Button>
          </VStack>
        </form>
      </CardBody>
    </Card>
  );
}
