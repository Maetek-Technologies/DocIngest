import {
  Card,
  CardBody,
  CardHeader,
  Heading,
  ListItem,
  SimpleGrid,
  Spinner,
  Table,
  Tbody,
  Td,
  Text,
  Th,
  Thead,
  Tr,
  UnorderedList,
} from "@chakra-ui/react";
import { isAxiosError } from "axios";
import { Link } from "react-router-dom";
import { useCommunity } from "../../hooks/useCommunities";
import { levelName } from "../../utils/communities";
import QueryErrorAlert from "../common/QueryErrorAlert";
import DetailField from "../documents/DetailField";
import EntityTypeBadge from "../entities/EntityTypeBadge";

export default function CommunityDetails({ communityId }: { communityId: string }) {
  const { data: community, error } = useCommunity(communityId);

  if (!community) {
    if (!error) return <Spinner />;
    const notFound = isAxiosError(error) && error.response?.status === 404;
    return (
      <QueryErrorAlert
        error={error}
        fallback={notFound ? "Community not found." : "Could not load this community."}
      />
    );
  }

  const { parent, children, member_entities: members } = community;

  return (
    <>
      <Heading size="md" className="break-words">
        {community.title}
      </Heading>

      <Card size="sm">
        <CardBody>
          <SimpleGrid columns={3} spacing={4}>
            <DetailField label="Level">{levelName(community.level)}</DetailField>
            <DetailField label="Entities">{community.entity_count}</DetailField>
            <DetailField label="Part of">
              {parent ? (
                <Link
                  to={`/communities/${parent.id}`}
                  className="text-blue-600 hover:underline"
                >
                  {parent.title} ({levelName(parent.level)})
                </Link>
              ) : (
                "—"
              )}
            </DetailField>
          </SimpleGrid>
        </CardBody>
      </Card>

      <Card size="sm">
        <CardHeader>
          <Heading size="sm">Summary</Heading>
        </CardHeader>
        <CardBody>
          {community.summary ? (
            <Text whiteSpace="pre-wrap">{community.summary}</Text>
          ) : (
            <Text className="text-gray-500">No summary</Text>
          )}
        </CardBody>
      </Card>

      <Card size="sm">
        <CardHeader>
          <Heading size="sm">Members ({members.length})</Heading>
        </CardHeader>
        <CardBody className="p-0">
          {members.length ? (
            <Table size="sm">
              <Thead>
                <Tr>
                  <Th>Name</Th>
                  <Th>Type</Th>
                  <Th isNumeric>Documents</Th>
                </Tr>
              </Thead>
              <Tbody>
                {members.map((entity) => (
                  <Tr key={entity.id}>
                    <Td className="max-w-md truncate" title={entity.name}>
                      <Link
                        to={`/entities/${entity.id}`}
                        className="text-blue-600 hover:underline"
                      >
                        {entity.name}
                      </Link>
                    </Td>
                    <Td>
                      <EntityTypeBadge type={entity.entity_type} />
                    </Td>
                    <Td isNumeric>{entity.document_count}</Td>
                  </Tr>
                ))}
              </Tbody>
            </Table>
          ) : (
            <Text className="p-4 text-gray-500">No members found</Text>
          )}
        </CardBody>
      </Card>

      {children.length > 0 && (
        <Card size="sm">
          <CardHeader>
            <Heading size="sm">
              Smaller communities ({levelName(community.level + 1)})
            </Heading>
          </CardHeader>
          <CardBody>
            <UnorderedList spacing={1}>
              {children.map((child) => (
                <ListItem key={child.id} className="break-words">
                  <Link
                    to={`/communities/${child.id}`}
                    className="text-blue-600 hover:underline"
                  >
                    {child.title}
                  </Link>
                  <Text as="span" className="text-gray-500">
                    {" "}
                    · {child.entity_count} entities
                  </Text>
                </ListItem>
              ))}
            </UnorderedList>
          </CardBody>
        </Card>
      )}
    </>
  );
}
