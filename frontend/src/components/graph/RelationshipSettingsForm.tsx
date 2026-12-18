import { useMemo, useState } from "react";
import {
  Alert,
  AlertIcon,
  Box,
  Button,
  Card,
  CardBody,
  CardHeader,
  Collapse,
  FormControl,
  FormHelperText,
  FormLabel,
  Heading,
  HStack,
  Input,
  ListItem,
  NumberDecrementStepper,
  NumberIncrementStepper,
  NumberInput,
  NumberInputField,
  NumberInputStepper,
  Select,
  Switch,
  Text,
  Textarea,
  UnorderedList,
  useToast,
  VStack,
} from "@chakra-ui/react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import {
  listServerModels,
  saveRelationshipSettings,
  testRelationshipSettings,
} from "../../api/graphSettings";
import type {
  RelationshipSettings,
  RelationshipSettingsUpdate,
  RelationshipTestResult,
} from "../../api/types";
import { apiErrorMessage } from "../../utils/errors";

const MODEL_FILTER_AT = 15;

function NumberField({
  label,
  value,
  min,
  max,
  onChange,
  help,
}: {
  label: string;
  value: number;
  min: number;
  max: number;
  onChange: (value: number) => void;
  help?: string;
}) {
  return (
    <FormControl>
      <FormLabel>{label}</FormLabel>
      <NumberInput
        size="sm"
        maxW="160px"
        value={value}
        min={min}
        max={max}
        onChange={(_, n) => onChange(Number.isNaN(n) ? min : n)}
      >
        <NumberInputField />
        <NumberInputStepper>
          <NumberIncrementStepper />
          <NumberDecrementStepper />
        </NumberInputStepper>
      </NumberInput>
      {help && <FormHelperText>{help}</FormHelperText>}
    </FormControl>
  );
}

