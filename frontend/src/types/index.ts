/**
 * TraceLens API contract types — mirrors /api/v1 exactly (see API_CONTRACT.md).
 */

/* ---------------------------------- Auth ---------------------------------- */

export type UserRole = 'administrator' | 'security_analyst' | 'auditor' | 'viewer';

export interface UserOut {
  id: string;
  email: string;
  full_name: string;
  role: UserRole;
  org_id: string;
  is_active: boolean;
  last_login_at: string | null;
}

export interface TokenOut {
  access_token: string;
  token_type: 'bearer';
  user: UserOut;
  demo_login_hint: string | null;
}

export interface LogoutOut {
  ok: boolean;
  detail: string;
}

export interface RegisterIn {
  email: string;
  password: string;
  full_name?: string;
  org_name?: string;
}

export interface LoginIn {
  email: string;
  password: string;
}

/* ------------------------------- Workspaces ------------------------------- */

export interface WorkspaceOut {
  id: string;
  name: string;
  client_name: string;
  description: string;
  created_at: string;
}

export interface WorkspaceCreateIn {
  name: string;
  client_name?: string;
  description?: string;
}

/* ------------------------------- Assessments ------------------------------ */

export type AssessmentType = 'self_audit' | 'org_owned' | 'third_party';
export type AssessmentStatus = 'draft' | 'queued' | 'running' | 'completed' | 'failed' | 'expired';
export type ScanModule = 'username' | 'email' | 'domain' | 'repository' | 'footprint';

export interface AssessmentAuthorizationIn {
  confirmed: true;
  document_ref?: string;
  notes?: string;
}

export interface AssessmentCreate {
  name: string;
  client_org: string;
  assessment_type: AssessmentType;
  workspace_id: string;
  targets: string[];
  allowed_modules: ScanModule[];
  excluded_targets: string[];
  scope_description?: string;
  start_date?: string;
  expiration_date?: string;
  notes?: string;
  authorization: AssessmentAuthorizationIn;
}

export interface AssessmentOut {
  id: string;
  name: string;
  client_org: string;
  assessment_type: AssessmentType;
  workspace_id: string;
  status: AssessmentStatus;
  targets: string[];
  allowed_modules: ScanModule[];
  excluded_targets: string[];
  risk_score: number | null;
  risk_classification: string | null;
  is_demo: boolean;
  created_at: string;
  updated_at?: string;
}

export interface AssessmentDetail extends AssessmentOut {
  scope_description: string | null;
  start_date: string | null;
  expiration_date: string | null;
  notes: string | null;
  authorization: {
    confirmed: boolean;
    document_ref: string | null;
    notes: string | null;
  };
  job_counts?: { total: number; completed: number; failed: number };
  finding_counts?: { critical: number; high: number; medium: number; low: number; info: number };
}

export interface AssessmentStatusJobLite {
  id: string;
  module: ScanModule;
  target: string;
  status: 'queued' | 'running' | 'completed' | 'failed';
  progress: number;
  summary: string;
}

export interface AssessmentStatusOut {
  status: AssessmentStatus;
  progress: {
    total_jobs: number;
    completed_jobs: number;
    failed_jobs: number;
  };
  jobs: AssessmentStatusJobLite[];
}

export interface Paged<T> {
  items: T[];
  total: number;
  page: number;
  page_size: number;
}

/* --------------------------------- Scans ---------------------------------- */

export type JobStatus = 'queued' | 'running' | 'completed' | 'failed';

export interface JobQueuedOut {
  job_id: string;
  assessment_id: string;
  module: ScanModule;
  target: string;
  status: 'queued';
}

export interface ScanJobOut {
  id: string;
  assessment_id: string;
  module: ScanModule;
  target: string;
  status: JobStatus;
  progress: number;
  summary: string;
  error: string;
  started_at: string | null;
  finished_at: string | null;
  created_at: string;
  result: ScanOutcome | null;
}

export interface ScanModuleInfo {
  module: ScanModule;
  label: string;
  description: string;
}

/* --------------------- Scan outcome: module result shapes ----------------- */

export interface ScanOutcomeBase {
  summary: string;
  assets: ScanOutcomeAsset[];
  relationships: ScanOutcomeRelationship[];
  findings_created: number;
  is_demo: boolean;
  errors: string[];
  job_id?: string;
  module?: ScanModule;
  target?: string;
}

