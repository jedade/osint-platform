// Shared API types — kept in sync with backend Pydantic DTOs.
// auth-service/auth_service/dtos/*

export interface LoginRequest {
  email: string;
  password: string;
  device_fingerprint?: string;
  device_label?: string;
}

export interface LoginSuccessResponse {
  access_token: string;
  refresh_token: string;
  token_type: "Bearer";
  access_expires_in: number;
  refresh_expires_in: number;
  aal: "AAL1" | "AAL2";
  session_id: string;
}

export interface MFAChallengeResponse {
  mfa_required: true;
  mfa_token: string;
  expires_in: number;
  method: "email" | "totp";
}

export type LoginResponse = LoginSuccessResponse | MFAChallengeResponse;

export interface MFAVerifyRequest {
  mfa_token: string;
  code: string;
}

export interface RegisterRequest {
  email: string;
  password: string;
  full_name: string;
  organization_name?: string;
  // Honeypot field — always sent empty by the real SPA. If present and
  // non-empty, the backend silently 201s without writing to the DB.
  company_url?: string;
}

export interface RegisterResponse {
  user_id: string;
  message: string;
}

export interface RefreshRequest {
  refresh_token: string;
}

export interface RefreshResponse {
  access_token: string;
  refresh_token: string;
  token_type: "Bearer";
  access_expires_in: number;
  refresh_expires_in: number;
  aal: "AAL1" | "AAL2";
}

export interface ApiErrorBody {
  detail?: string | { msg?: string; type?: string }[];
  error_code?: string;
  request_id?: string;
}

// Mirrors iam_service.dtos.user.MeResponseDTO
export interface MeUser {
  id: string;
  email: string;
  full_name: string;
  avatar_url: string | null;
  phone: string | null;
  locale: string;
  timezone: string;
  last_active_at: string | null;
}

export interface MeOrgContext {
  id: string;
  name: string;
  slug: string;
  role_slug: string;
  permissions: string[];
  policy_signed: boolean;
  policy_version: string | null;
  needs_resign: boolean;
}

export interface Me {
  user: MeUser;
  is_platform_admin: boolean;
  active_organization: MeOrgContext | null;
  available_organization_ids: string[];
}

// Helper: most screens just want the active org id.
export function activeOrgId(me: Me | null): string | null {
  return me?.active_organization?.id ?? null;
}

// ---- User self-service ----------------------------------------------------

export interface UserUpdateRequest {
  full_name?: string;
  avatar_url?: string;
  phone?: string;
  locale?: string;
  timezone?: string;
}

// ---- Organization ---------------------------------------------------------

export interface OrganizationDTO {
  id: string;
  name: string;
  slug: string;
  legal_name: string | null;
  industry: string | null;
  size: string | null;
  country: string | null;
  legal_identifier: string | null;
  vat_number: string | null;
  address_line1: string | null;
  address_line2: string | null;
  postal_code: string | null;
  city: string | null;
  website: string | null;
  description: string | null;
  plan: string;
  created_at: string;
}

export interface OrganizationUpdateRequest {
  name?: string;
  legal_name?: string;
  industry?: string;
  size?: string;
  country?: string;
  legal_identifier?: string;
  vat_number?: string;
  address_line1?: string;
  address_line2?: string;
  postal_code?: string;
  city?: string;
  website?: string;
  description?: string;
}

// ---- Audit ----------------------------------------------------------------

export interface AuditEntryDTO {
  id: string;
  organization_id: string;
  actor_user_id: string | null;
  actor_email: string | null;
  action: string;
  target_type: string | null;
  target_id: string | null;
  ip_address: string | null;
  user_agent: string | null;
  created_at: string;
  payload_json: Record<string, unknown> | null;
}

// ---- Invitations ----------------------------------------------------------

export interface InvitationAcceptRequest {
  token: string;
}

// Mirrors iam_service.api.invitations._InvitationIssued
// Returned ONCE after POST /orgs/{id}/invitations — the SPA shows accept_url
// as a fallback when the email delivery fails silently.
export interface InvitationIssuedResponse {
  invitation_id: string;
  token: string;
  accept_url: string;
}