export default function RelationshipSettingsForm({
  saved,
}: {
  saved: RelationshipSettings;
}) {
  const toast = useToast();
  const qc = useQueryClient();
  const [enabled, setEnabled] = useState(saved.enabled);
  const [baseUrl, setBaseUrl] = useState(saved.base_url);
  const [apiKey, setApiKey] = useState("");
  const [removeKey, setRemoveKey] = useState(false);
  const [model, setModel] = useState(saved.model);
  const [models, setModels] = useState<string[] | null>(null);
  const [modelFilter, setModelFilter] = useState("");
  const [thinking, setThinking] = useState(saved.thinking);
  const [concurrency, setConcurrency] = useState(saved.max_concurrency);
  const [timeout, setTimeoutSeconds] = useState(saved.timeout_seconds);
  const [maxTokens, setMaxTokens] = useState(saved.max_tokens);
  const [maxRetries, setMaxRetries] = useState(saved.max_retries);
  const [extraBody, setExtraBody] = useState(
    Object.keys(saved.extra_body).length
      ? JSON.stringify(saved.extra_body, null, 2)
      : ""
  );
  const [showAdvanced, setShowAdvanced] = useState(false);
  const [testResult, setTestResult] = useState<RelationshipTestResult | null>(
    null
  );

  const sameServer = baseUrl.trim() === saved.base_url;
  const keySaved = saved.api_key_set && sameServer && !removeKey;

  const extraBodyError = useMemo(() => {
    if (!extraBody.trim()) return null;
    try {
      const value = JSON.parse(extraBody);
      return value && typeof value === "object" && !Array.isArray(value)
        ? null
        : "Must be a JSON object";
    } catch {
      return "Not valid JSON";
    }
  }, [extraBody]);

  const keyForRequest = (): string | null => {
    if (apiKey.trim()) return apiKey.trim();
    if (removeKey) return "";
    return null;
  };

  const update = (): RelationshipSettingsUpdate => ({
    enabled,
    base_url: baseUrl.trim(),
    model,
    thinking,
    extra_body: extraBody.trim() ? JSON.parse(extraBody) : {},
    max_concurrency: concurrency,
    timeout_seconds: timeout,
    max_tokens: maxTokens,
    max_retries: maxRetries,
    api_key: keyForRequest(),
  });

  const loadModels = useMutation({
    mutationFn: () => listServerModels(baseUrl.trim(), keyForRequest()),
    onSuccess: (found) => {
      setModels(found);
      setModelFilter("");
      if (!found.length) {
        toast({ title: "The server lists no models", status: "warning" });
      } else if (!found.includes(model)) {
        setModel(found[0]);
      }
    },
    onError: (error) =>
      toast({
        title: "Could not load models",
        description: apiErrorMessage(error, "The server didn't answer."),
        status: "error",
        duration: 6000,
      }),
  });

  const test = useMutation({
    mutationFn: () => testRelationshipSettings(update()),
    onMutate: () => setTestResult(null),
    onSuccess: setTestResult,
    onError: (error) =>
      toast({
        title: "Test failed",
        description: apiErrorMessage(error, "The model didn't answer."),
        status: "error",
        duration: 8000,
      }),
  });

  const save = useMutation({
    mutationFn: () => saveRelationshipSettings(update()),
    onSuccess: (data) => {
      qc.setQueryData(["relationshipSettings"], data);
      setApiKey("");
      setRemoveKey(false);
      toast({
        title: "Settings saved",
        description: "New graph builds will use them.",
        status: "success",
      });
    },
    onError: (error) =>
      toast({
        title: "Could not save",
        description: apiErrorMessage(error, "Please try again."),
        status: "error",
        duration: 6000,
      }),
  });

  const options = useMemo(() => {
    const list = models ?? (model ? [model] : []);
    const withCurrent = model && !list.includes(model) ? [model, ...list] : list;
    const filter = modelFilter.trim().toLowerCase();
    return filter
      ? withCurrent.filter((m) => m === model || m.toLowerCase().includes(filter))
      : withCurrent;
  }, [models, model, modelFilter]);

  const canUseServer = /^https?:\/\/\S+$/.test(baseUrl.trim());
  const canRun = canUseServer && !!model && !extraBodyError;

  return (
    <Card>
      <CardHeader>
        <Heading size="md">Relationship extraction</Heading>
        <Text className="text-sm text-gray-500 mt-1">
          Use an AI model to find how entities are related. Without it, entities
          named in the same sentence are linked. Works with any OpenAI-compatible
          server, such as vLLM, Ollama or OpenRouter.
        </Text>
      </CardHeader>
      <CardBody>
        <VStack spacing={5} align="stretch">
          <FormControl display="flex" alignItems="center">
            <Switch
              id="llm-enabled"
              isChecked={enabled}
              onChange={(e) => setEnabled(e.target.checked)}
              mr={3}
            />
            <FormLabel htmlFor="llm-enabled" mb={0}>
              Use an AI model
            </FormLabel>
          </FormControl>

          <FormControl>
            <FormLabel>Server address</FormLabel>
            <Input
              size="sm"
              value={baseUrl}
              placeholder="http://my-server:8000/v1 or https://openrouter.ai/api/v1"
              onChange={(e) => {
                setBaseUrl(e.target.value);
                setModels(null);
              }}
            />
            <FormHelperText>The address that ends in /v1.</FormHelperText>
          </FormControl>

          <FormControl>
            <FormLabel>API key</FormLabel>
            <Input
              size="sm"
              type="password"
              autoComplete="off"
              value={apiKey}
              placeholder={keySaved ? "Saved. Leave blank to keep it." : "Optional"}
              onChange={(e) => setApiKey(e.target.value)}
            />
            <FormHelperText>
              Needed for OpenRouter. It is never shown again once saved.
              {saved.api_key_set && sameServer && (
                <>
                  {" "}
                  <Button
                    variant="link"
                    size="xs"
                    colorScheme="red"
                    onClick={() => {
                      setRemoveKey(!removeKey);
                      setApiKey("");
                    }}
                  >
                    {removeKey ? "Keep the saved key" : "Remove the saved key"}
                  </Button>
                </>
              )}
              {saved.api_key_set && !sameServer && !apiKey && (
                <> The saved key is only sent to the server it was saved for.</>
              )}
            </FormHelperText>
          </FormControl>

          <FormControl>
            <FormLabel>Model</FormLabel>
            <HStack align="start">
              <VStack align="stretch" flex={1} spacing={2}>
                {(models?.length ?? 0) > MODEL_FILTER_AT && (
                  <Input
                    size="sm"
                    aria-label="Filter models"
                    placeholder={`Filter ${models!.length} models`}
                    value={modelFilter}
                    onChange={(e) => setModelFilter(e.target.value)}
                  />
                )}
                <Select
                  size="sm"
                  aria-label="Model"
                  value={model}
                  placeholder={options.length ? undefined : "Load the server's models first"}
                  onChange={(e) => setModel(e.target.value)}
                  isDisabled={!options.length}
                >
                  {options.map((m) => (
                    <option key={m} value={m}>
                      {m}
                    </option>
                  ))}
                </Select>
              </VStack>
              <Button
                size="sm"
                onClick={() => loadModels.mutate()}
                isLoading={loadModels.isPending}
                isDisabled={!canUseServer}
              >
                Load models
              </Button>
            </HStack>
          </FormControl>

          <FormControl display="flex" alignItems="center">
            <Switch
              id="llm-thinking"
              isChecked={thinking}
              onChange={(e) => setThinking(e.target.checked)}
              mr={3}
            />
            <FormLabel htmlFor="llm-thinking" mb={0}>
              Let the model think first
            </FormLabel>
          </FormControl>
          <Text className="text-xs text-gray-500 -mt-3">
            Slower, but noticeably more accurate. Applies to models that support it.
          </Text>

          <NumberField
            label="Requests at a time"
            value={concurrency}
            min={1}
            max={64}
            onChange={setConcurrency}
            help="Per graph build. Lower it if the server rate-limits you."
          />

          <Box>
            <Button
              variant="link"
              size="sm"
              onClick={() => setShowAdvanced(!showAdvanced)}
            >
              {showAdvanced ? "Hide advanced settings" : "Advanced settings"}
            </Button>
            <Collapse in={showAdvanced} animateOpacity>
              <VStack spacing={4} align="stretch" className="mt-3">
                <NumberField
                  label="Timeout per passage (seconds)"
                  value={timeout}
                  min={10}
                  max={3600}
                  onChange={setTimeoutSeconds}
                />
                <NumberField
                  label="Retries per passage"
                  value={maxRetries}
                  min={0}
                  max={10}
                  onChange={setMaxRetries}
                  help="After a rate limit or a temporary server error, wait and try again. Test doesn't retry."
                />
                <NumberField
                  label="Maximum answer length (tokens)"
                  value={maxTokens}
                  min={256}
                  max={200000}
                  onChange={setMaxTokens}
                  help="Includes the model's thinking. Longer answers are discarded."
                />
                <FormControl isInvalid={!!extraBodyError}>
                  <FormLabel>Extra request fields (JSON)</FormLabel>
                  <Textarea
                    size="sm"
                    fontFamily="mono"
                    rows={4}
                    value={extraBody}
                    placeholder='{"top_p": 0.9}'
                    onChange={(e) => setExtraBody(e.target.value)}
                  />
                  <FormHelperText>
                    {extraBodyError ??
                      "Added to every request, overriding the fields above."}
                  </FormHelperText>
                </FormControl>
              </VStack>
            </Collapse>
          </Box>

          {enabled && !model && (
            <Alert status="info" borderRadius="md">
              <AlertIcon />
              Load the server's models and choose one before saving.
            </Alert>
          )}

          <HStack>
            <Button
              size="sm"
              onClick={() => test.mutate()}
              isLoading={test.isPending}
              isDisabled={!canRun}
            >
              Test
            </Button>
            <Button
              size="sm"
              colorScheme="blue"
              onClick={() => save.mutate()}
              isLoading={save.isPending}
              isDisabled={!!extraBodyError || (enabled && !canRun)}
            >
              Save
            </Button>
          </HStack>

          {testResult && (
            <Box className="text-sm" data-testid="test-result">
              <Text className="font-medium">
                Found {testResult.relationships.length}{" "}
                {testResult.relationships.length === 1
                  ? "relationship"
                  : "relationships"}{" "}
                in {(testResult.elapsed_ms / 1000).toFixed(1)} s
              </Text>
              <Text className="text-xs text-gray-500 mb-1">
                Sample: {testResult.sample_text}
              </Text>
              <UnorderedList>
                {testResult.relationships.map((r) => (
                  <ListItem key={`${r.source}|${r.relation_type}|${r.target}`}>
                    {r.source} <em>{r.relation_type}</em> {r.target}
                  </ListItem>
                ))}
              </UnorderedList>
            </Box>
          )}
        </VStack>
      </CardBody>
    </Card>
  );
}
