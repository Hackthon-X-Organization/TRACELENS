/**
 * Typed API client for TraceLens /api/v1 (see API_CONTRACT.md).
 */
import axios, { AxiosError, type AxiosRequestConfig, type AxiosResponse } from 'axios';
import type {
  AssessmentCreate,
  AssessmentDetail,
  AssessmentOut,
  AssessmentStatusOut,
  AuditOut,
  AuditPage,
  DemoSeedOut,
  FindingDetail,
  FindingOut,
  FindingPage,
  FindingUpdateIn,
  GraphOut,
  HealthOut,
  IntegrationHealthOut,
  IntegrationOut,
  IntegrationUpdateIn,
  JobQueuedOut,
  LogoutOut,
  MitreMapOut,
  MonitoringComparison,
  MonitoringInterval,
  MonitoringScheduleOut,
  OverviewOut,
  Paged,
  ProfileUpdateIn,
  RemediationCreateIn,
  RemediationTaskOut,
  RemediationUpdateIn,
  ReportFormat,
  ReportOut,
  RiskScore,
  RiskSummary,
  RiskWeightsOut,
  ScanJobOut,
  ScanModule,
  ScanModuleInfo,
  TokenOut,
  UserOut,
  VerificationOut,
  WorkspaceCreateIn,
  WorkspaceOut,
} from '@/types';

export const TOKEN_KEY = 'tracelens_token';
export const WORKSPACE_KEY = 'tracelens_workspace';

export const api = axios.create({
  baseURL: '/api/v1',
  headers: { 'Content-Type': 'application/json' },
});

api.interceptors.request.use((config) => {
  const token = localStorage.getItem(TOKEN_KEY);
  if (token) {
    config.headers = config.headers ?? {};
    config.headers.Authorization = `Bearer ${token}`;
  }
  return config;
});

/**
 * Silently obtain a local session token (single-machine desktop mode: the
 * server only listens on 127.0.0.1 and the UI has no login screen).
 * Concurrent callers share one in-flight request.
 */
let autoSessionPromise: Promise<string | null> | null = null;

export function requestAutoSession(): Promise<string | null> {
  if (!autoSessionPromise) {
    autoSessionPromise = axios
      .post('/api/v1/auth/auto-session')
      .then((resp: AxiosResponse<{ access_token?: string }>) => {
        const token = resp.data?.access_token;
        if (token) localStorage.setItem(TOKEN_KEY, token);
        return token ?? null;
      })
      .catch(() => null)
      .finally(() => {
        autoSessionPromise = null;
      });
  }
  return autoSessionPromise;
}

api.interceptors.response.use(
  (response) => response,
  async (error: AxiosError) => {
    // On an expired/invalid token, transparently renew the local session and
    // replay the original request once before giving up.
    const config = error.config as (AxiosRequestConfig & { _retried?: boolean }) | undefined;
    if (error.response?.status === 401 && config && !config._retried && !String(config.url ?? '').includes('/auth/auto-session')) {
      config._retried = true;
      const token = await requestAutoSession();
      if (token) {
        config.headers = config.headers ?? {};
        (config.headers as Record<string, string>).Authorization = `Bearer ${token}`;
        return api.request(config);
      }
    }
    return Promise.reject(error);
  },
);

/** Extract a readable message from an axios error. */
export function errMessage(err: unknown, fallback = 'Request failed'): string {
  if (axios.isAxiosError(err)) {
    const detail = (err.response?.data as { detail?: unknown } | undefined)?.detail;
    if (typeof detail === 'string') return detail;
    if (Array.isArray(detail)) {
      const parts = detail.map((d) =>
        typeof d === 'object' && d !== null && 'msg' in d ? String((d as { msg: unknown }).msg) : String(d),
      );
      return parts.join('; ');
    }
    if (err.message) return err.message;
  }
  if (err instanceof Error) return err.message;
  return fallback;
}

export function isAxiosStatus(err: unknown, status: number): boolean {
  return axios.isAxiosError(err) && err.response?.status === status;
}

/* ------------------------------- Auth ------------------------------------- */

export const authApi = {
  autoSession: async (): Promise<TokenOut> => (await api.post('/auth/auto-session')).data,
  logout: async (): Promise<LogoutOut> => (await api.post('/auth/logout')).data,
  me: async (): Promise<UserOut> => (await api.get('/auth/me')).data,
};

/* ----------------------------- Workspaces / users -------------------------- */

