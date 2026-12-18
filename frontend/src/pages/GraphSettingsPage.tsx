import { Alert, AlertIcon, Box, Spinner, Text } from "@chakra-ui/react";
import { useQuery } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import { getRelationshipSettings } from "../api/graphSettings";
import RelationshipSettingsForm from "../components/graph/RelationshipSettingsForm";
import { useAppConfig } from "../hooks/useAppConfig";
import { apiErrorMessage } from "../utils/errors";

export default function GraphSettingsPage() {
  const { graphRagEnabled, isLoading: configLoading } = useAppConfig();
  const { data, error } = useQuery({
    queryKey: ["relationshipSettings"],
    queryFn: getRelationshipSettings,
    enabled: graphRagEnabled,
  });

  if (configLoading) return <Spinner />;
  if (!graphRagEnabled) {
    return (
      <Alert status="info" borderRadius="md">
        <AlertIcon />
        Graph features are not enabled on this server.
      </Alert>
    );
  }
  if (error) {
    return (
      <Alert status="error" borderRadius="md">
        <AlertIcon />
        {apiErrorMessage(error, "Could not load the graph settings.")}
      </Alert>
    );
  }
  if (!data) return <Spinner />;

  return (
    <Box className="max-w-2xl">
      <RelationshipSettingsForm saved={data} />
      <Text mt={4} fontSize="sm" color="gray.600">
        New settings apply to graphs built from now on. To apply them to
        documents you already have, use <strong>Rebuild all graphs</strong> on
        the{" "}
        <Link to="/documents" className="underline">
          Documents
        </Link>{" "}
        page.
      </Text>
    </Box>
  );
}
