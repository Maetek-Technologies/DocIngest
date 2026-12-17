import type { ReactNode } from "react";
import { Alert, AlertIcon, Spinner } from "@chakra-ui/react";
import { Link } from "react-router-dom";
import { useApiKey } from "../../contexts/ApiKeyContext";
import { useAppConfig } from "../../hooks/useAppConfig";

/** Renders a graph page only when an API key is set and graph features are on. */
export default function GraphPageGate({ children }: { children: ReactNode }) {
  const { isSet } = useApiKey();
  const { graphRagEnabled, isLoading } = useAppConfig();

  if (isLoading) return <Spinner />;
  if (!graphRagEnabled) {
    return (
      <Alert status="info" borderRadius="md">
        <AlertIcon />
        Graph features are not enabled on this server.
      </Alert>
    );
  }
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
  return <>{children}</>;
}
