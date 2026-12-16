// API client connecting TA06 Research Workspace strictly to real FastAPI backend

const API_BASE = '/api';

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${API_BASE}${path}`, init);
  if (!res.ok) {
    let msg = `HTTP ${res.status}`;
    try {
      const body = await res.json();
      msg = typeof body.detail === 'string' ? body.detail : JSON.stringify(body.detail || body);
    } catch {
      msg = await res.text();
    }
    throw new Error(msg);
  }
  return res.json() as Promise<T>;
}

export const api = {
  health: () => request<any>('/health'),
  dashboardSummary: () => request<any>('/dashboard/summary'),

  listDesigns: (params: Record<string, string> = {}) => {
    const qs = new URLSearchParams(
      Object.entries(params).filter(([, v]) => v && v !== 'all')
    ).toString();
    return request<any>(`/designs${qs ? `?${qs}` : ''}`);
  },
  getDesign: (designId: string) => request<any>(`/designs/${encodeURIComponent(designId)}`),
  addDesignReview: (designId: string, body: any) =>
    request<any>(`/designs/${encodeURIComponent(designId)}/reviews`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
    }),

  extractUpload: (formData: FormData) =>
    request<any>('/extract/upload', { method: 'POST', body: formData }),
  extractBatchUpload: (formData: FormData) =>
    request<any>('/extract/batch-upload', { method: 'POST', body: formData }),
  extractFromModulLidi: (body: { ulos_types: string[]; limit_per_type: number; dataset_group: string }) =>
    request<any>('/extract/from-modullidi', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
    }),
  listRuns: (limit = 50) => request<any>(`/runs?limit=${limit}`),

  listProfiles: (designId?: string) =>
    request<any>(`/profiles${designId ? `?design_id=${encodeURIComponent(designId)}` : ''}`),
  getProfile: (profileId: string) => request<any>(`/profiles/${encodeURIComponent(profileId)}`),
  getProfileGrid: (profileId: string) => request<any>(`/profiles/${encodeURIComponent(profileId)}/grid`),

  kgStats: () => request<any>('/kg/stats'),
  kgGraph: (layer?: string, entityType?: string, limit = 200) => {
    const qs = new URLSearchParams({ limit: String(limit) });
    if (layer && layer !== 'all') qs.set('layer', layer);
    if (entityType && entityType !== 'all') qs.set('entity_type', entityType);
    return request<any>(`/kg/graph?${qs.toString()}`);
  },
  listCompetencyQueries: () => request<any>('/kg/competency-queries'),
  runCompetencyQuery: (code: string) =>
    request<any>(`/kg/competency-queries/${encodeURIComponent(code)}/run`, { method: 'POST' }),
  runSparql: (sparql: string) =>
    request<any>('/kg/sparql', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ sparql }),
    }),

  listClaims: (ulosType?: string, status?: string) => {
    const qs = new URLSearchParams();
    if (ulosType && ulosType !== 'all') qs.set('ulos_type', ulosType);
    if (status && status !== 'all') qs.set('status', status);
    const s = qs.toString();
    return request<any>(`/claims${s ? `?${s}` : ''}`);
  },
  createClaim: (body: any) =>
    request<any>('/claims', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
    }),
  transitionClaim: (claimId: string, body: any) =>
    request<any>(`/claims/${encodeURIComponent(claimId)}/status`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
    }),
  importUlospediaRepo: () => request<any>('/claims/import/ulospedia-repo', { method: 'POST' }),
  importUlospediaApi: () => request<any>('/claims/import/ulospedia-api', { method: 'POST' }),

  listPatternSheets: (designId?: string) =>
    request<any>(`/pattern-sheets${designId ? `?design_id=${encodeURIComponent(designId)}` : ''}`),
  generatePatternSheet: (body: { design_id: string; physical_params?: Record<string, any> | null }) =>
    request<any>('/pattern-sheets/generate', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
    }),

  listExperiments: () => request<any>('/experiments'),
  runExperiment: (code: string) => request<any>(`/experiments/${encodeURIComponent(code)}/run`, { method: 'POST' }),
  runAllExperiments: () => request<any>('/experiments/run-all', { method: 'POST' }),
  evaluationReport: () => request<any>('/reports/evaluation'),

  systemInfo: () => request<any>('/system/info'),
  updateConfig: (updates: any, dry_run = false) =>
    request<any>('/system/config', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ updates, dry_run }),
    }),
};