// ===========================================================================
// OSINT Orchestrator DTOs
// Mirrors services/osint-orchestrator/osint_orchestrator/dtos/*.py
// ===========================================================================

// ---- Engine catalogue -----------------------------------------------------

export interface FamilyDTO {
  slug: string;
  name: string;
  description: string | null;
  enabled: boolean;
}

export interface ToolMetaDTO {
  slug: string;
  name: string;
  publisher: string;
  free: boolean;
  passive: boolean;
  // Optional catalogue metadata — null on first-party services that aren't
  // OSS projects (e.g. Cloudflare/Google DoH have no GitHub repo).
  description?: string | null;
  homepage_url?: string | null;
  repository_url?: string | null;
  license?: string | null;
  maintenance_status?: string | null; // "active" | "maintenance" | "deprecated"
  last_update?: string | null;        // ISO date string
}

export interface EngineDTO {
  slug: string;
  family_slug: string;
  name: string;
  description: string | null;
  version: string;
  status: string; // "stable" | "beta" | ...
  passive_only: boolean;
  target_types: string[]; // "domain" | "ip" | "email" | ...
  tools: ToolMetaDTO[];
  output_schema: Record<string, unknown>;
  created_at: string;
}

// ---- Targets --------------------------------------------------------------

export interface TargetDTO {
  id: string;
  org_id: string;
  type: string;
  value: string;
  tags: string[];
  created_by: string;
  created_at: string;
}

export interface TargetCreateRequest {
  type: string;
  value: string;
  tags?: string[];
}

// ---- Scans ----------------------------------------------------------------

// Mirrors services/osint-orchestrator/osint_orchestrator/db/models.py
// — note the asymmetry: a scan goes "completed" but a single run goes "done".
export type ScanStatus =
  | "queued"
  | "running"
  | "aggregating"
  | "verifying"
  | "completed"
  | "failed"
  | "cancelled";
export type ScanRunStatus =
  | "queued"
  | "running"
  | "done"
  | "failed"
  | "skipped";

export interface ScanCreateRequest {
  target_id: string;
  profile?: string; // "quick" | "standard" | "deep"
  engine_slugs: string[];
}

export interface ScanCreatedDTO {
  scan_id: string;
  status: ScanStatus;
  engine_count: number;
}

export interface ScanDTO {
  id: string;
  org_id: string;
  target_id: string;
  profile: string;
  status: ScanStatus;
  requested_engine_slugs: string[];
  requested_by: string;
  requested_at: string;
  started_at: string | null;
  finished_at: string | null;
  error_summary: string | null;
}

export interface ScanRunDTO {
  id: string;
  scan_id: string;
  engine_slug: string;
  status: ScanRunStatus;
  started_at: string | null;
  finished_at: string | null;
  duration_ms: number | null;
  normalized_output_json: Record<string, unknown> | null;
  tools_called_json: unknown[] | null;
  error_msg: string | null;
}

export interface ScanDetailDTO {
  scan: ScanDTO;
  runs: ScanRunDTO[];
}

// ---- DNS engine output (recon.dns) ----------------------------------------
// Mirrors libs/osint-common/osint_common/engines/recon/dns/schema.py

export type DnsRecordType = "A" | "AAAA" | "MX" | "NS" | "TXT" | "CNAME" | "SOA" | "CAA";
export type TxtKind = "spf" | "dkim" | "dmarc" | "mta_sts" | "other";

export interface DnsRecord {
  type: DnsRecordType;
  value: string;
  ttl: number | null;
}

export interface TxtParsed {
  kind: TxtKind;
  raw: string;
  parsed: Record<string, unknown>;
}

export interface DnsOutput {
  target: string;
  records: DnsRecord[];
  txt_analysis: TxtParsed[];
  queried_at: string;
  resolvers_used: string[];
  // key is "TYPE:value-lowercased"; value is the list of tool slugs that returned it
  concordance: Record<string, string[]>;
}

// ---- AI report + chat -----------------------------------------------------

export interface CitationDTO {
  marker: string; // "src_1" | "ref_dmarc_2" | "web_3"
  source_type: string; // "scan_run" | "knowledge" | "web"
  source_id: string;
  label: string;
  url?: string | null; // external link (knowledge / web); null for scan_run
}

