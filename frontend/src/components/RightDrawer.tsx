import React, { useEffect, useState } from 'react';
import {
  Bot,
  Copy,
  Download,
  Dna,
  Eye,
  EyeOff,
  FolderOpen,
  Grid2x2,
  Layers,
  ListTree,
  Save,
  Sparkles,
  Trash2,
  Upload,
  X,
} from 'lucide-react';
import { api, newSeed } from '../api';
import type { StudioSettings } from '../settings';
import type {
  CapabilitiesResponse,
  DesignRecipe,
  MultilayerStackData,
  PreviewData,
  RightTab,
  Thumbnail,
  ValidationFinding,
} from '../types';
import { LayersPanel } from './LayersPanel';

interface RightDrawerProps {
  documentVersion: number;
  activeTab: RightTab;
  onTabChange: (t: RightTab) => void;
  capabilities: CapabilitiesResponse;
  recipe: DesignRecipe;
  preview: PreviewData | null;
  multilayerStack: MultilayerStackData | null;
  onApplyRecipe: (next: DesignRecipe, label: string) => void;
  onMultilayerChange: (key: string, val: number | string) => void;
  onToggleLayerVisibility: (idx: number) => void;
  layersBusy: boolean;
  onShowOnlyLayer: (idx: number | null) => void;
  onExportLayers: () => void;
  savedProjects: Array<{ id: string; name: string; recipe_hash: string; updated_at: string }>;
  onLoadProject: (id: string) => void;
  onDeleteProject: (id: string) => void;
  /** The saved project that is open, or null for a design that was never saved. */
  projectId: string | null;
  saved: boolean;
  onRename: (name: string) => void;
  saving: boolean;
  onSave: () => void;
  onSaveCopy: () => void;
  onDownloadRecipe: () => void;
  onOpenFile: () => void;
  settings: StudioSettings;
  onOpenAISettings: () => void;
  aiAutoRequest?: { id: number; prompt: string; findings: ValidationFinding[] } | null;
}

const MiniContourThumb = React.memo(function MiniContourThumb({ contours, bounds_mm, className = 'h-24' }: Thumbnail & { className?: string }) {
  const [minx, miny, maxx, maxy] = bounds_mm;
  const w = Math.max(1, maxx - minx);
  const h = Math.max(1, maxy - miny);
  const d = contours
    .map((c) => (c.points.length >= 3 ? 'M' + c.points.map((p) => `${p[0].toFixed(1)},${p[1].toFixed(1)}`).join('L') + 'Z' : ''))
    .join('');
  return (
    <svg viewBox={`${minx - 4} ${miny - 4} ${w + 8} ${h + 8}`} className={`${className} w-full rounded bg-[#f5f0e6]`}>
      <path d={d} fill="#2f2433" fillRule="evenodd" />
    </svg>
  );
});

interface EvoParent extends Thumbnail {
  id: number;
  label: string;
  recipe: DesignRecipe;
}

const MAX_PARENTS = 4;