export interface ScanOutcomeAsset {
  asset_type: string;
  identifier: string;
  display_name: string;
  meta: Record<string, unknown>;
}

export interface ScanOutcomeRelationship {
  source_key: string;
  target_key: string;
  relation_type: string;
  confidence: 'confirmed' | 'inferred';
  evidence_summary: string;
}

/* username module */
export type UsernamePlatformStatus =
  | 'confirmed'
  | 'possible'
  | 'not_found'
  | 'unavailable'
  | 'verification_required';

export interface UsernamePlatformHit {
  platform: string;
  username: string;
  profile_url: string;
  status: UsernamePlatformStatus | string;
  status_label?: string;
  confidence: number;
  bio?: string;
  last_checked?: string;
  source?: string;
}

export interface UsernameResults {
  platforms: UsernamePlatformHit[];
}

/* email module */
export interface EmailBreach {
  breach_name: string;
  breach_date: string;
  data_classes: string[];
  source: string;
  severity?: string;
  confidence?: number;
}

export interface EmailResults {
  breaches: EmailBreach[];
  configured?: boolean;
  hibp_configured?: boolean;
  masked_email?: string;
}

/* domain module */
export interface DnsRecord {
  type: string;
  name: string;
  value: string;
  ttl?: string | number;
}

export interface EmailSecurityCheck {
  spf: { status: 'pass' | 'warn' | 'fail' | string; detail: string };
  dmarc: { status: 'pass' | 'warn' | 'fail' | string; detail: string };
  dkim: { status: 'pass' | 'warn' | 'fail' | string; detail: string };
}

export interface DomainRegistration {
  registrar?: string;
  created?: string;
  updated?: string;
  expires?: string;
  status?: string[];
  registrant_org?: string;
}

export interface DomainCertificate {
  issuer: string;
  subject?: string;
  valid_from?: string;
  valid_to?: string;
  days_to_expiry?: number;
  host?: string;
  source?: string;
}

export interface CtLogEntry {
  hostname: string;
  issuer?: string;
  logged_at?: string;
  source?: string;
}

export interface DomainSubdomain {
  name: string;
  source: string;
}

export interface TechnologyFingerprint {
  name: string;
  category?: string;
  confidence?: number;
  source?: string;
}

export interface DomainSecurityCheck {
  title: string;
  severity: Severity;
  status?: 'pass' | 'warn' | 'fail' | string;
  detail: string;
  recommendation?: string;
}

export interface DomainResults {
  dns_records?: DnsRecord[];
  email_security?: EmailSecurityCheck;
  registration?: DomainRegistration;
  certificates?: DomainCertificate[];
  ct_logs?: CtLogEntry[];
  subdomains?: DomainSubdomain[];
  technology?: TechnologyFingerprint[];
  security_checks?: DomainSecurityCheck[];
}

/* repository module */
export interface RepoSummaryMeta {
  full_name?: string;
  stars?: number;
  language?: string;
  visibility?: string;
  description?: string;
  url?: string;
}

export interface RepoDetection {
  file_path: string;
  category: string;
  line?: number | string;
  line_ref?: string;
  confidence: number;
  severity?: Severity;
  masked_snippet?: string;
  snippet?: string;
  source_url?: string;
  finding_id?: string;
}

export interface RepositoryResults {
  repository?: RepoSummaryMeta;
  detections: RepoDetection[];
}

/* footprint module */
export interface FootprintItem {
  platform?: string;
  identifier?: string;
  value?: string;
  detail?: string;
  url?: string;
  confidence: number;
}

export interface FootprintCategory {
  category:
    | 'professional'
    | 'contact'
    | 'account'
    | 'repository'
    | 'infrastructure'
    | 'general'
    | string;
  label?: string;
  items: FootprintItem[];
}

export interface FootprintResults {
  categories: FootprintCategory[];
  cross_platform_reuse?: boolean;
  reuse_summary?: string;
}

export type ScanOutcome = ScanOutcomeBase & {
  results: UsernameResults | EmailResults | DomainResults | RepositoryResults | FootprintResults | Record<string, unknown>;
};

/* -------------------------------- Findings -------------------------------- */

export type Severity = 'critical' | 'high' | 'medium' | 'low' | 'info';
export type FindingStatus =
  | 'new'
  | 'in_progress'
  | 'remediated'
  | 'false_positive'
  | 'accepted_risk';

