// Health
export interface HealthCheck {
  status: "healthy" | "degraded";
  checks: {
    mongodb: "ok" | "error";
    qdrant: "ok" | "error";
    redis: "ok" | "error";
    minio: "ok" | "error";
  };
}

// Documents
export type DocumentStatus =
  | "pending"
  | "converting"
  | "converted"
  | "chunking"
  | "complete"
  | "failed";

export type ContentType = "pdf" | "html" | "docx" | "txt" | "md";
export type SourceType = "url" | "upload" | "batch" | "watch";

export type GraphStatus = "queued" | "building" | "complete" | "failed" | null;

export interface DocumentResponse {
  id: string;
  tenant_id: string;
  source_type: SourceType;
  source_ref: string;
  content_type: ContentType;
  status: DocumentStatus;
  error: string | null;
  error_type: string | null;
  error_stage: string | null;
  file_size_bytes: number;
  chunk_count: number;
  graph_status: GraphStatus;
  entity_count: number;
  relationship_count: number;
  graph_built_at: string | null;
  version: number;
  created_at: string;
  updated_at: string;
}

export interface DocumentListResponse {
  documents: DocumentResponse[];
  total: number;
  page: number;
  per_page: number;
}

export interface DocumentListParams {
  status?: string;
  content_type?: string;
  page?: number;
  per_page?: number;
  sort?: string;
  order?: "asc" | "desc";
}

export interface UploadResponse {
  id: string;
  status: string;
  existing?: boolean;
}

export interface UrlIngestRequest {
  url: string;
  force?: boolean;
  chunk_size?: number;
  chunk_overlap?: number;
  chunking_strategy?: string;
}

export interface BatchUrlRequest {
  urls: string[];
  force?: boolean;
}

export interface BatchUrlResult {
  url: string;
  id?: string;
  status: string;
  error?: string;
}

export interface BatchUrlResponse {
  results: BatchUrlResult[];
}

export interface DeleteResponse {
  id: string;
  status: "deleted";
}

export interface ReprocessResponse {
  id: string;
  status: string;
  version: number;
}

export interface RebuildGraphResponse {
  id: string;
  graph_status: "queued";
}

export interface RebuildAllGraphsResponse {
  queued: number;
  in_progress: number;
  not_ready: number;
}

// App config
export interface AppConfig {
  graph_rag_enabled: boolean;
  /** Server version, e.g. "1.1.0" ("unknown" if the package metadata is missing). */
  version: string;
}

// Search
export type SearchMode = "vector" | "bm25" | "hybrid";

export interface SearchConfig {
  hybrid_enabled: boolean;
  hybrid_alpha: number;
}

export interface SearchFilters {
  content_type?: string[];
  source_ref?: string;
}

export interface SearchRequest {
  query: string;
  limit?: number;
  filters?: SearchFilters;
  rerank?: boolean;
  search_mode?: SearchMode;
  hybrid_alpha?: number;
}

export interface SearchResult {
  chunk_text: string;
  score: number;
  doc_id: string;
  source_ref: string;
  content_type: string;
  heading_chain: string[];
  chunk_index: number;
}

export interface SearchResponse {
  results: SearchResult[];
  query_tokens: number;
  search_time_ms: number;
  search_mode: SearchMode;
}

// Auth
export type UserRole = "admin" | "viewer";

export interface LoginResponse {
  access_token: string;
  token_type: string;
  user: UserResponse;
}

export interface UserResponse {
  id: string;
  username: string;
  role: UserRole;
  created_at: string;
}

export interface CreateUserRequest {
  username: string;
  password: string;
  role: UserRole;
}

export interface UpdateUserRequest {
  password?: string;
  role?: UserRole;
}

export interface AuthStatus {
  has_users: boolean;
}

// Logs
export interface LogEntry {
  id: string;
  level: string;
  event: string;
  component: string;
  created_at: string;
  trace_id?: string;
  doc_id?: string;
  tenant_id?: string;
  user_id?: string;
  details?: Record<string, unknown>;
  error?: string;
}

export interface LogListResponse {
  logs: LogEntry[];
  total: number;
  page: number;
  per_page: number;
}

export interface LogListParams {
  level?: string;
  component?: string;
  trace_id?: string;
  doc_id?: string;
  start_time?: string;
  end_time?: string;
  page?: number;
  per_page?: number;
}

// API Keys
export interface ApiKeyEntry {
  id: string;
  key_prefix: string;
  tenant_id: string;
  tenant_name: string;
  rate_limit: number;
  enabled: boolean;
  created_at: string;
}

export interface CreateApiKeyRequest {
  tenant_id: string;
  tenant_name: string;
  rate_limit: number;
}

