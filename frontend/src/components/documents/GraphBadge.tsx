import { Badge, HStack, Icon } from "@chakra-ui/react";
import { FiAlertCircle } from "react-icons/fi";
import type { GraphStatus } from "../../api/types";

const BADGES: Record<
  NonNullable<GraphStatus>,
  { label: string; colorScheme: string }
> = {
  queued: { label: "queued", colorScheme: "purple" },
  building: { label: "building", colorScheme: "blue" },
  complete: { label: "built", colorScheme: "green" },
  failed: { label: "failed", colorScheme: "red" },
};
const PENDING = { label: "pending", colorScheme: "gray" };

interface GraphBadgeProps {
  status: GraphStatus;
  size?: "sm" | "md";
}

export default function GraphBadge({ status, size = "sm" }: GraphBadgeProps) {
  const { label, colorScheme } = status ? BADGES[status] : PENDING;
  return (
    <HStack spacing={1}>
      <Badge
        colorScheme={colorScheme}
        variant="subtle"
        fontSize={size === "md" ? "sm" : undefined}
      >
        {label}
      </Badge>
      {status === "failed" && (
        <Icon as={FiAlertCircle} color="red.500" boxSize={3} aria-hidden />
      )}
    </HStack>
  );
}