export const workspacesApi = {
  list: async (): Promise<WorkspaceOut[]> => (await api.get('/workspaces')).data,
  create: async (body: WorkspaceCreateIn): Promise<WorkspaceOut> => (await api.post('/workspaces', body)).data,
};

export const usersApi = {
  list: async (): Promise<UserOut[]> => (await api.get('/users')).data,
};

/* ------------------------------- Assessments ------------------------------- */

export interface AssessmentQuery {
  workspace_id?: string;
  status?: string;
  page?: number;
  page_size?: number;
}

export const assessmentsApi = {
  create: async (body: AssessmentCreate): Promise<AssessmentDetail> => (await api.post('/assessments', body)).data,
  list: async (query: AssessmentQuery = {}): Promise<AssessmentOut[]> => {
    const resp: AxiosResponse<AssessmentOut[] | Paged<AssessmentOut>> = await api.get('/assessments', { params: query });
    const data = resp.data;
    if (Array.isArray(data)) return data;
    return data.items ?? [];
  },
  get: async (id: string): Promise<AssessmentDetail> => (await api.get(`/assessments/${id}`)).data,
  start: async (id: string): Promise<AssessmentDetail> => (await api.post(`/assessments/${id}/start`)).data,
  status: async (id: string): Promise<AssessmentStatusOut> => (await api.get(`/assessments/${id}/status`)).data,
};

/* ---------------------------------- Scans ---------------------------------- */

export const scansApi = {
  run: async (module: ScanModule, assessmentId: string, target: string): Promise<JobQueuedOut> =>
    (await api.post(`/scans/${module}`, { assessment_id: assessmentId, target })).data,
  job: async (jobId: string): Promise<ScanJobOut> => (await api.get(`/scans/jobs/${jobId}`)).data,
  jobs: async (assessmentId: string): Promise<ScanJobOut[]> =>
    (await api.get('/scans/jobs', { params: { assessment_id: assessmentId } })).data,
  modules: async (): Promise<ScanModuleInfo[]> => (await api.get('/scans/modules')).data,
};

/* --------------------------------- Findings -------------------------------- */

export interface FindingsQuery {
  assessment_id?: string;
  workspace_id?: string;
  severity?: string;
  status?: string;
  category?: string;
  module?: string;
  search?: string;
  page?: number;
  page_size?: number;
}

export const findingsApi = {
  list: async (query: FindingsQuery = {}): Promise<FindingPage> => {
    const resp: AxiosResponse<FindingPage | FindingOut[]> = await api.get('/findings', { params: query });
    const data = resp.data;
    if (Array.isArray(data)) {
      return { items: data, total: data.length, page: 1, page_size: data.length };
    }
    return data;
  },
  get: async (id: string): Promise<FindingDetail> => (await api.get(`/findings/${id}`)).data,
  update: async (id: string, body: FindingUpdateIn): Promise<FindingOut> => (await api.patch(`/findings/${id}`, body)).data,
  exportSiem: async (query: { assessment_id?: string; workspace_id?: string }): Promise<Blob> =>
    (await api.get('/findings/export', { params: query, responseType: 'blob' })).data,
};

/* ----------------------------------- Risk ---------------------------------- */

export const riskApi = {
  summary: async (assessmentId?: string): Promise<RiskSummary> =>
    (await api.get('/risk/summary', { params: assessmentId ? { assessment_id: assessmentId } : {} })).data,
  trends: async (params: { assessment_id?: string; workspace_id?: string } = {}): Promise<RiskScore[]> =>
    (await api.get('/risk/trends', { params })).data,
};

/* -------------------------------- Remediation ------------------------------ */

export const remediationApi = {
  list: async (query: { assessment_id?: string; workspace_id?: string; status?: string } = {}): Promise<RemediationTaskOut[]> =>
    (await api.get('/remediation', { params: query })).data,
  create: async (body: RemediationCreateIn): Promise<RemediationTaskOut> => (await api.post('/remediation', body)).data,
  update: async (id: string, body: RemediationUpdateIn): Promise<RemediationTaskOut> =>
    (await api.patch(`/remediation/${id}`, body)).data,
  verify: async (id: string): Promise<VerificationOut> => (await api.post(`/remediation/${id}/verify`)).data,
};

/* -------------------------------- Monitoring ------------------------------- */