export interface FindingOut {
  id: string;
  assessment_id: string;
  workspace_id: string;
  title: string;
  description: string;
  severity: Severity;
  confidence: number;
  category: string;
  impact: string;
  evidence_summary: string;
  source_url: string;
  detection_date: string;
  status: FindingStatus;
  remediation_recommendation: string;
  module: ScanModule | string;
  is_demo: boolean;
  false_positive_reason: string | null;
  resolved_at: string | null;
  created_at: string;
}

export interface FindingEvidence {
  id?: string;
  kind?: string;
  content: string;
  source_url?: string;
  captured_at?: string;
}

export interface RemediationTaskLite {
  id: string;
  status: string;
  priority: string;
  assignee_id: string | null;
  assignee_name?: string | null;
  due_date: string | null;
}

export interface FindingDetail extends FindingOut {
  evidence: FindingEvidence[];
  remediation_task?: RemediationTaskLite | null;
}

export interface FindingUpdateIn {
  status?: FindingStatus;
  severity?: Severity;
  false_positive_reason?: string;
}

export interface FindingPage {
  items: FindingOut[];
  total: number;
  page: number;
  page_size: number;
}

/* ---------------------------------- Risk ---------------------------------- */

export interface RiskBreakdown {
  credential_exposure: number;
  infrastructure: number;
  repository: number;
  account_exposure: number;
  public_information: number;
}

export interface RiskSummary {
  score: number;
  classification: string;
  breakdown: RiskBreakdown;
  explanation: string[];
  status_counts: Record<string, number>;
  methodology_version: string;
}

export interface RiskScore {
  date: string;
  score: number;
  classification: string;
  assessment_id: string;
}

/* ------------------------------- Remediation ------------------------------ */

export type RemediationStatus = 'open' | 'in_progress' | 'resolved' | 'accepted_risk';
export type RemediationPriority = 'low' | 'medium' | 'high' | 'critical';

export interface RemediationTaskOut {
  id: string;
  finding_id: string;
  finding: {
    id: string;
    title: string;
    severity: Severity;
    status: FindingStatus;
    is_demo?: boolean;
  };
  status: RemediationStatus | string;
  priority: RemediationPriority | string;
  assignee_id: string | null;
  assignee_name?: string | null;
  notes: string | null;
  due_date: string | null;
  remediation_evidence?: string | null;
  created_at: string;
  updated_at?: string;
}

export interface RemediationCreateIn {
  finding_id: string;
  assignee_id?: string | null;
  priority: RemediationPriority;
  notes?: string;
  due_date?: string;
}

export interface RemediationUpdateIn {
  status?: RemediationStatus;
  notes?: string;
  due_date?: string;
  assignee_id?: string | null;
  remediation_evidence?: string;
}

export interface VerificationOut {
  verification_status: 'verified' | 'failed' | 'manual_required';
  after_snapshot: Record<string, unknown> | null;
  detail: string;
}

export interface SnapshotMeta {
  [key: string]: unknown;
}

/* -------------------------------- Monitoring ------------------------------ */

export type MonitoringInterval = 'daily' | 'weekly' | 'monthly';

export interface MonitoringScheduleOut {
  id: string;
  assessment_id: string;
  assessment_name?: string;
  interval: MonitoringInterval;
  active: boolean;
  next_run_at: string | null;
  last_run_at: string | null;
  created_at: string;
}

export interface MonitoringComparison {
  assessment_id: string;
  assessment_name: string;
  previous_date: string;
  current_date: string;
  previous_score: number;
  current_score: number;
  score_delta: number;
  new_findings: number;
  resolved_findings: number;
  unchanged_findings: number;
}

/* --------------------------------- Reports -------------------------------- */

export type ReportFormat = 'pdf' | 'html' | 'json';

export interface ReportOut {
  id: string;
  assessment_id: string;
  assessment_name?: string;
  format: ReportFormat;
  title: string;
  file_path?: string;
  generated_by?: string;
  created_at: string;
}

/* --------------------------------- Graph ---------------------------------- */

export type GraphAssetType =
  | 'organization'
  | 'domain'
  | 'subdomain'
  | 'email'
  | 'username'
  | 'repository'
  | 'certificate'
  | 'technology'
  | string;

export interface GraphNode {
  id: string;
  asset_type: GraphAssetType;
  label: string;
  severity: Severity | 'none';
  risk_score: number;
  is_demo: boolean;
  meta: Record<string, unknown>;
}

