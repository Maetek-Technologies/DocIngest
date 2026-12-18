import { useState } from "react";
import {
  Badge,
  Button,
  Card,
  CardBody,
  HStack,
  Skeleton,
  SkeletonText,
  Tag,
  Text,
  VStack,
  Wrap,
  WrapItem,
} from "@chakra-ui/react";
import { Link } from "react-router-dom";
import type { CommunityMatch, GraphSearchResponse } from "../../api/types";
import { levelName } from "../../utils/communities";
import { apiErrorMessage } from "../../utils/errors";

// Roughly three lines of card text; shorter summaries never clamp.
const SUMMARY_TOGGLE_CHARS = 200;

interface CommunityMatchesProps {
  isPending: boolean;
  data?: GraphSearchResponse;
  /** null when none */
  error: unknown;
}

function CommunityMatchCard({ match }: { match: CommunityMatch }) {
  const [expanded, setExpanded] = useState(false);
  const more = match.entity_count - match.members.length;

  return (
    <Card size="sm">
      <CardBody>
        <HStack justify="space-between" className="mb-2">
          <HStack spacing={2}>
            <Link
              to={`/communities/${match.id}`}
              className="text-sm font-medium text-blue-600 hover:underline"
            >
              {match.title}
            </Link>
            <Badge variant="outline">{levelName(match.level)}</Badge>
            <Text className="text-xs text-gray-500">
              {match.entity_count} entities
            </Text>
          </HStack>
          <Badge colorScheme="green" variant="subtle">
            {`${(match.score * 100).toFixed(1)}%`}
          </Badge>
        </HStack>
        <Text
          className="text-sm"
          color="gray.700"
          noOfLines={expanded ? undefined : 3}
        >
          {match.summary}
        </Text>
        {match.summary.length > SUMMARY_TOGGLE_CHARS && (
          <Button
            variant="link"
            size="xs"
            colorScheme="blue"
            onClick={() => setExpanded(!expanded)}
          >
            {expanded ? "Show less" : "Show more"}
          </Button>
        )}
        {match.members.length > 0 && (
          <Wrap spacing={2} mt={2}>
            {match.members.map((m) => (
              <WrapItem key={m.id}>
                <Link to={`/entities/${m.id}`} title={m.entity_type}>
                  <Tag size="sm" variant="subtle" colorScheme="gray">
                    {m.name}
                  </Tag>
                </Link>
              </WrapItem>
            ))}
            {more > 0 && (
              <WrapItem>
                <Link
                  to={`/communities/${match.id}`}
                  className="text-xs text-blue-600 hover:underline"
                >
                  +{more} more
                </Link>
              </WrapItem>
            )}
          </Wrap>
        )}
      </CardBody>
    </Card>
  );
}

export default function CommunityMatches({
  isPending,
  data,
  error,
}: CommunityMatchesProps) {
  let body: React.ReactNode = null;
  if (isPending) {
    body = [0, 1, 2].map((i) => (
      <Card size="sm" key={i}>
        <CardBody>
          <Skeleton height="16px" width="60%" mb={3} />
          <SkeletonText noOfLines={3} spacing={2} />
        </CardBody>
      </Card>
    ));
  } else if (error) {
    const detail = apiErrorMessage(error, "");
    body = (
      <Text className="text-sm text-gray-500">
        Community search failed{detail ? `: ${detail}` : ""}
      </Text>
    );
  } else if (data && data.results.length === 0 && data.total_communities === 0) {
    body = (
      <Text className="text-sm text-gray-500">
        Communities haven't been built yet.{" "}
        <Link to="/communities" className="text-blue-600 hover:underline">
          Go to Communities
        </Link>
      </Text>
    );
  } else if (data && data.results.length === 0) {
    body = <Text className="text-sm text-gray-500">No matching communities</Text>;
  } else if (data) {
    body = data.results.map((m) => <CommunityMatchCard key={m.id} match={m} />);
  }

  return (
    <VStack spacing={3} align="stretch">
      <Text className="text-sm font-medium" color="gray.700">
        Community matches
      </Text>
      {body}
    </VStack>
  );
}