export interface ReportDTO {
  id: string;
  scan_id: string;
  format: string;
  body_md: string;
  exec_summary_md: string | null;
  citations_json: CitationDTO[];
  provider: string | null;
  model: string | null;
  prompt_version: string | null;
  generated_at: string;
  regenerated_at: string | null;
}

export interface ReportStatusDTO {
  scan_id: string;
  ready: boolean;
  reason: string | null;
}

export type ChatRole = "user" | "assistant";

export interface ChatMessageDTO {
  id: string;
  scan_id: string;
  user_id: string | null;
  role: ChatRole;
  content_md: string;
  provider: string | null;
  model: string | null;
  prompt_version: string | null;
  latency_ms: number | null;
  created_at: string;
}

export interface ChatSendRequest {
  message: string;
}

export interface ChatSendResponse {
  user_message: ChatMessageDTO;
  assistant_message: ChatMessageDTO;
}

// ---- Security score -------------------------------------------------------

export type ScoreGrade = "A+" | "A" | "B" | "C" | "D" | "F";

export interface ScorePenalty {
  signal_id: string;
  topic: string;
  category: string;
  severity: "critical" | "high" | "medium" | "ok" | "info";
  penalty: number;
  note_fr: string;
  note_en: string;
}

export interface ScoreCategoryBreakdown {
  score: number;
  penalty_count: number;
}

export interface ScanScoreDTO {
  id: string;
  scan_id: string;
  target_id: string;
  total: number; // 0..100
  grade: ScoreGrade;
  breakdown_json: Record<string, ScoreCategoryBreakdown>;
  penalties_json: ScorePenalty[];
  rubric_version: string;
  computed_at: string;
}

export interface ScoreHistoryPointDTO {
  scan_id: string;
  total: number;
  grade: ScoreGrade;
  computed_at: string;
}

// ---- Inventory / derived assets ------------------------------------------

export interface AssetIPDTO { value: string; version: number; ttl: number | null }
export interface AssetMxDTO { value: string; priority: number | null; raw: string }
export interface AssetNsDTO { value: string; ttl: number | null }
export interface AssetCnameDTO { value: string; ttl: number | null }
export interface AssetTxtDTO { kind: string; raw: string; parsed: Record<string, unknown> }
export interface AssetSubdomainDTO {
  value: string;
  sources: string[]; // tool slugs that confirmed; ≥2 = high confidence
  wildcard: boolean;
}
export interface AssetWhoisDTO {
  available: boolean;
  privacy_protected: boolean;
  registrar: string | null;
  registrant: string | null;
  created_at: string | null;
  expires_at: string | null;
  updated_at: string | null;
  nameservers: string[];
  status_codes: string[];
}

export interface TargetAssetsDTO {
  target_id: string;
  target_value: string;
  target_type: string;
  last_scan_id: string | null;
  last_scan_at: string | null;
  contributing_engines?: string[]; // engine slugs whose latest run fed this DTO
  ips: AssetIPDTO[];
  mail_servers: AssetMxDTO[];
  name_servers: AssetNsDTO[];
  aliases: AssetCnameDTO[];
  txt_records: AssetTxtDTO[];
  subdomains?: AssetSubdomainDTO[];
  whois?: AssetWhoisDTO | null;
}

// ---- Subdomains engine output (recon.subdomains) -------------------------
// Mirrors libs/osint-common/osint_common/engines/recon/subdomains/schema.py

export interface Subdomain {
  value: string;
  sources: string[];
}

export interface SubdomainsOutput {
  target: string;
  subdomains: Subdomain[];
  queried_at: string;
  tools_used: string[];
  total_unique: number;
  wildcard_count: number;
}

export interface WhoisOutput {
  target: string;
  available: boolean;
  privacy_protected: boolean;
  registrar: string | null;
  registrant: string | null;
  created_at: string | null;
  expires_at: string | null;
  updated_at: string | null;
  nameservers: string[];
  status_codes: string[];
  queried_at: string;
  source: string;
  notes: string[];
}

export interface InventoryDTO {
  targets: TargetAssetsDTO[];
}