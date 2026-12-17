import { Alert, AlertIcon } from "@chakra-ui/react";
import { Link } from "react-router-dom";
import { isApiKeyRejected } from "../../utils/errors";

interface QueryErrorAlertProps {
  error: unknown;
  fallback: string;
}

/** Error from an API-key endpoint. A rejected key links to the page that fixes it. */
export default function QueryErrorAlert({ error, fallback }: QueryErrorAlertProps) {
  return (
    <Alert status="error" borderRadius="md">
      <AlertIcon />
      {isApiKeyRejected(error) ? (
        <>
          API key not accepted.{" "}
          <Link to="/config" className="ml-1 underline font-medium">
            Update it in Configuration
          </Link>
        </>
      ) : (
        fallback
      )}
    </Alert>
  );
}