export const monitoringApi = {
  createSchedule: async (body: {
    assessment_id: string;
    interval: MonitoringInterval;
    active?: boolean;
  }): Promise<MonitoringScheduleOut> => (await api.post('/monitoring/schedules', body)).data,
  listSchedules: async (): Promise<MonitoringScheduleOut[]> => (await api.get('/monitoring/schedules')).data,
  updateSchedule: async (id: string, body: { interval?: MonitoringInterval; active?: boolean }): Promise<MonitoringScheduleOut> =>
    (await api.patch(`/monitoring/schedules/${id}`, body)).data,
  history: async (workspaceId?: string): Promise<MonitoringComparison[]> =>
    (await api.get('/monitoring/history', { params: workspaceId ? { workspace_id: workspaceId } : {} })).data,
};

/* ---------------------------------- Reports -------------------------------- */

export const reportsApi = {
  generate: async (body: { assessment_id: string; format: ReportFormat; title?: string }): Promise<ReportOut> =>
    (await api.post('/reports/generate', body)).data,
  list: async (query: { workspace_id?: string; assessment_id?: string } = {}): Promise<ReportOut[]> =>
    (await api.get('/reports', { params: query })).data,
  get: async (id: string): Promise<ReportOut> => (await api.get(`/reports/${id}`)).data,
  download: async (id: string): Promise<Blob> => (await api.get(`/reports/${id}/download`, { responseType: 'blob' })).data,
};

/* ----------------------------------- Graph --------------------------------- */

export const graphApi = {
  get: async (assessmentId?: string): Promise<GraphOut> =>
    (await api.get('/graph', { params: assessmentId ? { assessment_id: assessmentId } : {} })).data,
};

/* --------------------------------- Dashboard ------------------------------- */

export const dashboardApi = {
  overview: async (query: { workspace_id?: string; days?: number } = {}): Promise<OverviewOut> =>
    (await api.get('/dashboard/overview', { params: query })).data,
};

/* --------------------------------- Audit logs ------------------------------ */

export const auditApi = {
  list: async (query: { action?: string; assessment_id?: string; page?: number; page_size?: number } = {}): Promise<AuditPage> => {
    const resp: AxiosResponse<AuditPage | AuditOut[]> = await api.get('/audit-logs', { params: query });
    const data = resp.data;
    if (Array.isArray(data)) {
      return { items: data, total: data.length, page: 1, page_size: data.length };
    }
    return data;
  },
};

/* -------------------------------- Integrations ----------------------------- */

export const integrationsApi = {
  list: async (): Promise<IntegrationOut[]> => (await api.get('/integrations')).data,
  update: async (name: string, body: IntegrationUpdateIn): Promise<IntegrationOut> =>
    (await api.put(`/integrations/${name}`, body)).data,
  healthCheck: async (name: string): Promise<IntegrationHealthOut> =>
    (await api.post(`/integrations/${name}/health-check`)).data,
};

/* ----------------------------------- MITRE --------------------------------- */

export const mitreApi = {
  map: async (assessmentId?: string): Promise<MitreMapOut> =>
    (await api.get('/mitre/map', { params: assessmentId ? { assessment_id: assessmentId } : {} })).data,
};

/* ---------------------------------- Settings ------------------------------- */

export const settingsApi = {
  updateMe: async (body: ProfileUpdateIn): Promise<UserOut> => (await api.put('/settings/me', body)).data,
  getRiskWeights: async (): Promise<RiskWeightsOut> => (await api.get('/settings/risk-weights')).data,
  putRiskWeights: async (weights: RiskWeightsOut['weights']): Promise<RiskWeightsOut> =>
    (await api.put('/settings/risk-weights', { weights })).data,
};

/* ----------------------------------- Demo ---------------------------------- */

export const demoApi = {
  seed: async (): Promise<DemoSeedOut> => (await api.post('/demo/seed')).data,
  health: async (): Promise<HealthOut> => (await api.get('/health')).data,
};

/* ------------------------------ File download ------------------------------ */

/** Trigger a browser download from a blob response with a branded filename. */
export function downloadBlob(blob: Blob, filename: string): void {
  const url = window.URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  window.URL.revokeObjectURL(url);
}

/** Extract a filename from a Content-Disposition header, if present. */
export function filenameFromDisposition(resp: AxiosResponse, fallback: string): string {
  const header = String(resp.headers?.['content-disposition'] ?? '');
  const match = /filename\*?=(?:UTF-8''|")?([^";]+)/i.exec(header);
  if (match && match[1]) {
    try {
      return decodeURIComponent(match[1].replace(/"/g, ''));
    } catch {
      return match[1].replace(/"/g, '');
    }
  }
  return fallback;
}
