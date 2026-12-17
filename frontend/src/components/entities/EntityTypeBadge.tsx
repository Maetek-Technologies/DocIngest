import { Badge } from "@chakra-ui/react";
import type { EntityType } from "../../api/types";

const colors: Record<EntityType, string> = {
  person: "blue",
  organization: "purple",
  location: "green",
  date: "gray",
  event: "orange",
  product: "teal",
  concept: "cyan",
  other: "gray",
};

export default function EntityTypeBadge({ type }: { type: EntityType }) {
  return <Badge colorScheme={colors[type]}>{type}</Badge>;
}
