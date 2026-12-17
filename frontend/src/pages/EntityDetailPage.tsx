import { VStack } from "@chakra-ui/react";
import { Link, useLocation, useParams } from "react-router-dom";
import GraphPageGate from "../components/common/GraphPageGate";
import EntityDetails from "../components/entities/EntityDetails";

export default function EntityDetailPage() {
  const { id } = useParams<{ id: string }>();
  const { state } = useLocation();

  return (
    <GraphPageGate>
      <VStack spacing={6} align="stretch">
        <Link
          to={`/entities${state?.listSearch ?? ""}`}
          className="text-sm text-blue-600 hover:underline"
        >
          &larr; Back to entities
        </Link>
        <EntityDetails entityId={id!} />
      </VStack>
    </GraphPageGate>
  );
}
