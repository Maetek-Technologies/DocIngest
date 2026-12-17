import {
  Card,
  CardBody,
  CardHeader,
  Heading,
  ListItem,
  SimpleGrid,
  Spinner,
  Text,
  UnorderedList,
} from "@chakra-ui/react";
import { isAxiosError } from "axios";
import { Link } from "react-router-dom";
import { useEntity } from "../../hooks/useEntities";
import QueryErrorAlert from "../common/QueryErrorAlert";
import DetailField from "../documents/DetailField";
import EntityTypeBadge from "./EntityTypeBadge";

export default function EntityDetails({ entityId }: { entityId: string }) {
  const { data: entity, error } = useEntity(entityId);

  if (!entity) {
    if (!error) return <Spinner />;
    const notFound = isAxiosError(error) && error.response?.status === 404;
    return (
      <QueryErrorAlert
        error={error}
        fallback={notFound ? "Entity not found." : "Could not load this entity."}
      />
    );
  }

  return (
    <>
      <Heading size="md" className="break-words">
        {entity.name}
      </Heading>

      <Card size="sm">
        <CardBody>
          <SimpleGrid columns={3} spacing={4}>
            <DetailField label="Type">
              <EntityTypeBadge type={entity.entity_type} />
            </DetailField>
            <DetailField label="Documents">{entity.document_count}</DetailField>
            <DetailField label="Passages">{entity.passage_count}</DetailField>
          </SimpleGrid>
        </CardBody>
      </Card>

      <Card size="sm">
        <CardHeader>
          <Heading size="sm">Mentioned in</Heading>
        </CardHeader>
        <CardBody>
          {entity.documents.length ? (
            <UnorderedList spacing={1}>
              {entity.documents.map((doc) => (
                <ListItem key={doc.id} className="break-words">
                  <Link
                    to={`/documents/${doc.id}`}
                    className="text-blue-600 hover:underline"
                  >
                    {doc.source_ref}
                  </Link>
                </ListItem>
              ))}
            </UnorderedList>
          ) : (
            <Text className="text-gray-500">No documents found</Text>
          )}
        </CardBody>
      </Card>
    </>
  );
}
