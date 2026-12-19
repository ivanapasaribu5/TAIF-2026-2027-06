// API client connecting TA06 Research Workspace strictly to real FastAPI backend

const API_BASE = '/api';
const TOKEN_KEY = 'ta06_admin_token';

export const authStorage = {
  getToken: () => sessionStorage.getItem(TOKEN_KEY) || '',
  setToken: (t: string) => sessionStorage.setItem(TOKEN_KEY, t),
  clearToken: () => sessionStorage.removeItem(TOKEN_KEY),
};

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const token = authStorage.getToken();
  const headers = new Headers(init?.headers || {});
  if (token && !headers.has('Authorization')) {
    headers.set('Authorization', `Bearer ${token}`);
  }
  const res = await fetch(`${API_BASE}${path}`, { ...init, headers });
  if (!res.ok) {
    const rawText = await res.text().catch(() => '');
    let msg = `HTTP ${res.status}`;
    if (rawText) {
      try {
        const body = JSON.parse(rawText);
        msg = typeof body.detail === 'string' ? body.detail : JSON.stringify(body.detail || body);
      } catch {
        msg = rawText;
      }
    } else if (res.status >= 500) {
      msg = `Backend FastAPI tidak merespons (HTTP ${res.status}). Pastikan server backend berjalan di http://127.0.0.1:8001.`;
    }
    throw new Error(msg);
  }
  return res.json() as Promise<T>;
}

export const api = {
  authLogin: (password: string) =>
    request<{ authenticated: boolean; token: string; role: string }>('/auth/login', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ password }),
    }),
  authMe: () => request<{ authenticated: boolean; role?: string }>('/auth/me'),
  authLogout: () => request<{ authenticated: boolean }>('/auth/logout', { method: 'POST' }),

  publicShowcase: (params: { ulos_type?: string; search?: string } = {}) => {
    const qs = new URLSearchParams(
      Object.entries(params).filter(([, v]) => v && v !== 'all') as [string, string][]
    ).toString();
    return request<any>(`/public/showcase${qs ? `?${qs}` : ''}`);
  },

  health: () => request<any>('/health'),
  dashboardSummary: () => request<any>('/dashboard/summary'),
  modullidiMetadata: (includeMysql = false) =>
    request<any>(`/modullidi/metadata?include_mysql=${includeMysql ? 'true' : 'false'}`),
  syncStatus: () => request<any>('/sync/status'),
  syncPreview: (includeUserImages = true, includeNonPriority = true) =>
    request<any>(
      `/sync/preview?include_user_images=${includeUserImages ? 'true' : 'false'}&include_non_priority=${includeNonPriority ? 'true' : 'false'}`
    ),
  syncAuto: (
    body: {
      limit_new?: number;
      include_live_ulospedia_api?: boolean;
      include_user_images?: boolean;
      include_non_priority?: boolean;
      background?: boolean;
    } = {}
  ) =>
    request<any>('/sync/auto', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        limit_new: body.limit_new ?? 0,
        include_live_ulospedia_api: body.include_live_ulospedia_api ?? true,
        include_user_images: body.include_user_images ?? true,
        include_non_priority: body.include_non_priority ?? true,
        background: body.background ?? true,
      }),
    }),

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
  deletePatternSheet: (sheetId: string) =>
    request<any>(`/pattern-sheets/${encodeURIComponent(sheetId)}`, { method: 'DELETE' }),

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
