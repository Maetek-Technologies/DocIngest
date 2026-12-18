import { useEffect, useRef } from "react";
import {
  AlertDialog,
  AlertDialogBody,
  AlertDialogContent,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogOverlay,
  Button,
  HStack,
  Text,
  Tooltip,
  VStack,
  useDisclosure,
  useToast,
} from "@chakra-ui/react";
import { useQueryClient } from "@tanstack/react-query";
import { isAxiosError } from "axios";
import { FiRefreshCw } from "react-icons/fi";
import type { CommunityRebuildState } from "../../api/types";
import {
  useCommunityRebuildStatus,
  useRebuildCommunities,
} from "../../hooks/useCommunities";
import { formatRebuildStats, isRebuildActive } from "../../utils/communities";
import { formatDateTime, formatRelative } from "../../utils/dates";
import { apiErrorMessage } from "../../utils/errors";

export default function CommunityRebuildPanel() {
  const { data: status } = useCommunityRebuildStatus();
  const rebuild = useRebuildCommunities();
  const active = isRebuildActive(status?.status);
  const { isOpen, onOpen, onClose } = useDisclosure();
  const cancelRef = useRef<HTMLButtonElement>(null);
  const toast = useToast();
  const qc = useQueryClient();
  const previous = useRef<CommunityRebuildState | undefined>(undefined);

  // Tell the user when a rebuild they were watching finishes.
  useEffect(() => {
    const current = status?.status;
    if (status && isRebuildActive(previous.current)) {
      if (current === "complete") {
        toast({
          title: "Communities rebuilt",
          description: formatRebuildStats(status.last_stats),
          status: "success",
          duration: 8000,
          isClosable: true,
        });
        qc.invalidateQueries({ queryKey: ["communities"] });
        qc.invalidateQueries({ queryKey: ["community"] });
      } else if (current === "failed") {
        toast({
          title: "Community rebuild failed",
          description: status.error ?? undefined,
          status: "error",
          isClosable: true,
        });
      }
    }
    previous.current = current;
  }, [status?.status]); // eslint-disable-line react-hooks/exhaustive-deps

  const confirm = () =>
    rebuild.mutate(undefined, {
      onSuccess: () => {
        onClose();
        toast({ title: "Community rebuild queued", status: "info", duration: 3000 });
      },
      onError: (error) => {
        onClose();
        toast({
          title: "Could not rebuild communities",
          description: apiErrorMessage(error, "The request failed."),
          status:
            isAxiosError(error) && error.response?.status === 409
              ? "warning"
              : "error",
          isClosable: true,
        });
      },
    });

  const changed = status?.documents_changed ?? 0;
  const canRebuild = status?.can_rebuild ?? false;

  const button = (
    <Button
      size="sm"
      leftIcon={<FiRefreshCw />}
      isLoading={active || rebuild.isPending}
      loadingText={status?.status === "queued" ? "Queued…" : "Rebuilding…"}
      isDisabled={!canRebuild}
      onClick={onOpen}
    >
      Rebuild communities
    </Button>
  );

  return (
    <VStack align="stretch" spacing={1}>
      <HStack spacing={3} wrap="wrap">
        {status && !canRebuild ? (
          <Tooltip label={status.cannot_rebuild_reason ?? undefined}>
            <span>{button}</span>
          </Tooltip>
        ) : (
          button
        )}
        {status && !canRebuild && status.cannot_rebuild_reason && (
          <Text fontSize="sm" color="gray.600">
            {status.cannot_rebuild_reason}
          </Text>
        )}
        {status && (
          <Text fontSize="sm" color="gray.600">
            {status.last_rebuilt_at
              ? `Last rebuilt ${formatDateTime(status.last_rebuilt_at)} (${formatRelative(status.last_rebuilt_at)})`
              : "Communities have not been built yet."}
          </Text>
        )}
      </HStack>
      {changed > 0 && (
        <Text fontSize="sm" color="orange.600">
          {changed} document{changed === 1 ? "" : "s"} changed since the last
          rebuild
        </Text>
      )}
      {status?.status === "failed" && status.error && (
        <Text fontSize="sm" color="red.600">
          Last rebuild failed: {status.error}
        </Text>
      )}

      <AlertDialog isOpen={isOpen} leastDestructiveRef={cancelRef} onClose={onClose}>
        <AlertDialogOverlay>
          <AlertDialogContent>
            <AlertDialogHeader>Rebuild communities</AlertDialogHeader>
            <AlertDialogBody>
              Detect communities again from all entities and relationships. The
              current communities stay visible until the new set is ready, then
              they are replaced. This takes a few minutes on a large library.
            </AlertDialogBody>
            <AlertDialogFooter>
              <Button ref={cancelRef} onClick={onClose}>
                Cancel
              </Button>
              <Button
                colorScheme="blue"
                onClick={confirm}
                isLoading={rebuild.isPending}
                ml={3}
              >
                Rebuild
              </Button>
            </AlertDialogFooter>
          </AlertDialogContent>
        </AlertDialogOverlay>
      </AlertDialog>
    </VStack>
  );
}
