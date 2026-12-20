import React, { useState } from 'react';
import { Bot, Cpu, Eye, EyeOff, Flame, Palette, Radar, RotateCcw, Sliders, X } from 'lucide-react';
import { api } from '../api';
import {
  DEFAULT_SETTINGS,
  LASER_MACHINE_PRESETS,
  type StudioSettings,
} from '../settings';
import type { ModelServer, WorkSurface } from '../types';

export type SettingsTab = 'ai' | 'laser' | 'appearance' | 'export';

interface SettingsModalProps {
  open: boolean;
  initialTab: SettingsTab;
  settings: StudioSettings;
  onChange: (next: StudioSettings) => void;
  onApplyLaserProfileToDesign: (s: StudioSettings) => void;
  onClose: () => void;
}

const ENDPOINT_QUICK_FILLS = [
  {
    label: 'Local Ollama',
    provider: 'ollama' as const,
    url: 'http://127.0.0.1:11434/api/chat',
    model: 'llama3.2',
    external: false,
  },
  {
    label: 'Local vLLM',
    provider: 'openai_compatible' as const,
    url: 'http://127.0.0.1:8000/v1/chat/completions',
    model: 'local-model',
    external: false,
  },
  {
    label: 'Local llama.cpp',
    provider: 'openai_compatible' as const,
    url: 'http://127.0.0.1:8080/v1/chat/completions',
    model: 'local-model',
    external: false,
  },
  {
    label: 'Local LM Studio',
    provider: 'openai_compatible' as const,
    url: 'http://127.0.0.1:1234/v1/chat/completions',
    model: 'local-model',
    external: false,
  },
  {
    label: 'OpenAI (Paid API)',
    provider: 'openai_compatible' as const,
    url: 'https://api.openai.com/v1/chat/completions',
    model: 'gpt-4o-mini',
    external: true,
  },
  {
    label: 'OpenRouter (Paid API)',
    provider: 'openai_compatible' as const,
    url: 'https://openrouter.ai/api/v1/chat/completions',
    model: 'anthropic/claude-3.5-sonnet',
    external: true,
  },
  {
    label: 'Gemini OpenAI-Compat (Paid)',
    provider: 'openai_compatible' as const,
    url: 'https://generativelanguage.googleapis.com/v1beta/openai/chat/completions',
    model: 'gemini-2.5-flash',
    external: true,
  },
];

/** Computer and port of an address; empty while the address is being typed. */
function serverOf(url: string): string {
  try {
    return new URL(url).host;
  } catch {
    return '';
  }
}