export interface GraphEdge {
  id: string;
  source: string;
  target: string;
  label: string;
  confidence: 'confirmed' | 'inferred';
  evidence_summary: string;
}

export interface GraphOut {
  nodes: GraphNode[];
  edges: GraphEdge[];
}

/* -------------------------------- Dashboard ------------------------------- */

export interface OverviewTotals {
  assessments: number;
  monitored_assets: number;
  newly_discovered: number;
  resolved_findings: number;
}

export interface SeverityCount {
  severity: Severity;
  count: number;
}

export interface CategoryDistribution {
  category: string;
  label: string;
  value: number;
}

export interface RiskTrendPoint {
  date: string;
  score: number;
}

export interface RemediationProgress {
  total: number;
  remediated: number;
  in_progress: number;
  open: number;
  verified: number;
  percent: number;
}

export interface RecentActivityItem {
  kind: string;
  title: string;
  when: string;
  is_demo: boolean;
}

export interface AssetSummary {
  organizations: number;
  domains: number;
  subdomains: number;
  emails: number;
  usernames: number;
  repositories: number;
  certificates: number;
  relationships: number;
}

export interface FindingOutLite {
  id: string;
  assessment_id: string;
  title: string;
  severity: Severity;
  confidence: number;
  category: string;
  module: string;
  status: FindingStatus;
  detection_date: string;
  is_demo: boolean;
}

export interface OverviewOut {
  totals: OverviewTotals;
  finding_counts: { critical: number; high: number; medium: number; low: number; info: number };
  risk_score: number;
  risk_classification: string;
  risk_distribution: SeverityCount[];
  category_distribution: CategoryDistribution[];
  risk_trend: RiskTrendPoint[];
  remediation_progress: RemediationProgress;
  recent_activity: RecentActivityItem[];
  recent_findings: FindingOutLite[];
  asset_summary: AssetSummary;
}

/* -------------------------------- Audit logs ------------------------------ */

export interface AuditOut {
  id: string;
  user_id: string;
  user_email?: string;
  action: string;
  assessment_id: string | null;
  target: string | null;
  result: 'success' | 'failure' | 'denied' | string;
  ip_address: string | null;
  detail?: string;
  created_at: string;
}

export interface AuditPage {
  items: AuditOut[];
  total: number;
  page: number;
  page_size: number;
}

/* ------------------------------- Integrations ----------------------------- */

export type IntegrationName = 'hibp' | 'github' | 'crtsh' | 'rdap' | 'dns' | 'mitre' | 'siem';

export interface IntegrationOut {
  name: IntegrationName | string;
  label: string;
  description: string;
  enabled: boolean;
  configured: boolean;
  requires_api_key?: boolean;
  docs_url?: string;
}

export interface IntegrationUpdateIn {
  enabled?: boolean;
  config?: { api_key?: string };
}

export interface IntegrationHealthOut {
  status: 'ok' | 'error' | 'degraded' | string;
  detail: string;
  latency_ms: number;
}

/* ---------------------------------- MITRE --------------------------------- */

export interface MitreItem {
  finding_id: string;
  technique_id: string;
  technique_name: string;
  tactic: string;
  confidence?: number;
}

export interface MitreMapOut {
  disclaimer: string;
  items: MitreItem[];
}

/* --------------------------------- Settings ------------------------------- */

export interface RiskWeightsOut {
  weights: RiskBreakdown;
  methodology_version: string;
}

export interface ProfileUpdateIn {
  full_name?: string;
  password?: string;
}

/* ---------------------------------- Demo ---------------------------------- */

export interface DemoSeedOut {
  ok: boolean;
  detail: string;
  credentials: Record<string, string>;
}

export interface HealthOut {
  status: string;
  version: string;
}

/* ------------------------------ Shared helpers ---------------------------- */

export const SEVERITY_ORDER: Severity[] = ['critical', 'high', 'medium', 'low', 'info'];

export const SEVERITY_COLORS: Record<Severity, string> = {
  critical: '#EF4444',
  high: '#F97316',
  medium: '#F59E0B',
  low: '#22C55E',
  info: '#64748B',
};

export const MODULE_LABELS: Record<ScanModule, string> = {
  username: 'Username Intelligence',
  email: 'Email Exposure',
  domain: 'Domain Intelligence',
  repository: 'Repository Exposure',
  footprint: 'Digital Footprint',
};
