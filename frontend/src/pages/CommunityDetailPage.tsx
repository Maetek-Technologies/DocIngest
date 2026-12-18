import { VStack } from "@chakra-ui/react";
import { Link, useLocation, useParams } from "react-router-dom";
import GraphPageGate from "../components/common/GraphPageGate";
import CommunityDetails from "../components/communities/CommunityDetails";

export default function CommunityDetailPage() {
  const { id } = useParams<{ id: string }>();
  const { state } = useLocation();

  return (
    <GraphPageGate>
      <VStack spacing={6} align="stretch">
        <Link
          to={`/communities${state?.listSearch ?? ""}`}
          className="text-sm text-blue-600 hover:underline"
        >
          &larr; Back to communities
        </Link>
        <CommunityDetails key={id} communityId={id!} />
      </VStack>
    </GraphPageGate>
  );
}
