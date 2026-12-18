import { VStack } from "@chakra-ui/react";
import CommunityRebuildPanel from "../components/communities/CommunityRebuildPanel";
import CommunityTree from "../components/communities/CommunityTree";
import GraphPageGate from "../components/common/GraphPageGate";

export default function CommunitiesPage() {
  return (
    <GraphPageGate>
      <VStack spacing={4} align="stretch">
        <CommunityRebuildPanel />
        <CommunityTree />
      </VStack>
    </GraphPageGate>
  );
}