/** Parts of a design that can be left out, with the ids the geometry engine knows them by. */
function designParts(recipe: DesignRecipe, nameOf: (construction: string) => string) {
  const p = recipe.parameters;
  const framed = recipe.envelope_options.outer_shape !== 'off';
  const hidden = new Set(recipe.construction_tree.filter((n) => !n.visible).map((n) => n.id));
  const hasSecondary = p['motif.secondary'] !== 'none';
  const parts = [
    { id: 'frame', op: 'frame', name: 'Outer shape and frame', detail: `${p['global.base_shape']}, ${p['frame.material_width_mm']} mm wide`, visible: framed, fixed: false },
    {
      id: 'node_primary', op: 'pattern_region', name: 'Main pattern', detail: nameOf(String(p['motif.primary'])), visible: !hidden.has('node_primary'),
      fixed: !hidden.has('node_primary') && (!hasSecondary || hidden.has('node_secondary')),
    },
  ];
  if (hasSecondary) {
    parts.push({
      id: 'node_secondary', op: 'inlay', name: 'Second pattern', detail: nameOf(String(p['motif.secondary'])), visible: !hidden.has('node_secondary'),
      fixed: !hidden.has('node_secondary') && hidden.has('node_primary'),
    });
  }
  if (framed && Number(p['interconnect.bridge_count']) > 0) {
    parts.push({ id: 'node_bridges', op: 'bridges', name: 'Support bars', detail: `${p['interconnect.bridge_count']} bars from the pattern to the frame`, visible: !hidden.has('node_bridges'), fixed: false });
  }
  if (framed && p['frame.border_ornament'] !== 'plain') {
    parts.push({ id: 'node_border', op: 'frame', name: 'Border ornament', detail: String(p['frame.border_ornament']).replace(/_/g, ' '), visible: !hidden.has('node_border'), fixed: false });
  }
  if (framed && p['global.base_shape'] !== 'circle' && p['frame.corner_treatment'] !== 'sharp') {
    parts.push({ id: 'node_corners', op: 'frame', name: 'Corner ornaments', detail: String(p['frame.corner_treatment']).replace(/_/g, ' '), visible: !hidden.has('node_corners'), fixed: false });
  }
  return parts;
}

