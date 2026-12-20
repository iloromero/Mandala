import type {
  CapabilitiesResponse,
  DesignNames,
  DesignRecipe,
  ModelServer,
  MultilayerStackData,
  PresetSummary,
  PreviewData,
  ReverseEngineerJob,
  ReverseEngineerReadAs,
  Thumbnail,
} from './types';
import type { StudioSettings } from './settings';

/** The readable part of an error answer. */
function errorMessage(body: string): string {
  try {
    const parsed = JSON.parse(body);
    return parsed.message || (typeof parsed.detail === 'string' ? parsed.detail : parsed.detail?.[0]?.msg) || body;
  } catch {
    return body;
  }
}

/** A new starting point for random choices. */
export const newSeed = () => Math.floor(Math.random() * 0x7fffffff) + 1;

async function jsonFetch<T>(url: string, init?: RequestInit): Promise<T> {
  const res = await fetch(url, {
    ...init,
    headers: {
      // The browser sets the multipart boundary itself for form uploads
      ...(init?.body instanceof FormData ? {} : { 'Content-Type': 'application/json' }),
      ...(init?.headers ?? {}),
    },
  });
  if (!res.ok) {
    throw new Error(errorMessage(await res.text()) || `HTTP ${res.status}`);
  }
  return res.json() as Promise<T>;
}

const CLIENT_SESSION_ID =
  typeof crypto !== 'undefined' && 'randomUUID' in crypto
    ? crypto.randomUUID()
    : `tab_${Math.random().toString(36).slice(2, 12)}`;

