import {
  AlertDialog,
  AlertDialogBody,
  AlertDialogContent,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogOverlay,
  Button,
  Text,
  useDisclosure,
  useToast,
} from "@chakra-ui/react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useRef } from "react";
import { FiShare2 } from "react-icons/fi";
import { getDocumentStats, rebuildAllGraphs } from "../../api/documents";
import type { RebuildAllGraphsResponse } from "../../api/types";
import { apiErrorMessage } from "../../utils/errors";

function plural(n: number, word: string): string {
  return `${n} ${word}${n === 1 ? "" : "s"}`;
}

function resultDetails(res: RebuildAllGraphsResponse): string | undefined {
  const parts = [];
  if (res.in_progress) parts.push(`${res.in_progress} already queued or building`);
  if (res.not_ready) parts.push(`${res.not_ready} not fully processed`);
  return parts.length ? `Skipped: ${parts.join(", ")}.` : undefined;
}

export default function RebuildAllGraphsButton() {
  const { isOpen, onOpen, onClose } = useDisclosure();
  const cancelRef = useRef<HTMLButtonElement>(null);
  const toast = useToast();
  const qc = useQueryClient();

  const { data: counts } = useQuery({
    queryKey: ["documentStats"],
    queryFn: getDocumentStats,
    enabled: isOpen,
  });
  const complete = counts?.complete;

  const rebuild = useMutation({
    mutationFn: rebuildAllGraphs,
    onSuccess: (res) => {
      toast({
        title: res.queued
          ? `Queued ${plural(res.queued, "graph build")}`
          : "No graph builds queued",
        description: resultDetails(res),
        status: res.queued ? "info" : "warning",
        duration: 5000,
        isClosable: true,
      });
      onClose();
    },
    onError: (error) => {
      toast({
        title: "Could not rebuild the graphs",
        description: apiErrorMessage(error, "The request failed."),
        status: "error",
        duration: 6000,
        isClosable: true,
      });
    },
    onSettled: () =>
      Promise.all([
        qc.invalidateQueries({ queryKey: ["documents"] }),
        qc.invalidateQueries({ queryKey: ["document"] }),
      ]),
  });

  return (
    <>
      <Button size="sm" leftIcon={<FiShare2 />} variant="outline" onClick={onOpen}>
        Rebuild all graphs
      </Button>
      <AlertDialog
        isOpen={isOpen}
        leastDestructiveRef={cancelRef}
        onClose={onClose}
      >
        <AlertDialogOverlay>
          <AlertDialogContent>
            <AlertDialogHeader>Rebuild all graphs</AlertDialogHeader>
            <AlertDialogBody>
              <Text>
                Extract entities and relationships again for{" "}
                {complete === undefined
                  ? "every processed document"
                  : `all ${plural(complete, "processed document")}`}
                , using the current Graph Settings. Documents with a build
                already queued or running are skipped.
              </Text>
              <Text mt={3} fontSize="sm" color="gray.600">
                With an AI model this can take hours, and on a paid service
                every passage is a paid request.
              </Text>
            </AlertDialogBody>
            <AlertDialogFooter>
              <Button ref={cancelRef} onClick={onClose}>
                Cancel
              </Button>
              <Button
                colorScheme="blue"
                onClick={() => rebuild.mutate()}
                isLoading={rebuild.isPending}
                isDisabled={complete === 0}
                ml={3}
              >
                Rebuild
              </Button>
            </AlertDialogFooter>
          </AlertDialogContent>
        </AlertDialogOverlay>
      </AlertDialog>
    </>
  );
}