export const SettingsModal: React.FC<SettingsModalProps> = ({
  open,
  initialTab,
  settings,
  onChange,
  onApplyLaserProfileToDesign,
  onClose,
}) => {
  const [tab, setTab] = useState<SettingsTab>(initialTab);
  const [scanning, setScanning] = useState(false);
  const [servers, setServers] = useState<ModelServer[]>([]);
  // Models of the server set below, with the address they belong to
  const [offered, setOffered] = useState<{ url: string; names: string[] }>({ url: '', names: [] });
  const [listing, setListing] = useState(false);
  const [endpointMsg, setEndpointMsg] = useState<string | null>(null);
  const [scanMsg, setScanMsg] = useState<string | null>(null);
  const [showKey, setShowKey] = useState(false);

  React.useEffect(() => {
    if (open) setTab(initialTab);
  }, [open, initialTab]);

  if (!open) return null;

  const update = (patch: Partial<StudioSettings>) => onChange({ ...settings, ...patch });

  const handleDiscover = async () => {
    setScanning(true);
    setScanMsg(null);
    try {
      const res = await api.discoverAIModels(settings.aiExtraScanHosts);
      setServers(res.servers);
      const found =
        res.servers.length > 0
          ? `Found ${res.servers.length} server${res.servers.length === 1 ? '' : 's'} with ${res.count} model${res.count === 1 ? '' : 's'}.`
          : 'No Ollama, vLLM, llama.cpp, or LM Studio server answered on this computer.';
      const withoutPort = res.no_answer.find((h) => !/:\d/.test(h));
      const silent = res.no_answer.length
        ? ` Nothing answered at ${res.no_answer.join(', ')}.${withoutPort ? ` If the server uses another port, add it, for example ${withoutPort}:9000.` : ''}`
        : '';
      setScanMsg(found + silent);
    } catch (err) {
      setScanMsg(err instanceof Error ? err.message : String(err));
    } finally {
      setScanning(false);
    }
  };

  /** Switch to another server. A key belongs to one server, so it is not carried over to the next one. */
  const chooseEndpoint = (provider: StudioSettings['aiProvider'], url: string, model: string, external: boolean) => {
    const keepKey = !settings.aiApiKey || serverOf(url) === serverOf(settings.aiEndpointUrl);
    update({
      aiProvider: provider,
      aiEndpointUrl: url,
      aiModelName: model,
      aiAllowExternal: external,
      ...(keepKey ? {} : { aiApiKey: '' }),
    });
    setEndpointMsg(keepKey ? null : 'The API key was cleared, because it belongs to the server used before.');
  };

  const handleListModels = async () => {
    setListing(true);
    setEndpointMsg(null);
    try {
      const { model_names: names } = await api.listAIModels(settings);
      setOffered({ url: settings.aiEndpointUrl, names });
      if (names.length > 0 && !names.includes(settings.aiModelName)) update({ aiModelName: names[0] });
      setEndpointMsg(names.length > 0 ? `This server offers: ${names.slice(0, 12).join(', ')}${names.length > 12 ? ', …' : ''}` : 'This server has no models.');
    } catch (err) {
      setEndpointMsg(err instanceof Error ? err.message : String(err));
    } finally {
      setListing(false);
    }
  };

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 p-4 backdrop-blur-sm"
      role="dialog"
      aria-modal="true"
      aria-label="Mandala Studio Settings"
    >
      <div className="flex max-h-[88vh] w-full max-w-3xl flex-col overflow-hidden rounded-lg border border-studio-border bg-studio-panel text-studio-ink shadow-2xl">
        {/* Header */}
        <div className="flex items-center justify-between border-b border-studio-border px-4 py-3">
          <div className="flex items-center gap-2">
            <Sliders className="h-4 w-4 text-studio-accent" />
            <h2 className="font-display text-base font-semibold">Studio Settings & Machine Profiles</h2>
          </div>
          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={() => onChange({ ...DEFAULT_SETTINGS })}
              className="flex items-center gap-1 rounded border border-studio-border bg-studio-bg px-2 py-1 text-xs text-studio-muted hover:text-studio-ink"
              title="Reset all settings to their defaults"
            >
              <RotateCcw className="h-3 w-3" /> Reset Defaults
            </button>
            <button
              type="button"
              onClick={onClose}
              aria-label="Close settings"
              className="rounded p-1 text-studio-muted hover:bg-white/10 hover:text-studio-ink"
            >
              <X className="h-4 w-4" />
            </button>
          </div>
        </div>

        {/* Tabs */}
        <div className="flex border-b border-studio-border bg-studio-bg/50 px-3 pt-2 gap-1 text-xs">
          {(
            [
              ['ai', 'AI & Models', <Bot key="ai" className="h-3.5 w-3.5" />],
              ['laser', 'Laser & Material', <Flame key="laser" className="h-3.5 w-3.5" />],
              ['appearance', 'Appearance', <Palette key="app" className="h-3.5 w-3.5" />],
              ['export', 'Export & Compute', <Cpu key="exp" className="h-3.5 w-3.5" />],
            ] as const
          ).map(([id, label, icon]) => (
            <button
              key={id}
              type="button"
              onClick={() => setTab(id)}
              className={`flex items-center gap-1.5 rounded-t border-b-2 px-3 py-2 font-medium transition-colors ${
                tab === id
                  ? 'border-studio-accent bg-studio-panel text-studio-accent'
                  : 'border-transparent text-studio-muted hover:text-studio-ink'
              }`}
            >
              {icon}
              <span>{label}</span>
            </button>
          ))}
        </div>

        {/* Body */}
        <div className="flex-1 overflow-y-auto p-4 space-y-4 text-xs">
          {/* TAB 1: AI & MODELS */}
          {tab === 'ai' && (
            <div className="space-y-4">
              <div className="rounded-md border border-studio-border bg-studio-bg/60 p-3 space-y-2.5">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div>
                    <div className="font-semibold">Discover Local Models</div>
                    <div className="text-[11px] text-studio-muted">
                      Finds Ollama, vLLM, llama.cpp, LM Studio, and similar servers on this computer, and on other computers you name.
                    </div>
                  </div>
                  <button
                    type="button"
                    disabled={scanning}
                    onClick={handleDiscover}
                    className="flex items-center gap-1.5 rounded bg-studio-accent px-3 py-1.5 font-medium text-white hover:bg-studio-accentHover disabled:opacity-50"
                  >
                    <Radar className={`h-3.5 w-3.5 ${scanning ? 'animate-spin' : ''}`} />
                    {scanning ? 'Scanning...' : 'Scan Local Models'}
                  </button>
                </div>

                <div className="flex items-center gap-2">
                  <label className="text-[11px] text-studio-muted whitespace-nowrap">Extra LAN hosts (optional):</label>
                  <input
                    type="text"
                    value={settings.aiExtraScanHosts}
                    onChange={(e) => update({ aiExtraScanHosts: e.target.value })}
                    placeholder="e.g. 192.168.1.20, 192.168.1.21:9000"
                    title="Addresses of other computers, separated by commas. Add the port if the server does not use a usual one."
                    className="flex-1 rounded border border-studio-border bg-studio-panel px-2 py-1 font-mono text-[11px]"
                  />
                </div>

                {scanMsg && <div className="text-[11px] text-studio-muted" role="status">{scanMsg}</div>}

                {servers.length > 0 && (
                  <div className="max-h-64 space-y-2 overflow-y-auto pt-1" data-testid="model-servers">
                    {servers.map((server) => (
                      <div key={server.base_url} className="rounded border border-studio-border bg-studio-panel">
                        <div className="flex items-center justify-between gap-2 px-2.5 py-1.5">
                          <div className="min-w-0 truncate">
                            <span className="font-medium">{server.software}</span>{' '}
                            <span className="font-mono text-[10px] text-studio-muted">{server.base_url}</span>
                          </div>
                          {server.needs_key && (
                            <button
                              type="button"
                              onClick={() => {
                                chooseEndpoint(server.provider, server.endpoint_url, '', !server.local);
                                setEndpointMsg(`This ${server.software} needs an API key. Enter it, then press List models.`);
                              }}
                              className="shrink-0 rounded bg-studio-accent px-2.5 py-1 text-[11px] font-medium text-white hover:bg-studio-accentHover"
                            >
                              Use with API key
                            </button>
                          )}
                        </div>
                        {!server.needs_key && server.model_names.length === 0 && (
                          <div className="border-t border-studio-border px-2.5 py-1 text-[11px] text-studio-muted">No models installed.</div>
                        )}
                        {server.model_names.map((model) => {
                          const inUse =
                            settings.aiProvider !== 'mock' && settings.aiEndpointUrl === server.endpoint_url && settings.aiModelName === model;
                          return (
                            <div key={model} className="flex items-center justify-between gap-2 border-t border-studio-border px-2.5 py-1">
                              <span className="min-w-0 truncate font-mono text-[11px]" title={model}>{model}</span>
                              <button
                                type="button"
                                aria-pressed={inUse}
                                aria-label={`Use ${model} from ${server.software}`}
                                onClick={() => chooseEndpoint(server.provider, server.endpoint_url, model, !server.local)}
                                className="shrink-0 rounded border border-studio-accent px-2.5 py-0.5 text-[11px] font-medium text-studio-accent hover:bg-studio-accent hover:text-white aria-pressed:bg-studio-accent aria-pressed:text-white"
                              >
                                {inUse ? 'In use' : 'Use'}
                              </button>
                            </div>
                          );
                        })}
                      </div>
                    ))}
                  </div>
                )}
              </div>

              {/* Manual / Paid Endpoint Configuration */}
              <div className="rounded-md border border-studio-border bg-studio-bg/60 p-3 space-y-3">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="font-semibold">Manual or Paid API Endpoint</div>
                  <div className="flex flex-wrap gap-1">
                    {ENDPOINT_QUICK_FILLS.map((q) => (
                      <button
                        key={q.label}
                        type="button"
                        onClick={() =>
                          chooseEndpoint(q.provider, q.url, q.model, q.external)
                        }
                        className="rounded border border-studio-border bg-studio-panel px-2 py-0.5 text-[10px] text-studio-muted hover:border-studio-accent hover:text-studio-ink"
                      >
                        {q.label}
                      </button>
                    ))}
                  </div>
                </div>

                <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-2">
                  <label className="space-y-1">
                    <span className="text-studio-muted">Provider Protocol</span>
                    <select
                      value={settings.aiProvider}
                      onChange={(e) =>
                        update({ aiProvider: e.target.value as StudioSettings['aiProvider'] })
                      }
                      className="w-full rounded border border-studio-border bg-studio-panel px-2 py-1.5 text-xs"
                    >
                      <option value="mock">Built-in Offline Optimizer (Verified Repair, No LLM)</option>
                      <option value="ollama">Ollama Chat API (/api/chat)</option>
                      <option value="openai_compatible">OpenAI-Compatible (/v1/chat/completions — Local or Paid)</option>
                    </select>
                  </label>

                  <label className="space-y-1">
                    <span className="text-studio-muted">Model Name</span>
                    <div className="flex gap-1.5">
                      <input
                        type="text"
                        list="ai-model-names"
                        value={settings.aiModelName}
                        onChange={(e) => update({ aiModelName: e.target.value })}
                        placeholder="e.g. llama3.2, gpt-4o-mini, claude-3.5-sonnet"
                        className="min-w-0 flex-1 rounded border border-studio-border bg-studio-panel px-2 py-1.5 font-mono text-xs"
                      />
                      <datalist id="ai-model-names">
                        {offered.url === settings.aiEndpointUrl && offered.names.map((n) => <option key={n} value={n} />)}
                      </datalist>
                      <button
                        type="button"
                        disabled={listing || settings.aiProvider === 'mock'}
                        onClick={handleListModels}
                        title="Ask the server below which models it offers, with the API key if you entered one"
                        className="shrink-0 rounded border border-studio-border bg-studio-panel px-2 text-studio-muted hover:border-studio-accent hover:text-studio-ink disabled:opacity-50"
                      >
                        {listing ? 'Asking...' : 'List models'}
                      </button>
                    </div>
                  </label>

                  <label className="space-y-1 sm:col-span-2">
                    <span className="text-studio-muted">Endpoint URL</span>
                    <input
                      type="text"
                      value={settings.aiEndpointUrl}
                      onChange={(e) => update({ aiEndpointUrl: e.target.value })}
                      placeholder="http://127.0.0.1:11434/api/chat or https://api.openai.com/v1/chat/completions"
                      className="w-full rounded border border-studio-border bg-studio-panel px-2 py-1.5 font-mono text-xs"
                    />
                  </label>

                  <label className="space-y-1 sm:col-span-2">
                    <span className="text-studio-muted">API Key (optional — stored only in this browser, never saved in Design DNA recipes)</span>
                    <div className="flex gap-1.5">
                      <input
                        type={showKey ? 'text' : 'password'}
                        value={settings.aiApiKey}
                        onChange={(e) => update({ aiApiKey: e.target.value })}
                        placeholder="sk-... (leave blank for local Ollama / vLLM)"
                        className="flex-1 rounded border border-studio-border bg-studio-panel px-2 py-1.5 font-mono text-xs"
                      />
                      <button
                        type="button"
                        onClick={() => setShowKey((s) => !s)}
                        className="rounded border border-studio-border bg-studio-panel px-2 text-studio-muted hover:text-studio-ink"
                      >
                        {showKey ? <EyeOff className="h-3.5 w-3.5" /> : <Eye className="h-3.5 w-3.5" />}
                      </button>
                    </div>
                  </label>
                </div>

                {endpointMsg && <div className="break-words text-[11px] text-studio-muted" role="status">{endpointMsg}</div>}

                <label className="flex items-center gap-2 pt-1">
                  <input
                    type="checkbox"
                    checked={settings.aiAllowExternal}
                    onChange={(e) => update({ aiAllowExternal: e.target.checked })}
                    className="accent-studio-accent"
                  />
                  <span className="text-[11px] text-studio-muted">
                    Allow outbound requests to non-localhost / paid API endpoints (explicit opt-in)
                  </span>
                </label>
              </div>
            </div>
          )}

          {/* TAB 2: LASER MACHINE & MATERIAL */}
          {tab === 'laser' && (
            <div className="space-y-4">
              <div className="rounded-md border border-studio-border bg-studio-bg/60 p-3 space-y-2.5">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div>
                    <div className="font-semibold">Laser Profiles</div>
                    <div className="text-[11px] text-studio-muted">
                      Pick the closest profile, then adjust it below. Its kerf is only a typical value: cut the coupon, measure it, and enter your own.
                    </div>
                  </div>
                  <a
                    href="/api/calibration/coupon.svg"
                    download="mandala-calibration-coupon-50x30mm.svg"
                    className="rounded border border-studio-accent/70 bg-studio-accent/15 px-2.5 py-1 font-medium text-studio-accent hover:bg-studio-accent hover:text-white"
                  >
                    Download 50×30 mm Kerf Coupon
                  </a>
                </div>

                <div className="grid grid-cols-1 gap-1.5 sm:grid-cols-2">
                  {LASER_MACHINE_PRESETS.map((preset) => (
                    <button
                      key={preset.id}
                      type="button"
                      aria-pressed={settings.laserProfileName === preset.patch.laserProfileName}
                      onClick={() => update(preset.patch)}
                      className="rounded border border-studio-border aria-pressed:border-studio-accent bg-studio-panel px-2.5 py-1.5 text-left text-[11px] hover:border-studio-accent"
                    >
                      <div className="font-medium text-studio-ink">{preset.label}</div>
                    </button>
                  ))}
                </div>
              </div>

              <div className="grid grid-cols-2 gap-3 sm:grid-cols-3">
                <label className="space-y-1 col-span-2 sm:col-span-3">
                  <span className="text-studio-muted">Profile Name</span>
                  <input
                    type="text"
                    value={settings.laserProfileName}
                    onChange={(e) => update({ laserProfileName: e.target.value })}
                    className="w-full rounded border border-studio-border bg-studio-bg px-2 py-1 text-xs"
                  />
                </label>

                <label className="space-y-1">
                  <span className="text-studio-muted">Bed Width (mm)</span>
                  <input type="number" min={50} max={3000} step={10} value={settings.bedWidthMm} onChange={(e) => update({ bedWidthMm: Number(e.target.value) })} className="w-full rounded border border-studio-border bg-studio-bg px-2 py-1 font-mono text-xs" />
                </label>
                <label className="space-y-1">
                  <span className="text-studio-muted">Bed Height (mm)</span>
                  <input type="number" min={50} max={3000} step={10} value={settings.bedHeightMm} onChange={(e) => update({ bedHeightMm: Number(e.target.value) })} className="w-full rounded border border-studio-border bg-studio-bg px-2 py-1 font-mono text-xs" />
                </label>
                <label className="space-y-1">
                  <span className="text-studio-muted">Stock Thickness (mm)</span>
                  <input type="number" min={0.2} max={25.4} step={0.125} value={settings.stockThicknessMm} onChange={(e) => update({ stockThicknessMm: Number(e.target.value) })} className="w-full rounded border border-studio-border bg-studio-bg px-2 py-1 font-mono text-xs" />
                </label>

                <label className="space-y-1">
                  <span className="text-studio-muted">{settings.kerfMm > 0 && !settings.kerfCalibrated ? 'Full Kerf (mm), typical' : 'Measured Full Kerf (mm)'}</span>
                  <input
                    type="number"
                    min={0}
                    max={1.5}
                    step={0.01}
                    value={settings.kerfMm}
                    onChange={(e) => {
                      const k = Number(e.target.value);
                      update({ kerfMm: k, kerfCalibrated: k > 0 });
                    }}
                    className="w-full rounded border border-studio-border bg-studio-bg px-2 py-1 font-mono text-xs"
                  />
                </label>
                <label className="space-y-1">
                  <span className="text-studio-muted">Kerf Compensation</span>
                  <select value={settings.kerfCompensation} onChange={(e) => update({ kerfCompensation: e.target.value as StudioSettings['kerfCompensation'] })} className="w-full rounded border border-studio-border bg-studio-bg px-2 py-1 text-xs">
                    <option value="external_cam">External CAM (Recommended)</option>
                    <option value="internal_engine">Internal Engine (k/2 offset)</option>
                    <option value="off">Off</option>
                  </select>
                </label>
                <label className="flex items-end pb-1 gap-2">
                  <input type="checkbox" checked={settings.kerfCalibrated} onChange={(e) => update({ kerfCalibrated: e.target.checked })} className="accent-studio-accent" />
                  <span className="text-[11px]">I measured this kerf</span>
                </label>

                <label className="space-y-1">
                  <span className="text-studio-muted">Min Bridge Width (mm)</span>
                  <input type="number" min={0.5} max={15} step={0.1} value={settings.minBridgeWidthMm} onChange={(e) => update({ minBridgeWidthMm: Number(e.target.value) })} className="w-full rounded border border-studio-border bg-studio-bg px-2 py-1 font-mono text-xs" />
                </label>
                <label className="space-y-1">
                  <span className="text-studio-muted">Min Opening Width (mm)</span>
                  <input type="number" min={0.5} max={20} step={0.1} value={settings.minOpeningWidthMm} onChange={(e) => update({ minOpeningWidthMm: Number(e.target.value) })} className="w-full rounded border border-studio-border bg-studio-bg px-2 py-1 font-mono text-xs" />
                </label>
                <label className="space-y-1">
                  <span className="text-studio-muted">Max Cut Density (mm/cm²)</span>
                  <input type="number" min={5} max={200} step={1} value={settings.maxCutDensityMmPerCm2} onChange={(e) => update({ maxCutDensityMmPerCm2: Number(e.target.value) })} className="w-full rounded border border-studio-border bg-studio-bg px-2 py-1 font-mono text-xs" />
                </label>

                <label className="space-y-1">
                  <span className="text-studio-muted">Cut Speed (mm/s, opt.)</span>
                  <input type="number" min={1} max={500} value={settings.laserSpeedMmS ?? ''} onChange={(e) => update({ laserSpeedMmS: e.target.value ? Number(e.target.value) : null })} placeholder="Optional" className="w-full rounded border border-studio-border bg-studio-bg px-2 py-1 font-mono text-xs" />
                </label>
                <label className="space-y-1">
                  <span className="text-studio-muted">Pierce Delay (s, opt.)</span>
                  <input type="number" min={0} max={5} step={0.01} value={settings.pierceDelayS ?? ''} onChange={(e) => update({ pierceDelayS: e.target.value ? Number(e.target.value) : null })} placeholder="Optional" className="w-full rounded border border-studio-border bg-studio-bg px-2 py-1 font-mono text-xs" />
                </label>
                <label className="space-y-1">
                  <span className="text-studio-muted">Machine Rate ($/hr, opt.)</span>
                  <input type="number" min={0} max={500} value={settings.hourlyRate ?? ''} onChange={(e) => update({ hourlyRate: e.target.value ? Number(e.target.value) : null })} placeholder="Optional" className="w-full rounded border border-studio-border bg-studio-bg px-2 py-1 font-mono text-xs" />
                </label>
              </div>

              <div className="flex justify-end pt-1">
                <button
                  type="button"
                  onClick={() => onApplyLaserProfileToDesign(settings)}
                  className="rounded bg-studio-accent px-4 py-1.5 font-medium text-white hover:bg-studio-accentHover"
                >
                  Apply Laser Profile to Current Design
                </button>
              </div>
            </div>
          )}

          {/* TAB 3: APPEARANCE */}
          {tab === 'appearance' && (
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
              <div className="space-y-1.5">
                <span className="font-medium">Studio UI Theme</span>
                <div className="flex gap-2">
                  {(['dark', 'light'] as const).map((t) => (
                    <button
                      key={t}
                      type="button"
                      onClick={() => update({ theme: t })}
                      className={`flex-1 rounded border py-2 font-medium capitalize ${
                        settings.theme === t
                          ? 'border-studio-accent bg-studio-accent/15 text-studio-accent'
                          : 'border-studio-border bg-studio-bg text-studio-muted'
                      }`}
                    >
                      {t} Mode
                    </button>
                  ))}
                </div>
              </div>

              <label className="space-y-1.5">
                <span className="font-medium">Default Display Units</span>
                <select value={settings.defaultUnit} onChange={(e) => update({ defaultUnit: e.target.value as 'mm' | 'in' })} className="w-full rounded border border-studio-border bg-studio-bg px-2.5 py-2 text-xs">
                  <option value="mm">Millimeters (mm)</option>
                  <option value="in">Inches (decimal & fractional)</option>
                </select>
              </label>

              <label className="space-y-1.5">
                <span className="font-medium">Default Canvas Work Surface</span>
                <select value={settings.defaultWorkSurface} onChange={(e) => update({ defaultWorkSurface: e.target.value as WorkSurface })} className="w-full rounded border border-studio-border bg-studio-bg px-2.5 py-2 text-xs">
                  <option value="parchment">Warm Parchment</option>
                  <option value="dark">Obsidian Dark</option>
                  <option value="checkerboard">Transparent Checkerboard</option>
                </select>
              </label>

              <label className="space-y-1.5">
                <span className="font-medium">Monitor Calibration (PPI for 1:1 scale)</span>
                <input type="number" min={50} max={400} value={settings.monitorPpi} onChange={(e) => update({ monitorPpi: Number(e.target.value) })} className="w-full rounded border border-studio-border bg-studio-bg px-2.5 py-2 font-mono text-xs" />
              </label>

              <label className="space-y-1.5">
                <span className="font-medium">Interactive Draft Debounce (ms)</span>
                <input type="number" min={30} max={300} step={10} value={settings.draftDebounceMs} onChange={(e) => update({ draftDebounceMs: Number(e.target.value) })} className="w-full rounded border border-studio-border bg-studio-bg px-2.5 py-2 font-mono text-xs" />
              </label>
            </div>
          )}

          {/* TAB 4: EXPORT & COMPUTE */}
          {tab === 'export' && (
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
              <label className="space-y-1.5">
                <span className="font-medium">Default One-Click Export Format</span>
                <select value={settings.defaultExportFormat} onChange={(e) => update({ defaultExportFormat: e.target.value as StudioSettings['defaultExportFormat'] })} className="w-full rounded border border-studio-border bg-studio-bg px-2.5 py-2 text-xs">
                  <option value="svg">SVG (mm, hairlines)</option>
                  <option value="dxf">DXF (mm, $INSUNITS=4)</option>
                  <option value="png">PNG (High-DPI Preview)</option>
                  <option value="zip">All Layers ZIP Bundle</option>
                </select>
              </label>

              <label className="space-y-1.5">
                <span className="font-medium">DXF Compatibility Profile</span>
                <select value={settings.dxfProfile} onChange={(e) => update({ dxfProfile: e.target.value as 'modern' | 'compatibility' })} className="w-full rounded border border-studio-border bg-studio-bg px-2.5 py-2 text-xs">
                  <option value="modern">Modern (R2010 — Exact Circles & Polylines)</option>
                  <option value="compatibility">Compatibility (R2000 — Simple Closed Polylines)</option>
                </select>
              </label>

              <label className="space-y-1.5">
                <span className="font-medium">SVG Hairline Stroke Width (mm)</span>
                <input type="number" min={0.05} max={2.0} step={0.05} value={settings.svgStrokeWidthMm} onChange={(e) => update({ svgStrokeWidthMm: Number(e.target.value) })} className="w-full rounded border border-studio-border bg-studio-bg px-2.5 py-2 font-mono text-xs" />
              </label>

              <label className="space-y-1.5">
                <span className="font-medium">PNG Resolution (DPI)</span>
                <select value={settings.pngDpi} onChange={(e) => update({ pngDpi: Number(e.target.value) })} className="w-full rounded border border-studio-border bg-studio-bg px-2.5 py-2 text-xs">
                  <option value={150}>150 DPI (Fast)</option>
                  <option value={300}>300 DPI (Standard Print — 3600px @ 12 in)</option>
                  <option value={600}>600 DPI (Ultra High-Res Tiled)</option>
                </select>
              </label>

              <label className="space-y-1.5">
                <span className="font-medium">PNG Background</span>
                <select value={settings.pngBackground} onChange={(e) => update({ pngBackground: e.target.value as 'transparent' | 'white' })} className="w-full rounded border border-studio-border bg-studio-bg px-2.5 py-2 text-xs">
                  <option value="transparent">Transparent Alpha</option>
                  <option value="white">Solid White</option>
                </select>
              </label>

              <label className="space-y-1.5">
                <span className="font-medium">Compute Backend Preference</span>
                <select value={settings.computeBackend} onChange={(e) => update({ computeBackend: e.target.value as 'auto' | 'cpu' | 'cuda' })} className="w-full rounded border border-studio-border bg-studio-bg px-2.5 py-2 text-xs">
                  <option value="auto">Auto (Authoritative CPU; GPU only when verified ≥20% faster)</option>
                  <option value="cpu">CPU Only</option>
                  <option value="cuda">CUDA Preferred (Dense Fields, CPU Parity Fallback)</option>
                </select>
              </label>
            </div>
          )}
        </div>

        {/* Footer */}
        <div className="flex items-center justify-between border-t border-studio-border bg-studio-bg/40 px-4 py-2.5 text-[11px] text-studio-muted">
          <span>Settings are saved automatically in this browser with universal defaults.</span>
          <button
            type="button"
            onClick={onClose}
            className="rounded bg-studio-accent px-4 py-1 text-xs font-medium text-white hover:bg-studio-accentHover"
          >
            Done
          </button>
        </div>
      </div>
    </div>
  );
};