export const api = {
  getCapabilities: () => jsonFetch<CapabilitiesResponse>('/api/capabilities'),

  listPresets: (includeAlgorithms = false) =>
    jsonFetch<{ presets: PresetSummary[] }>(`/api/presets?include_algorithms=${includeAlgorithms}`),

  getPreset: (presetId: string) => jsonFetch<{ recipe: DesignRecipe }>(`/api/presets/${presetId}`),

  preview: (recipe: DesignRecipe, draft: boolean, revision: number, backend = 'auto') =>
    jsonFetch<{ cancelled: boolean; preview: PreviewData | null }>('/api/preview', {
      method: 'POST',
      body: JSON.stringify({ recipe, draft, revision, client_id: CLIENT_SESSION_ID, backend }),
    }),

  multilayer: (recipe: DesignRecipe, draft = false, revision = 1) =>
    jsonFetch<{ stack: MultilayerStackData }>('/api/multilayer', {
      method: 'POST',
      body: JSON.stringify({ recipe, draft, revision }),
    }),

  surpriseMe: (recipe: DesignRecipe, seed?: number) =>
    jsonFetch<{
      success: boolean;
      attempts: number;
      seed: number;
      recipe: DesignRecipe | null;
      preview: PreviewData | null;
      rejected_reasons: string[];
      suggestions?: string[];
    }>('/api/creative/surprise', {
      method: 'POST',
      body: JSON.stringify({ recipe, seed }),
    }),

  variations: (recipe: DesignRecipe, count: number, strength: number, seed: number) =>
    jsonFetch<{
      parent_hash: string;
      root_seed: number;
      generated: number;
      rejected: number;
      tiles: Array<{
        index: number;
        seed: number;
        recipe_hash: string;
        status: string;
        feasible: boolean;
        openings: number;
        waste_ratio: number;
        primary: string;
        recipe: DesignRecipe;
        contours: Thumbnail['contours'];
        bounds_mm: [number, number, number, number];
      }>;
    }>('/api/creative/variations', {
      method: 'POST',
      body: JSON.stringify({ recipe, count, strength, seed }),
    }),

  evolve: (parents: DesignRecipe[], seed: number, offspring_count = 12, mutation_rate = 0.25) =>
    jsonFetch<{
      parent_hashes: string[];
      offspring: Array<{
        index: number;
        seed: number;
        recipe_hash: string;
        ancestry: string[];
        feasible: boolean;
        open_area_ratio: number;
        openings: number;
        primary: string;
        diversity_score: number;
        recipe: DesignRecipe;
        contours: Thumbnail['contours'];
        bounds_mm: [number, number, number, number];
      }>;
    }>('/api/creative/evolve', {
      method: 'POST',
      body: JSON.stringify({ parents, offspring_count, mutation_rate, seed }),
    }),

  startReverseEngineer: (file: File, recipe: DesignRecipe, widthMm: number | null, readAs: ReverseEngineerReadAs, s: StudioSettings) => {
    const form = new FormData();
    form.append('file', file);
    form.append('current_recipe', JSON.stringify(recipe));
    form.append('read_as', readAs);
    if (widthMm !== null) form.append('width_mm', String(widthMm));
    if (s.bedWidthMm >= 50 && s.bedHeightMm >= 50) {
      form.append('bed_width_mm', String(s.bedWidthMm));
      form.append('bed_height_mm', String(s.bedHeightMm));
    }
    return jsonFetch<ReverseEngineerJob>('/api/reverse-engineer', { method: 'POST', body: form });
  },

  getReverseEngineer: (jobId: string) => jsonFetch<ReverseEngineerJob>(`/api/reverse-engineer/${jobId}`),

  cancelReverseEngineer: (jobId: string) =>
    jsonFetch<ReverseEngineerJob>(`/api/reverse-engineer/${jobId}/cancel`, { method: 'POST' }),

  listProjects: () =>
    jsonFetch<{
      projects: Array<{
        id: string;
        name: string;
        recipe_hash: string;
        is_favorite: boolean;
        is_template: boolean;
        updated_at: string;
      }>;
    }>('/api/projects'),

  saveProject: (name: string, recipe: DesignRecipe, id?: string | null, history_label = 'Saved revision') =>
    jsonFetch<{ project: { id: string; name: string; recipe: DesignRecipe; history: Array<{ id: number; label: string; recipe_hash: string; created_at: string }> } }>(
      '/api/projects',
      {
        method: 'POST',
        body: JSON.stringify({ id: id ?? null, name, recipe, history_label }),
      }
    ),

  getProject: (id: string) =>
    jsonFetch<{ project: { id: string; name: string; recipe: DesignRecipe; history: Array<{ id: number; label: string; recipe_hash: string; created_at: string }> } }>(
      `/api/projects/${id}`
    ),

  deleteProject: (id: string) =>
    jsonFetch<{ deleted: boolean }>(`/api/projects/${id}`, { method: 'DELETE' }),

  discoverAIModels: (extraHosts = '') =>
    jsonFetch<{ servers: ModelServer[]; count: number; no_answer: string[] }>(
      `/api/ai/discover${extraHosts ? `?extra_hosts=${encodeURIComponent(extraHosts)}` : ''}`
    ),

  listAIModels: (s: StudioSettings) =>
    jsonFetch<{ model_names: string[] }>('/api/ai/models', {
      method: 'POST',
      body: JSON.stringify({ endpoint_url: s.aiEndpointUrl, api_key: s.aiApiKey || undefined, allow_external: s.aiAllowExternal }),
    }),

  proposeAI: (
    prompt: string,
    recipe: DesignRecipe,
    provider: 'mock' | 'ollama' | 'openai_compatible' = 'mock',
    endpoint_url = 'http://127.0.0.1:11434/api/chat',
    model_name = 'llama3.2',
    findings?: unknown[],
    options?: { api_key?: string; allow_external?: boolean; user_opt_in?: boolean }
  ) =>
    jsonFetch<{
      accepted: boolean;
      summary: string;
      before_after: Array<{ key: string; before: unknown; after: unknown }>;
      conflicts: string[];
      rejected_requests: string[];
      alternatives: string[];
      variation_request?: { count: number } | null;
      proposed_recipe: DesignRecipe | null;
      preview: PreviewData | null;
    }>('/api/ai/propose', {
      method: 'POST',
      body: JSON.stringify({
        prompt,
        recipe,
        provider,
        endpoint_url,
        model_name,
        findings,
        api_key: options?.api_key || undefined,
        allow_external: Boolean(options?.allow_external),
        user_opt_in: Boolean(options?.user_opt_in),
      }),
    }),

  nameDesign: (recipe: DesignRecipe, s: StudioSettings) =>
    jsonFetch<DesignNames>('/api/ai/name-design', {
      method: 'POST',
      body: JSON.stringify({
        recipe,
        provider: s.aiProvider,
        endpoint_url: s.aiEndpointUrl,
        model_name: s.aiModelName,
        api_key: s.aiApiKey || undefined,
        allow_external: s.aiAllowExternal,
        user_opt_in: s.aiProvider !== 'mock',
      }),
    }),

  exportFile: async (
    recipe: DesignRecipe,
    format: 'svg' | 'dxf' | 'png' | 'zip',
    options?: {
      stroke_width_mm?: number;
      dxf_profile?: 'modern' | 'compatibility';
      png_mode?: 'material' | 'contour';
      png_dpi?: number;
      png_background?: string;
      layer_index?: number | null;
      allow_diagnostic?: boolean;
    }
  ): Promise<{ blob: Blob; filename: string }> => {
    const res = await fetch('/api/export', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ recipe, format, ...options }),
    });
    if (!res.ok) {
      throw new Error(errorMessage(await res.text()) || `Export failed (${res.status})`);
    }
    const cd = res.headers.get('Content-Disposition') || '';
    const m = cd.match(/filename="([^"]+)"/);
    const filename = m ? m[1] : `mandala.${format}`;
    return { blob: await res.blob(), filename };
  },
};

export function triggerBrowserDownload(blob: Blob, filename: string): void {
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}