export interface CreateApiKeyResponse extends ApiKeyEntry {
  api_key: string;
}

export interface UpdateApiKeyRequest {
  tenant_name?: string;
  rate_limit?: number;
  enabled?: boolean;
}

// Billing & Usage
export interface UsageSummary {
  period_start: string;
  events: Record<string, number>;
}

export interface PlanLimits {
  ingest: number | null;
  search: number | null;
  graph_build: number | null;
}

export type PlanTier = "free" | "starter" | "pro";

export interface Plan {
  tier: PlanTier;
  name: string;
  price_cents: number;
  limits: PlanLimits;
}

export type SubscriptionStatus = "active" | "past_due" | "canceled";

export interface SubscriptionResponse {
  plan: Plan;
  status: SubscriptionStatus;
  current_period_start: string;
  updated_at: string | null;
}

export interface BillingConfig {
  enabled: boolean;
}

export interface CheckoutResponse {
  checkout_url: string;
  session_id: string;
}

export interface PortalResponse {
  portal_url: string;
}

// Mirrors EntityType in src/docingest/models/graph.py.
export const ENTITY_TYPES = [
  "person",
  "organization",
  "location",
  "date",
  "event",
  "product",
  "concept",
  "other",
] as const;
export type EntityType = (typeof ENTITY_TYPES)[number];

export interface EntitySummary {
  id: string;
  name: string;
  entity_type: EntityType;
  document_count: number;
  passage_count: number;
}

export interface EntityListParams {
  page: number;
  per_page: number;
  q?: string;
  entity_type?: EntityType;
  exclude_type?: EntityType;
  sort?: "name" | "documents";
  include_ids?: boolean;
}

export interface EntityListResponse {
  entities: EntitySummary[];
  total: number;
  page: number;
  per_page: number;
}

export interface EntityDetail extends EntitySummary {
  documents: { id: string; source_ref: string }[];
}

export interface RelationshipSettings {
  enabled: boolean;
  base_url: string;
  model: string;
  thinking: boolean;
  extra_body: Record<string, unknown>;
  max_concurrency: number;
  timeout_seconds: number;
  max_tokens: number;
  max_retries: number;
  api_key_set: boolean;
}

export type RelationshipSettingsUpdate = Omit<RelationshipSettings, "api_key_set"> & {
  // null keeps the saved key, "" removes it.
  api_key: string | null;
};

export interface RelationshipTestResult {
  relationships: {
    source: string;
    target: string;
    relation_type: string;
    description: string;
  }[];
  elapsed_ms: number;
  sample_text: string;
}

export interface CommunitySummary {
  id: string;
  level: number;
  title: string;
  summary: string;
  entity_count: number;
  child_count: number;
  parent_community_id: string | null;
  child_community_ids: string[];
  created_at: string;
  updated_at: string;
}

export interface CommunityListParams {
  page: number;
  per_page: number;
  level?: number;
  parent_id?: string;
  sort?: "title" | "size";
  min_entities?: number;
}

export interface CommunityListResponse {
  communities: CommunitySummary[];
  total: number;
  page: number;
  per_page: number;
}

export interface CommunityRef {
  id: string;
  title: string;
  level: number;
  entity_count: number;
}

export interface CommunityDetail extends Omit<CommunitySummary, "child_count"> {
  entity_ids: string[];
  member_entities: EntitySummary[];
  parent: CommunityRef | null;
  children: CommunityRef[];
}

export type CommunityRebuildState =
  | "never"
  | "queued"
  | "running"
  | "complete"
  | "failed";

export interface CommunityRebuildStatus {
  status: CommunityRebuildState;
  requested_at: string | null;
  started_at: string | null;
  finished_at: string | null;
  last_rebuilt_at: string | null;
  last_stats: Record<string, number>;
  error: string | null;
  documents_changed: number;
  can_rebuild: boolean;
  cannot_rebuild_reason: string | null;
}

export interface CommunityRebuildQueued {
  status: "queued";
  build_id: string;
}

// Graph search (POST /v1/graph/search)
export interface GraphSearchRequest {
  query: string;
  limit?: number;
  filter_matches?: boolean;
  member_limit?: number;
  min_score?: number;
}

export interface CommunityMember {
  id: string;
  name: string;
  entity_type: EntityType;
  document_count: number;
  passage_count: number;
}

export interface CommunityMatch {
  id: string;
  title: string;
  summary: string;
  level: number;
  score: number;
  entity_ids: string[];
  entity_count: number;
  members: CommunityMember[];
}

export interface GraphSearchResponse {
  results: CommunityMatch[];
  query_tokens: number;
  search_time_ms: number;
  total_communities: number;
}
