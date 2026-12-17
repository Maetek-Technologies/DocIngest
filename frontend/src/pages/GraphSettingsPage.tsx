import { Alert, AlertIcon, Box, Spinner } from "@chakra-ui/react";
import { useQuery } from "@tanstack/react-query";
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
    </Box>
  );
}
