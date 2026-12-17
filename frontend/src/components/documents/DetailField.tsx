import type { ReactNode } from "react";
import { Box, Text } from "@chakra-ui/react";

interface DetailFieldProps {
  label: string;
  children: ReactNode;
}

export default function DetailField({ label, children }: DetailFieldProps) {
  return (
    <Box>
      <Text className="text-xs text-gray-500">{label}</Text>
      <Box className="text-sm">{children}</Box>
    </Box>
  );
}