export const RightDrawer: React.FC<RightDrawerProps> = ({
  documentVersion,
  activeTab,
  onTabChange,
  capabilities,
  recipe,
  preview,
  multilayerStack,
  onApplyRecipe,
  onMultilayerChange,
  onToggleLayerVisibility,
  layersBusy,
  onShowOnlyLayer,
  onExportLayers,
  savedProjects,
  projectId,
  saved,
  onRename,
  saving,
  onSave,
  onSaveCopy,
  onDownloadRecipe,
  onOpenFile,
  onLoadProject,
  onDeleteProject,
  settings,
  onOpenAISettings,
  aiAutoRequest,
}) => {
  const nameOf = (construction: string) =>
    capabilities.constructions.find((c) => c.id === construction)?.name ?? construction.replace(/_/g, ' ');

  // Variations state
  const [varCount, setVarCount] = useState(12);
  const [varStrength, setVarStrength] = useState(0.35);
  const [varLoading, setVarLoading] = useState(false);
  const [varTiles, setVarTiles] = useState<Awaited<ReturnType<typeof api.variations>>['tiles']>([]);
  const [varNote, setVarNote] = useState<string | null>(null);

  // Evolution state
  const [evoParents, setEvoParents] = useState<EvoParent[]>([]);
  const [evoLoading, setEvoLoading] = useState(false);
  const [evoOffspring, setEvoOffspring] = useState<Awaited<ReturnType<typeof api.evolve>>['offspring']>([]);
  const [evoError, setEvoError] = useState<string | null>(null);

  const [confirmDelete, setConfirmDelete] = useState<string | null>(null);

  // AI state (synced from StudioSettings)
  const [aiPrompt, setAiPrompt] = useState('');
  const [aiLoading, setAiLoading] = useState(false);
  const [aiError, setAiError] = useState<string | null>(null);
  const [aiResult, setAiResult] = useState<Awaited<ReturnType<typeof api.proposeAI>> | null>(null);

  const proposalRequest = React.useRef(0);
  const variationRequest = React.useRef(0);

  // A proposal contains an entire recipe. Never offer it after its input changed.
  React.useLayoutEffect(() => {
    proposalRequest.current++;
    setAiResult(null);
    setAiError(null);
    setAiLoading(false);
  }, [recipe, projectId, documentVersion]);

  React.useLayoutEffect(() => {
    variationRequest.current++;
    setVarTiles([]);
    setVarNote(null);
    setVarLoading(false);
  }, [documentVersion]);

  const runVariations = async (base = recipe, count = varCount) => {
    const request = ++variationRequest.current;
    setVarTiles([]);
    setVarLoading(true);
    setVarNote(null);
    try {
      const res = await api.variations(base, count, varStrength, newSeed());
      if (request !== variationRequest.current) return;
      setVarTiles(res.tiles);
      if (res.generated < count) {
        setVarNote(`Found ${res.generated} different designs. Use a higher strength or unlock more settings to get more.`);
      }
    } catch (err) {
      if (request !== variationRequest.current) return;
      setVarNote(err instanceof Error ? err.message : String(err));
    } finally {
      if (request === variationRequest.current) setVarLoading(false);
    }
  };

  const addParent = (parent: Omit<EvoParent, 'id'>) =>
    setEvoParents((list) =>
      list.length < MAX_PARENTS && !list.some((p) => p.recipe === parent.recipe)
        ? [...list, { ...parent, id: Math.max(0, ...list.map((p) => p.id)) + 1 }]
        : list
    );
  const removeParent = (parentRecipe: DesignRecipe) => setEvoParents((list) => list.filter((p) => p.recipe !== parentRecipe));
  const isParent = (candidate: DesignRecipe) => evoParents.some((p) => p.recipe === candidate);

  const runEvolution = async () => {
    if (evoParents.length < 2) return;
    setEvoLoading(true);
    setEvoError(null);
    try {
      const res = await api.evolve(evoParents.map((p) => p.recipe), newSeed());
      setEvoOffspring(res.offspring);
      if (res.offspring.length === 0) setEvoError('These parents gave no usable designs. Try other parents.');
    } catch (err) {
      setEvoError(err instanceof Error ? err.message : String(err));
    } finally {
      setEvoLoading(false);
    }
  };

  /** Star button that picks a design as a parent, or drops it again. */
  const parentButton = (tile: Thumbnail & { recipe: DesignRecipe; primary: string }) => {
    const picked = isParent(tile.recipe);
    const full = !picked && evoParents.length >= MAX_PARENTS;
    return (
      <button
        type="button"
        aria-pressed={picked}
        disabled={full}
        onClick={() =>
          picked
            ? removeParent(tile.recipe)
            : addParent({ recipe: tile.recipe, label: nameOf(tile.primary), contours: tile.contours, bounds_mm: tile.bounds_mm })
        }
        title={
          picked ? 'Remove from the parents' : full ? `${MAX_PARENTS} parents are picked already` : 'Pick as a parent to mix in the Evolve tab'
        }
        className={`rounded border px-1.5 py-0.5 text-[10px] disabled:opacity-40 ${
          picked ? 'border-studio-accent bg-studio-accent/20 text-studio-accent' : 'border-studio-border text-studio-muted hover:text-studio-ink'
        }`}
      >
        {picked ? 'Parent ✓' : '+ Parent'}
      </button>
    );
  };

  const runAI = async (overridePrompt?: string, overrideFindings?: ValidationFinding[]) => {
    const promptToRun = (overridePrompt ?? aiPrompt).trim();
    if (!promptToRun) return;
    const request = ++proposalRequest.current;
    setAiLoading(true);
    setAiError(null);
    setAiResult(null);
    try {
      const res = await api.proposeAI(
        promptToRun,
        recipe,
        settings.aiProvider,
        settings.aiEndpointUrl,
        settings.aiModelName,
        overrideFindings,
        {
          api_key: settings.aiApiKey,
          allow_external: settings.aiAllowExternal,
          user_opt_in: settings.aiProvider !== 'mock',
        }
      );
      if (request === proposalRequest.current) setAiResult(res);
    } catch (err) {
      if (request !== proposalRequest.current) return;
      setAiError(err instanceof Error ? err.message : String(err));
    } finally {
      if (request === proposalRequest.current) setAiLoading(false);
    }
  };

  useEffect(() => {
    if (!aiAutoRequest) return;
    setAiPrompt(aiAutoRequest.prompt);
    void runAI(aiAutoRequest.prompt, aiAutoRequest.findings);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [aiAutoRequest?.id]);

  const toggleNode = (id: string, op: string, name: string, visible: boolean) => {
    if (id === 'frame') {
      onApplyRecipe({ ...recipe, envelope_options: { ...recipe.envelope_options, outer_shape: visible ? 'off' : 'on' } }, 'Toggle outer shape');
      return;
    }
    // Only hidden parts are stored, so showing everything again gives the original design back
    const others = recipe.construction_tree.filter((n) => n.id !== id && !n.visible);
    const construction_tree = visible ? [...others, { id, name, op, visible: false, locked: false, params: {} }] : others;
    onApplyRecipe({ ...recipe, construction_tree }, `Toggle ${name}`);
  };

  const tabs: { id: RightTab; label: string; icon: React.ReactNode }[] = [
    { id: 'variations', label: 'Vary', icon: <Grid2x2 className="h-3.5 w-3.5" /> },
    { id: 'evolution', label: 'Evolve', icon: <Dna className="h-3.5 w-3.5" /> },
    { id: 'layers', label: 'Layers', icon: <Layers className="h-3.5 w-3.5" /> },
    { id: 'tree', label: 'Parts', icon: <ListTree className="h-3.5 w-3.5" /> },
    { id: 'history', label: 'Files', icon: <FolderOpen className="h-3.5 w-3.5" /> },
    { id: 'ai', label: 'AI', icon: <Bot className="h-3.5 w-3.5" /> },
  ];

  return (
    <aside className="flex h-full w-full flex-col border-l border-studio-border bg-studio-panel">
      <div className="grid grid-cols-6 border-b border-studio-border bg-studio-bg/50 p-1 gap-0.5">
        {tabs.map((t) => (
          <button
            key={t.id}
            type="button"
            onClick={() => onTabChange(t.id)}
            className={`flex flex-col items-center justify-center gap-0.5 rounded py-1 text-[10px] font-medium transition-colors ${
              activeTab === t.id ? 'bg-studio-accent text-white' : 'text-studio-muted hover:bg-white/5 hover:text-studio-ink'
            }`}
          >
            {t.icon}
            <span>{t.label}</span>
          </button>
        ))}
      </div>

      <div className="flex-1 overflow-y-auto p-2.5 space-y-3">
        {/* VARIATIONS */}
        {activeTab === 'variations' && (
          <div className="space-y-2.5">
            <div className="flex items-center justify-between">
              <span className="text-xs font-semibold">Variations</span>
              <button
                type="button"
                disabled={varLoading}
                onClick={() => void runVariations()}
                className="flex items-center gap-1 rounded bg-studio-accent px-2.5 py-1 text-xs font-medium text-white hover:bg-studio-accentHover disabled:opacity-50"
              >
                <Sparkles className="h-3 w-3" /> {varLoading ? 'Drawing…' : varTiles.length > 0 ? 'Generate new set' : 'Generate'}
              </button>
            </div>
            <p className="text-[11px] leading-relaxed text-studio-muted">
              Random changes to the design on the canvas. Locked settings, size, and laser limits stay as they are.
            </p>
            <label className="block space-y-0.5 text-[11px]">
              <span className="flex justify-between">
                <span>How many</span>
                <span className="font-mono">{varCount}</span>
              </span>
              <input type="range" min={4} max={24} step={1} value={varCount} onChange={(e) => setVarCount(Number(e.target.value))} className="w-full accent-studio-accent" />
            </label>
            <label className="block space-y-0.5 text-[11px]">
              <span className="flex justify-between">
                <span>Strength</span>
                <span className="font-mono">{Math.round(varStrength * 100)}%</span>
              </span>
              <input type="range" min={0.1} max={0.9} step={0.05} value={varStrength} onChange={(e) => setVarStrength(Number(e.target.value))} className="w-full accent-studio-accent" />
              <span className="block text-[10px] text-studio-muted">
                Chance that each setting changes, and how far it may move. Low stays close to your design, high can replace the pattern.
              </span>
            </label>
            {varNote && <p className="text-[11px] text-amber-500">{varNote}</p>}

            {varTiles.length > 0 && (
              <p className="text-[10px] text-studio-muted">
                {varTiles.length} designs generated. <strong>Use</strong> puts a design on the canvas (Undo brings yours back). <strong>+ Parent</strong> picks it for mixing in the
                Evolve tab{evoParents.length > 0 && ` (${evoParents.length} of ${MAX_PARENTS} picked)`}.
              </p>
            )}
            <div className="grid grid-cols-2 gap-2">
              {varTiles.map((tile) => (
                <div key={tile.recipe_hash} className="rounded border border-studio-border bg-studio-bg p-1.5 space-y-1">
                  <MiniContourThumb contours={tile.contours} bounds_mm={tile.bounds_mm} />
                  <div className="text-[10px] text-studio-muted">
                    <div className="truncate" title={nameOf(tile.primary)}>{nameOf(tile.primary)}</div>
                    <div className={tile.feasible ? '' : 'text-amber-500'}>{tile.feasible ? `${tile.openings} openings` : 'cannot be cut yet'}</div>
                  </div>
                  <div className="flex gap-1">
                    <button
                      type="button"
                      onClick={() => onApplyRecipe(tile.recipe, 'Use variation')}
                      className="flex-1 rounded bg-studio-elevated py-0.5 text-[10px] font-medium hover:bg-studio-accent hover:text-white"
                    >
                      Use
                    </button>
                    {parentButton(tile)}
                  </div>
                </div>
              ))}
            </div>
          </div>
        )}

        {/* EVOLUTION */}
        {activeTab === 'evolution' && (
          <div className="space-y-2.5">
            <span className="text-xs font-semibold">Evolve</span>
            <p className="text-[11px] leading-relaxed text-studio-muted">
              Mixes 2 to {MAX_PARENTS} parent designs. Each child takes its pattern, layout, and border settings from different parents, plus a few
              random changes. The first parent sets the outer shape, laser limits, and locks.
            </p>
            <div className="grid grid-cols-4 gap-1.5">
              {evoParents.map((parent, idx) => (
                <div key={parent.id} className="relative" title={parent.label}>
                  <MiniContourThumb contours={parent.contours} bounds_mm={parent.bounds_mm} className="h-16" />
                  <button
                    type="button"
                    onClick={() => removeParent(parent.recipe)}
                    aria-label={`Remove parent ${idx + 1}`}
                    className="absolute -right-1 -top-1 rounded-full border border-studio-border bg-studio-panel p-0.5 text-studio-muted hover:text-studio-ink"
                  >
                    <X className="h-3 w-3" />
                  </button>
                  <div className="truncate text-center text-[10px] text-studio-muted">{idx === 0 ? '1 · shape' : idx + 1}</div>
                </div>
              ))}
              {Array.from({ length: MAX_PARENTS - evoParents.length }, (_, i) => (
                <div key={`empty-${i}`} className="flex h-16 items-center justify-center rounded border border-dashed border-studio-border text-[10px] text-studio-muted">
                  {evoParents.length + i + 1}
                </div>
              ))}
            </div>
            <button
              type="button"
              disabled={!preview || evoParents.length >= MAX_PARENTS || isParent(recipe)}
              onClick={() =>
                preview &&
                addParent({
                  recipe,
                  label: recipe.name,
                  contours: preview.contours,
                  bounds_mm: preview.envelope.bounding_box_mm,
                })
              }
              className="w-full rounded border border-studio-border py-1 text-[11px] hover:border-studio-accent disabled:opacity-40"
            >
              {isParent(recipe) ? 'The design on the canvas is a parent' : '+ Add the design on the canvas'}
            </button>
            {evoParents.length < 2 && (
              <p className="text-[11px] text-studio-muted">
                Pick at least 2 parents: press <strong>+ Parent</strong> under a design in the Vary tab, or load a preset or saved project and add it here.
              </p>
            )}
            <div className="flex gap-1.5">
              <button
                type="button"
                disabled={evoParents.length < 2 || evoLoading}
                onClick={runEvolution}
                className="flex-1 rounded bg-studio-accent py-1 text-xs font-medium text-white hover:bg-studio-accentHover disabled:opacity-40"
              >
                {evoLoading ? 'Mixing…' : evoOffspring.length > 0 ? 'Mix again' : 'Mix parents'}
              </button>
              {evoParents.length > 0 && (
                <button type="button" onClick={() => setEvoParents([])} className="rounded border border-studio-border px-2 py-1 text-xs text-studio-muted hover:text-studio-ink">
                  Clear
                </button>
              )}
            </div>
            {evoError && <p className="text-[11px] text-amber-500">{evoError}</p>}
            <div className="grid grid-cols-2 gap-2">
              {evoOffspring.map((child) => (
                <div key={child.recipe_hash} className="rounded border border-studio-border bg-studio-bg p-1.5 space-y-1">
                  <MiniContourThumb contours={child.contours} bounds_mm={child.bounds_mm} />
                  <div className="text-[10px] text-studio-muted">
                    <div className="truncate" title={nameOf(child.primary)}>{nameOf(child.primary)}</div>
                    <div className={child.feasible ? '' : 'text-amber-500'}>{child.feasible ? `${child.openings} openings` : 'cannot be cut yet'}</div>
                  </div>
                  <div className="flex gap-1">
                    <button
                      type="button"
                      onClick={() => onApplyRecipe(child.recipe, 'Use evolved design')}
                      className="flex-1 rounded bg-studio-elevated py-0.5 text-[10px] font-medium hover:bg-studio-accent hover:text-white"
                    >
                      Use
                    </button>
                    {parentButton(child)}
                  </div>
                </div>
              ))}
            </div>
          </div>
        )}

        {/* MULTILAYER (12 supplemental controls + layer stack list) */}
        {activeTab === 'layers' && (
          <LayersPanel
            recipe={recipe}
            stack={multilayerStack}
            busy={layersBusy}
            onChange={onMultilayerChange}
            onToggleLayer={onToggleLayerVisibility}
            onShowOnly={onShowOnlyLayer}
            onExport={onExportLayers}
          />
        )}

        {/* PARTS OF THE DESIGN */}
        {activeTab === 'tree' && (
          <div className="space-y-2">
            <div className="text-xs font-semibold">Parts of this design</div>
            <p className="text-[11px] leading-relaxed text-studio-muted">
              What the drawing is built from. The eye leaves a part out of the drawing and of every export. Loose pieces are still joined
              with small bridges.
            </p>
            <div className="space-y-1.5">
              {designParts(recipe, nameOf).map((part) => (
                <div key={part.id} className={`flex items-center justify-between gap-1 rounded border border-studio-border bg-studio-bg px-2 py-1.5 text-xs ${part.visible ? '' : 'opacity-60'}`}>
                  <div className="min-w-0 flex-1">
                    <div className="truncate font-medium">{part.name}</div>
                    <div className="truncate text-[10px] text-studio-muted">{part.detail}</div>
                  </div>
                  <button
                    type="button"
                    disabled={part.fixed}
                    onClick={() => toggleNode(part.id, part.op, part.name, part.visible)}
                    aria-label={`${part.visible ? 'Hide' : 'Show'} ${part.name.toLowerCase()}`}
                    title={part.fixed ? 'A design needs at least one pattern' : part.visible ? 'Leave out' : 'Put back'}
                    className="rounded p-1 text-studio-muted hover:bg-white/10 hover:text-studio-ink disabled:opacity-30"
                  >
                    {part.visible ? <Eye className="h-3.5 w-3.5" /> : <EyeOff className="h-3.5 w-3.5" />}
                  </button>
                </div>
              ))}
            </div>
            <p className="text-[10px] text-studio-muted">Change a part with the settings on the left. Cut sheets are in the Layers tab.</p>
          </div>
        )}

        {/* SAVED PROJECTS */}
        {activeTab === 'history' && (
          <div className="space-y-3 text-xs">
            <div className="space-y-1.5">
              <label className="block space-y-1">
                <span className="font-semibold">Design name</span>
                <input
                  type="text"
                  value={recipe.name}
                  maxLength={110}
                  onChange={(e) => onRename(e.target.value)}
                  className="w-full rounded border border-studio-border bg-studio-bg px-2 py-1 focus:border-studio-accent focus:outline-none"
                />
              </label>
              <div className="flex gap-1.5">
                <button
                  type="button"
                  disabled={saved || saving}
                  onClick={onSave}
                  className="flex flex-1 items-center justify-center gap-1 rounded bg-studio-accent py-1 font-medium text-white hover:bg-studio-accentHover disabled:opacity-50"
                >
                  <Save className="h-3.5 w-3.5" /> {!projectId ? 'Save project' : saved ? 'Saved' : 'Save changes'}
                </button>
                {projectId && (
                  <button type="button" disabled={saving} onClick={onSaveCopy} className="flex items-center gap-1 rounded border border-studio-border px-2 py-1 hover:border-studio-accent">
                    <Copy className="h-3.5 w-3.5" /> Save a copy
                  </button>
                )}
              </div>
              <p className="text-[10px] text-studio-muted">
                Projects are stored on the computer that runs Mandala Studio, so every browser that opens it sees the same list.
              </p>
            </div>

            <div className="space-y-1.5">
              <div className="font-semibold">Saved projects</div>
              {savedProjects.length === 0 ? (
                <div className="rounded border border-dashed border-studio-border p-3 text-center text-studio-muted">Nothing saved yet.</div>
              ) : (
                savedProjects.map((p) => (
                  <div
                    key={p.id}
                    className={`flex items-center justify-between gap-2 rounded border bg-studio-bg px-2 py-1.5 ${p.id === projectId ? 'border-studio-accent' : 'border-studio-border'}`}
                  >
                    <button type="button" onClick={() => onLoadProject(p.id)} title="Open" className="min-w-0 flex-1 text-left hover:text-studio-accent">
                      <div className="truncate font-medium">{p.name}</div>
                      <div className="text-[10px] text-studio-muted">
                        {p.id === projectId && 'Open · '}
                        {new Date(p.updated_at).toLocaleString([], { dateStyle: 'medium', timeStyle: 'short' })}
                      </div>
                    </button>
                    {confirmDelete === p.id ? (
                      <span className="flex shrink-0 gap-1 text-[11px]">
                        <button
                          type="button"
                          disabled={saving}
                          onClick={() => {
                            setConfirmDelete(null);
                            onDeleteProject(p.id);
                          }}
                          className="rounded bg-red-700 px-1.5 py-0.5 text-white hover:bg-red-600"
                        >
                          Delete
                        </button>
                        <button type="button" onClick={() => setConfirmDelete(null)} className="rounded border border-studio-border px-1.5 py-0.5">
                          Keep
                        </button>
                      </span>
                    ) : (
                      <button type="button" onClick={() => setConfirmDelete(p.id)} title="Delete project" className="rounded p-1 text-studio-muted hover:bg-red-900/40 hover:text-red-300">
                        <Trash2 className="h-3.5 w-3.5" />
                      </button>
                    )}
                  </div>
                ))
              )}
            </div>

            <div className="space-y-1.5 border-t border-studio-border pt-3">
              <div className="font-semibold">As a file</div>
              <div className="flex gap-1.5">
                <button type="button" onClick={onDownloadRecipe} className="flex flex-1 items-center justify-center gap-1 rounded border border-studio-border py-1 hover:border-studio-accent">
                  <Download className="h-3.5 w-3.5" /> Download
                </button>
                <button type="button" onClick={onOpenFile} className="flex flex-1 items-center justify-center gap-1 rounded border border-studio-border py-1 hover:border-studio-accent">
                  <Upload className="h-3.5 w-3.5" /> Open a file
                </button>
              </div>
              <p className="text-[10px] text-studio-muted">A small .json file with all settings, for a backup or another computer. To cut, use Export.</p>
            </div>
          </div>
        )}

        {/* OPTIONAL AI TRANSLATOR */}
        {activeTab === 'ai' && (
          <div className="space-y-2.5">
            <div className="flex items-center justify-between gap-1">
              <span className="text-xs font-semibold">AI Assistant</span>
              <button
                type="button"
                onClick={onOpenAISettings}
                className="rounded border border-studio-border bg-studio-bg px-2 py-0.5 text-[10px] text-studio-accent hover:border-studio-accent"
              >
                Configure Model
              </button>
            </div>
            <div className="rounded border border-studio-border bg-studio-bg/60 px-2 py-1 font-mono text-[10px] text-studio-muted truncate">
              {settings.aiProvider === 'mock'
                ? 'Built-in Verified Optimizer (Offline)'
                : `${settings.aiProvider}: ${settings.aiModelName}`}
            </div>
            <textarea
              rows={3}
              value={aiPrompt}
              onChange={(e) => setAiPrompt(e.target.value)}
              placeholder='e.g. "Prepare seven 1/8-inch layers. Introduce circles on layer three and make the back solid."'
              className="w-full rounded border border-studio-border bg-studio-bg p-2 text-xs text-studio-ink placeholder-studio-muted focus:border-studio-accent focus:outline-none"
            />
            <button
              type="button"
              disabled={aiLoading || !aiPrompt.trim()}
              onClick={() => runAI()}
              className="w-full rounded bg-studio-accent py-1.5 text-xs font-medium text-white hover:bg-studio-accentHover disabled:opacity-40"
            >
              {aiLoading ? 'Testing changes (up to 30 s)...' : 'Propose Parameter Changes'}
            </button>

            {aiError && <div className="rounded border border-red-800 bg-red-950/50 p-2 text-[11px] text-red-300">{aiError}</div>}

            {aiResult && (
              <div className="space-y-2 rounded border border-studio-border bg-studio-bg p-2 text-xs">
                <div className="font-medium text-studio-ink">{aiResult.summary}</div>
                {aiResult.before_after.length > 0 && (
                  <div className="space-y-1 font-mono text-[10px]">
                    {aiResult.before_after.map((d, i) => (
                      <div key={i} className="flex justify-between gap-1 text-studio-muted">
                        <span className="truncate">{d.key}</span>
                        <span className="text-studio-accent">
                          {String(d.before)} → {String(d.after)}
                        </span>
                      </div>
                    ))}
                  </div>
                )}
                {aiResult.conflicts.map((c, i) => (
                  <div key={i} className="text-[11px] text-amber-400">
                    Conflict: {c}
                  </div>
                ))}
                {aiResult.rejected_requests.map((r, i) => (
                  <div key={i} className="text-[11px] text-red-400">
                    Rejected: {r}
                  </div>
                ))}
                {aiResult.alternatives.map((a, i) => (
                  <div key={i} className="text-[11px] text-emerald-300">
                    Alternative: {a}
                  </div>
                ))}
                {aiResult.accepted && aiResult.proposed_recipe && (
                  <div className="flex gap-1.5 pt-1">
                    <button
                      type="button"
                      onClick={() => {
                        const approved = aiResult.proposed_recipe!;
                        onApplyRecipe(approved, 'Apply AI proposal');
                        if (aiResult.variation_request) {
                          const { count } = aiResult.variation_request;
                          setVarCount(count);
                          onTabChange('variations');
                          void runVariations(approved, count);
                        }
                        setAiResult(null);
                      }}
                      className="flex-1 rounded bg-emerald-700 py-1 text-xs font-medium text-white hover:bg-emerald-600"
                    >
                      Apply (1 Undo Step)
                    </button>
                    <button
                      type="button"
                      onClick={() => setAiResult(null)}
                      className="rounded border border-studio-border px-2.5 py-1 text-xs text-studio-muted hover:text-studio-ink"
                    >
                      Reject
                    </button>
                  </div>
                )}
              </div>
            )}
          </div>
        )}
      </div>
    </aside>
  );
};
