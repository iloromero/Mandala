import React, { useCallback, useEffect, useRef, useState } from 'react';
import {
  AlertTriangle,
  CheckCircle2,
  ChevronDown,
  Dices,
  Download,
  ImageUp,
  Menu,
  Moon,
  PanelRight,
  Redo2,
  Save,
  Settings,
  Sparkles,
  Sun,
  Undo2,
  X,
  XCircle,
} from 'lucide-react';
import { api, newSeed, triggerBrowserDownload } from './api';
import { CanvasViewport, type CameraState } from './components/CanvasViewport';
import { Exploded3DView } from './components/Exploded3DView';
import { InspectorPanel } from './components/InspectorPanel';
import { RecreateDialog } from './components/RecreateDialog';
import { RightDrawer } from './components/RightDrawer';
import { SearchableCombobox } from './components/SearchableCombobox';
import { SettingsModal, type SettingsTab } from './components/SettingsModal';
import { cutBounds } from './utils/cutBounds';
import { sizedToBed, withLinkedSize } from './utils/size';
import { loadSettings, saveSettings, type StudioSettings } from './settings';
import type {
  CapabilitiesResponse,
  DesignRecipe,
  MultilayerStackData,
  PresetSummary,
  PreviewData,
  PreviewMode,
  RevisionStatus,
  RightTab,
  WorkSurface,
} from './types';

const MATERIAL_SWATCHES = [
  { name: 'Plum Walnut', color: '#352539' },
  { name: 'Deep Teal', color: '#173537' },
  { name: 'Roasted Umber', color: '#30271f' },
  { name: 'Warm Birch', color: '#8f6539' },
  { name: 'Charcoal Slate', color: '#262931' },
];

/** A panel may lie on the laser bed either way round. */
function fitsBed(width: number, height: number, s: StudioSettings): boolean {
  return (
    Math.min(width, height) <= Math.min(s.bedWidthMm, s.bedHeightMm) &&
    Math.max(width, height) <= Math.max(s.bedWidthMm, s.bedHeightMm)
  );
}

/** Zoom at which a design of this size fills the canvas. */
const zoomToFit = (longestMm: number) => Math.min(3.5, 560 / Math.max(longestMm, 100));

/** Copy the kerf measured in Settings into a design; a design with its own calibrated kerf keeps it unless replace is set. */
function withMeasuredKerf(recipe: DesignRecipe, s: StudioSettings, replace = false): DesignRecipe {
  if (!s.kerfCalibrated || s.kerfMm <= 0) return recipe;
  const calibrated = Boolean(recipe.material_profile?.kerf_calibrated) && Number(recipe.parameters['mfg.kerf_mm']) > 0;
  const same =
    calibrated &&
    Number(recipe.parameters['mfg.kerf_mm']) === s.kerfMm &&
    recipe.parameters['mfg.kerf_compensation'] === s.kerfCompensation;
  if (same || (calibrated && !replace)) return recipe;
  return {
    ...recipe,
    parameters: {
      ...recipe.parameters,
      'mfg.kerf_mm': s.kerfMm,
      'mfg.kerf_compensation': s.kerfCompensation,
    },
    material_profile: { ...recipe.material_profile, kerf_calibrated: true },
  };
}

export default function App() {
  const [capabilities, setCapabilities] = useState<CapabilitiesResponse | null>(null);
  const [presets, setPresets] = useState<PresetSummary[]>([]);
  const [recipe, updateRecipe] = useState<DesignRecipe | null>(null);
  const [saving, setSaving] = useState(false);
  const documentVersion = useRef(0);
  const editVersion = useRef(0);
  const setRecipe = useCallback((next: DesignRecipe) => {
    editVersion.current++;
    updateRecipe(next);
  }, []);
  const [projectId, setProjectId] = useState<string | null>(null);
  const [savedFlag, setSavedFlag] = useState(false);
  const [savedProjects, setSavedProjects] = useState<
    Array<{ id: string; name: string; recipe_hash: string; updated_at: string }>
  >([]);

  // Undo / Redo stacks
  const [undoStack, setUndoStack] = useState<DesignRecipe[]>([]);
  const [redoStack, setRedoStack] = useState<DesignRecipe[]>([]);

  // Geometry preview state
  const [preview, setPreview] = useState<PreviewData | null>(null);
  const [previousPreview, setPreviousPreview] = useState<PreviewData | null>(null);
  const [multilayerStack, setMultilayerStack] = useState<MultilayerStackData | null>(null);
  const [revisionStatus, setRevisionStatus] = useState<RevisionStatus>('validating');
  const [errorBanner, setErrorBanner] = useState<string | null>(null);
  const revisionRef = useRef(0);
  const draftTimerRef = useRef<number | null>(null);

  // Portable Studio Settings (persisted locally with universal machine defaults)
  const [settings, setSettings] = useState<StudioSettings>(() => loadSettings());
  const [settingsOpen, setSettingsOpen] = useState(false);
  const [settingsTab, setSettingsTab] = useState<SettingsTab>('laser');

  // Recreate an uploaded design
  const [recreateOpen, setRecreateOpen] = useState(false);
  const [recreatedRecipe, setRecreatedRecipe] = useState<DesignRecipe | null>(null);

  const kerfEditedRef = useRef(false);

  const updateSettings = useCallback((next: StudioSettings) => {
    setSettings((prev) => {
      if (
        prev.kerfMm !== next.kerfMm ||
        prev.kerfCalibrated !== next.kerfCalibrated ||
        prev.kerfCompensation !== next.kerfCompensation
      ) {
        kerfEditedRef.current = true;
      }
      return next;
    });
    saveSettings(next);
    setDisplayUnit(next.defaultUnit);
    setWorkSurface(next.defaultWorkSurface);
    setLastExportFormat(next.defaultExportFormat);
    setExportDxfProfile(next.dxfProfile);
    setExportPngDpi(next.pngDpi);
    setExportPngMode(next.pngMode);
    setPxPerMmCalibrated(next.monitorPpi / 25.4);
  }, []);

  useEffect(() => {
    document.documentElement.setAttribute('data-theme', settings.theme);
  }, [settings.theme]);

  // Studio display state (outside geometry hash; camera preserved across edits)
  const [previewMode, setPreviewMode] = useState<PreviewMode>('material');
  const [workSurface, setWorkSurface] = useState<WorkSurface>(() => loadSettings().defaultWorkSurface);
  const [materialColor, setMaterialColor] = useState('#352539');
  const [displayUnit, setDisplayUnit] = useState<'mm' | 'in'>(() => loadSettings().defaultUnit);
  const [camera, setCamera] = useState<CameraState>({ cx: 0, cy: 0, zoom: 1.85 });
  const [showGrid, setShowGrid] = useState(false);
  const [showRulers, setShowRulers] = useState(true);
  const [showDimensions, setShowDimensions] = useState(true);
  const [compareMode, setCompareMode] = useState<'none' | 'split' | 'side_by_side'>('none');
  const [explodedSpacingMm, setExplodedSpacingMm] = useState(12);
  const [pxPerMmCalibrated, setPxPerMmCalibrated] = useState<number | null>(() => loadSettings().monitorPpi / 25.4);

  // Drawers
  const [leftDrawerOpen, setLeftDrawerOpen] = useState(false);
  const [rightDrawerOpen, setRightDrawerOpen] = useState(false);
  // Once opened, the panel stays in place while hidden, so closing it does not lose variations or parents
  const [rightDrawerUsed, setRightDrawerUsed] = useState(false);
  useEffect(() => {
    if (rightDrawerOpen) setRightDrawerUsed(true);
  }, [rightDrawerOpen]);
  const [rightTab, setRightTab] = useState<RightTab>('variations');
  const [aiAutoRequest, setAiAutoRequest] = useState<{
    id: number;
    prompt: string;
    findings: NonNullable<PreviewData['validation']['findings']>;
  } | null>(null);

  // Export menu & last-used export settings
  const [exportMenuOpen, setExportMenuOpen] = useState(false);
  const [lastExportFormat, setLastExportFormat] = useState<'svg' | 'dxf' | 'png' | 'zip'>(() => loadSettings().defaultExportFormat);
  const [exportDxfProfile, setExportDxfProfile] = useState<'modern' | 'compatibility'>(() => loadSettings().dxfProfile);
  const [exportPngDpi, setExportPngDpi] = useState(() => loadSettings().pngDpi);
  const [exportPngMode, setExportPngMode] = useState<'material' | 'contour'>(() => loadSettings().pngMode);
  const [exporting, setExporting] = useState(false);

  // Initial load: open directly into Stella, as large as the laser bed allows
  useEffect(() => {
    let active = true;
    (async () => {
      try {
        const [caps, presetList, stella, projList] = await Promise.all([
          api.getCapabilities(),
          api.listPresets(false),
          api.getPreset('stella'),
          api.listProjects(),
        ]);
        if (!active) return;
        setCapabilities(caps);
        setPresets(presetList.presets);
        const startSettings = loadSettings();
        const startRecipe = withMeasuredKerf(sizedToBed(stella.recipe, caps.registry.parameters, startSettings), startSettings);
        setRecipe(startRecipe);
        setCamera({ cx: 0, cy: 0, zoom: zoomToFit(Number(startRecipe.parameters['global.width_mm'])) });
        setSavedProjects(projList.projects);
        const rev = ++revisionRef.current;
        const pRes = await api.preview(startRecipe, false, rev);
        if (active && pRes.preview) {
          setPreview(pRes.preview);
          setRevisionStatus(pRes.preview.validation.export_allowed ? 'verified' : 'failed');
        }
      } catch (err) {
        if (active) {
          setErrorBanner(err instanceof Error ? err.message : String(err));
          setRevisionStatus('failed');
        }
      }
    })();
    return () => {
      active = false;
    };
  }, []);

  const requestPreview = useCallback(
    async (nextRecipe: DesignRecipe, draft: boolean) => {
      const rev = ++revisionRef.current;
      setRevisionStatus(draft ? 'draft' : 'validating');
      setErrorBanner(null);
      try {
        const res = await api.preview(nextRecipe, draft, rev);
        if (rev !== revisionRef.current || res.cancelled || !res.preview) return;
        setPreview((curr) => {
          if (curr && !draft) setPreviousPreview(curr);
          return res.preview;
        });
        setRevisionStatus(
          draft ? 'draft' : res.preview.validation.export_allowed ? 'verified' : 'failed'
        );
      } catch (err) {
        if (rev === revisionRef.current) {
          setErrorBanner(err instanceof Error ? err.message : String(err));
          setRevisionStatus('failed');
        }
      }
    },
    []
  );

  // Build the layer stack whenever it is used; waits a moment so a moving slider does not queue up work
  const layerCount = Number(recipe?.multilayer.layer_count || 1);
  const showsLayers = previewMode === 'layers' || previewMode === 'exploded3d';
  const [layersBusy, setLayersBusy] = useState(false);
  useEffect(() => {
    if (!recipe || (layerCount < 2 && !showsLayers)) return;
    let active = true;
    setLayersBusy(true);
    const timer = window.setTimeout(() => {
      api
        .multilayer(recipe, false, revisionRef.current)
        .then(({ stack }) => {
          if (!active) return;
          setMultilayerStack((old) => ({
            ...stack,
            // Hidden layers stay hidden while the design changes
            layers: stack.layers.map((l) => ({
              ...l,
              visible: old?.layer_count === stack.layer_count ? (old.layers.find((o) => o.index === l.index)?.visible ?? true) : true,
            })),
          }));
        })
        .catch((err) => {
          if (active) setErrorBanner(err instanceof Error ? err.message : String(err));
        })
        .finally(() => {
          if (active) setLayersBusy(false);
        });
    }, 200);
    return () => {
      active = false;
      window.clearTimeout(timer);
    };
  }, [recipe, layerCount, showsLayers]);

  const handleMultilayerChange = (key: string, val: number | string) => {
    if (!recipe) return;
    // The change is only visible where layers are drawn
    if (!showsLayers) setPreviewMode('layers');
    // Layers are cut from the stock, so both thickness settings are the same number
    const parameters =
      key === 'thickness_per_layer_mm' ? { ...recipe.parameters, 'mfg.stock_thickness_mm': val } : recipe.parameters;
    commitRecipe({ ...recipe, parameters, multilayer: { ...recipe.multilayer, [key]: val } }, `Multilayer ${key}`);
  };

  // While a slider moves, the design changes many times; undo goes back to how it was before the drag
  const beforeDragRef = useRef<DesignRecipe | null>(null);

  const rememberForUndo = useCallback(
    (nextRecipe: DesignRecipe) => {
      const before = beforeDragRef.current ?? recipe;
      beforeDragRef.current = null;
      if (!before || JSON.stringify(before) === JSON.stringify(nextRecipe)) return;
      setUndoStack((prev) => [...prev.slice(-39), before]);
      setRedoStack([]);
    },
    [recipe]
  );

  const commitRecipe = useCallback(
    (nextRecipe: DesignRecipe, _label = 'Edit') => {
      rememberForUndo(nextRecipe);
      setRecipe(nextRecipe);
      setSavedFlag(false);
      if (draftTimerRef.current) window.clearTimeout(draftTimerRef.current);
      requestPreview(nextRecipe, false);
    },
    [rememberForUndo, requestPreview]
  );

  const openDesign = (next: DesignRecipe, id: string | null = null) => {
    documentVersion.current++;
    beforeDragRef.current = null;
    if (draftTimerRef.current) window.clearTimeout(draftTimerRef.current);
    setUndoStack([]);
    setRedoStack([]);
    setProjectId(id);
    setRecipe(next);
    setSavedFlag(id !== null);
    requestPreview(next, false);
  };

  const handleDraftParam = (key: string, val: number | string) => {
    if (!recipe) return;
    const nextParams = withLinkedSize(recipe.parameters, key, val);
    const next: DesignRecipe = { ...recipe, parameters: nextParams };
    beforeDragRef.current ??= recipe;
    setRecipe(next);
    setSavedFlag(false);
    setRevisionStatus('stale');
    if (draftTimerRef.current) window.clearTimeout(draftTimerRef.current);
    draftTimerRef.current = window.setTimeout(() => {
      requestPreview(next, true);
    }, settings.draftDebounceMs);
  };

  const handleCommitParam = (key: string, val: number | string) => {
    if (!recipe) return;
    const nextParams = withLinkedSize(recipe.parameters, key, val);
    const multilayer =
      key === 'mfg.stock_thickness_mm' ? { ...recipe.multilayer, thickness_per_layer_mm: val } : recipe.multilayer;
    commitRecipe({ ...recipe, parameters: nextParams, multilayer }, `Set ${key}`);
  };

  const handleUndo = useCallback(() => {
    if (undoStack.length === 0 || !recipe) return;
    const prev = undoStack[undoStack.length - 1];
    setUndoStack((s) => s.slice(0, -1));
    setRedoStack((r) => [...r, recipe]);
    beforeDragRef.current = null;
    if (draftTimerRef.current) window.clearTimeout(draftTimerRef.current);
    setRecipe(prev);
    setSavedFlag(false);
    requestPreview(prev, false);
  }, [undoStack, recipe, requestPreview]);

  const handleRedo = useCallback(() => {
    if (redoStack.length === 0 || !recipe) return;
    const next = redoStack[redoStack.length - 1];
    setRedoStack((r) => r.slice(0, -1));
    setUndoStack((s) => [...s, recipe]);
    beforeDragRef.current = null;
    if (draftTimerRef.current) window.clearTimeout(draftTimerRef.current);
    setRecipe(next);
    setSavedFlag(false);
    requestPreview(next, false);
  }, [redoStack, recipe, requestPreview]);

  const handleFitView = useCallback(() => {
    if (!preview) return;
    setCamera({ cx: 0, cy: 0, zoom: zoomToFit(Math.max(preview.envelope.width_mm, preview.envelope.height_mm)) });
  }, [preview]);

  // Global keyboard shortcuts
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.target instanceof HTMLInputElement || e.target instanceof HTMLTextAreaElement) return;
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === 'z') {
        e.preventDefault();
        if (e.shiftKey) handleRedo();
        else handleUndo();
      } else if (e.key === 'f' || e.key === 'F') {
        handleFitView();
      } else if (e.key === '+' || e.key === '=') {
        setCamera((c) => ({ ...c, zoom: Math.min(25, c.zoom * 1.15) }));
      } else if (e.key === '-') {
        setCamera((c) => ({ ...c, zoom: Math.max(0.15, c.zoom / 1.15) }));
      }
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [handleUndo, handleRedo, handleFitView]);

  const handleExport = async (fmt: 'svg' | 'dxf' | 'png' | 'zip' = lastExportFormat, allowDiag = false) => {
    if (!recipe) return;
    if (revisionStatus === 'draft' || revisionStatus === 'stale' || revisionStatus === 'validating') {
      setErrorBanner('Wait for full refined validation before exporting.');
      return;
    }
    setExporting(true);
    setLastExportFormat(fmt);
    setExportMenuOpen(false);
    try {
      const { blob, filename } = await api.exportFile(recipe, fmt, {
        stroke_width_mm: settings.svgStrokeWidthMm,
        dxf_profile: exportDxfProfile,
        png_dpi: exportPngDpi,
        png_background: settings.pngBackground,
        png_mode: recipe.export_profile?.contour_lines === true ? 'contour' : exportPngMode,
        allow_diagnostic: allowDiag,
        // The front sheet of a stack has alignment holes that the single-layer drawing does not have
        layer_index: layerCount > 1 && fmt !== 'zip' ? 1 : null,
      });
      triggerBrowserDownload(blob, filename);
    } catch (err) {
      setErrorBanner(err instanceof Error ? err.message : String(err));
    } finally {
      setExporting(false);
    }
  };

  const handleSaveProject = async (asCopy = false) => {
    if (!recipe || saving) return;
    const name = recipe.name.trim();
    if (!name) {
      setErrorBanner('Give the design a name before saving it.');
      return;
    }
    const documentAtSave = documentVersion.current;
    const editAtSave = editVersion.current;
    setSaving(true);
    const toSave = { ...recipe, name: asCopy ? `${name} copy` : name };
    try {
      const res = await api.saveProject(toSave.name, toSave, asCopy ? null : projectId);
      if (documentVersion.current === documentAtSave) {
        setProjectId(res.project.id);
        if (editVersion.current === editAtSave) {
          setRecipe(toSave);
          setSavedFlag(true);
        }
      }
      const list = await api.listProjects();
      setSavedProjects(list.projects);
    } catch (err) {
      setErrorBanner(err instanceof Error ? err.message : String(err));
    } finally {
      setSaving(false);
    }
  };

  const handleSurpriseMe = async () => {
    if (!recipe) return;
    const statusBefore = revisionStatus;
    setRevisionStatus('validating');
    try {
      const res = await api.surpriseMe(recipe, newSeed());
      if (res.success && res.recipe) {
        commitRecipe(withMeasuredKerf(res.recipe, settings), 'Surprise Me');
      } else {
        setErrorBanner(
          `Surprise Me exhausted valid candidates (${res.rejected_reasons.slice(0, 2).join('; ')}). ${res.suggestions?.[0] ?? ''}`
        );
        setRevisionStatus(statusBefore);
      }
    } catch (err) {
      setErrorBanner(err instanceof Error ? err.message : String(err));
      setRevisionStatus(statusBefore);
    }
  };

  const handleSelectPreset = async (pid: string) => {
    try {
      const res = await api.getPreset(pid);
      const fitted = sizedToBed(res.recipe, capabilities?.registry.parameters ?? [], settings);
      openDesign(withMeasuredKerf(fitted, settings));
      if (Number(res.recipe.multilayer.layer_count || 1) > 1) {
        setRightTab('layers');
        setPreviewMode('layers');
      }
    } catch (err) {
      setErrorBanner(err instanceof Error ? err.message : String(err));
    }
  };

  const handleUseRecreated = (next: DesignRecipe) => {
    const ready = withMeasuredKerf(next, settings);
    setRecreatedRecipe(ready);
    openDesign(ready);
    const longest = Math.max(Number(ready.parameters['global.width_mm']), Number(ready.parameters['global.height_mm']));
    setCamera({ cx: 0, cy: 0, zoom: zoomToFit(longest) });
  };

  const handleDownloadRecipe = () => {
    if (!recipe) return;
    const blob = new Blob([JSON.stringify(recipe, null, 2)], { type: 'application/json' });
    const slug = recipe.name.toLowerCase().replace(/[^a-z0-9_-]+/g, '-').replace(/^-+|-+$/g, '') || 'mandala';
    triggerBrowserDownload(blob, `${slug}-recipe.json`);
  };

  const handleSetRealScale = () => {
    if (pxPerMmCalibrated) {
      setCamera((c) => ({ ...c, zoom: pxPerMmCalibrated }));
      return;
    }
    const input = window.prompt('Screen calibration: Measure a 100 mm line on screen or enter your monitor PPI (default 96):', '96');
    const ppi = Number(input);
    if (Number.isFinite(ppi) && ppi > 40 && ppi < 600) {
      const pxPerMm = ppi / 25.4;
      setPxPerMmCalibrated(pxPerMm);
      setCamera((c) => ({ ...c, zoom: pxPerMm }));
    }
  };

  const handleApplyLaserProfile = (s: StudioSettings) => {
    if (!recipe) return;
    const next: DesignRecipe = {
      ...recipe,
      parameters: {
        ...recipe.parameters,
        'mfg.stock_thickness_mm': s.stockThicknessMm,
        'mfg.kerf_mm': s.kerfMm,
        'mfg.kerf_compensation': s.kerfCompensation,
        'mfg.min_bridge_width_mm': s.minBridgeWidthMm,
        'mfg.min_opening_width_mm': s.minOpeningWidthMm,
        'mfg.min_internal_radius_mm': s.minInternalRadiusMm,
        'mfg.max_cut_density_mm_per_cm2': s.maxCutDensityMmPerCm2,
        'mfg.simplification_chord_mm': s.simplificationChordMm,
        'mfg.connectivity': s.connectivity,
      },
      multilayer: { ...recipe.multilayer, thickness_per_layer_mm: s.stockThicknessMm },
      material_profile: {
        name: s.laserProfileName,
        kerf_calibrated: s.kerfCalibrated && s.kerfMm > 0,
        laser_speed_mm_s: s.laserSpeedMmS,
        pierce_delay_s: s.pierceDelayS,
        hourly_rate: s.hourlyRate,
      },
    };
    commitRecipe(next, `Apply laser profile: ${s.laserProfileName}`);
    kerfEditedRef.current = false;
    setSettingsOpen(false);
  };

  // A kerf entered in Settings belongs to the laser, so it reaches the open design without a separate Apply step.
  const handleCloseSettings = () => {
    setSettingsOpen(false);
    if (recipe) {
      const next = withMeasuredKerf(recipe, settings, kerfEditedRef.current);
      if (next !== recipe) commitRecipe(next, 'Use measured kerf');
    }
    kerfEditedRef.current = false;
  };

  const handleAIFixOrImprove = () => {
    const allFindings = preview?.validation.findings ?? [];
    const geomFindings = allFindings.filter((f) => f.code !== 'UNCALIBRATED_KERF');
    const prompt =
      geomFindings.length > 0
        ? `Fix current alerts (${geomFindings.map((f) => f.code).join(', ')}) to make this design cleaner and easier to laser cut.`
        : 'Improve the current design to make it more visually appealing and easier to laser cut.';
    setRightDrawerOpen(true);
    setRightTab('ai');
    setAiAutoRequest({ id: Date.now(), prompt, findings: allFindings });
  };

  const zoomToLocation = (loc: [number, number] | null) => {
    if (!loc) return;
    setPreviewMode('structural');
    setCamera({ cx: loc[0], cy: loc[1], zoom: 6.5 });
  };

  const statusBadge = () => {
    switch (revisionStatus) {
      case 'verified':
        return (
          <span className="flex items-center gap-1 rounded bg-emerald-950/80 px-2 py-0.5 text-[11px] font-medium text-emerald-300 border border-emerald-800/70">
            <CheckCircle2 className="h-3 w-3" /> Verified
          </span>
        );
      case 'draft':
        return (
          <span className="rounded bg-amber-950/80 px-2 py-0.5 text-[11px] font-medium text-amber-300 border border-amber-800/70">
            Draft
          </span>
        );
      case 'validating':
        return (
          <span className="rounded bg-sky-950/80 px-2 py-0.5 text-[11px] font-medium text-sky-300 border border-sky-800/70">
            Validating...
          </span>
        );
      case 'stale':
        return (
          <span className="rounded bg-studio-elevated px-2 py-0.5 text-[11px] font-medium text-studio-muted border border-studio-border">
            Stale
          </span>
        );
      case 'failed':
        return (
          <span className="flex items-center gap-1 rounded bg-red-950/80 px-2 py-0.5 text-[11px] font-medium text-red-300 border border-red-800/70">
            <XCircle className="h-3 w-3" /> Blocked
          </span>
        );
    }
  };

  if (!capabilities || !recipe) {
    return (
      <div className="flex h-screen w-screen items-center justify-center bg-studio-bg text-studio-ink">
        <div className="space-y-2 text-center">
          <div className="font-display text-2xl tracking-wide">Mandala Studio</div>
          <div className="text-xs text-studio-muted">Initializing deterministic geometry engine...</div>
          {errorBanner && <div className="mt-2 text-xs text-red-400">{errorBanner}</div>}
        </div>
      </div>
    );
  }

  const framed = recipe.envelope_options.outer_shape !== 'off';
  const bounds = preview ? cutBounds(preview, framed) : null;
  const round = framed && preview?.envelope.base_shape === 'circle';
  const cutSize = !bounds
    ? ''
    : round
      ? `Ø ${(bounds[2] - bounds[0]).toFixed(1)} mm`
      : `${(bounds[2] - bounds[0]).toFixed(1)} × ${(bounds[3] - bounds[1]).toFixed(1)} mm`;

  return (
    <div className="flex h-screen w-screen flex-col overflow-hidden bg-studio-bg text-studio-ink">
      {/* TOP BAR */}
      <header className="flex h-12 shrink-0 items-center justify-between gap-2 border-b border-studio-border bg-studio-panel px-3">
        <div className="flex items-center gap-2 min-w-0">
          <button
            type="button"
            onClick={() => setLeftDrawerOpen((o) => !o)}
            aria-label="Toggle parameter inspector"
            className="rounded p-1.5 text-studio-muted hover:bg-white/10 lg:hidden"
          >
            <Menu className="h-4 w-4" />
          </button>
          <span className="hidden font-display text-base font-semibold tracking-tight text-studio-ink whitespace-nowrap lg:inline">
            Mandala Studio
          </span>
          <span className="hidden text-studio-border lg:inline">/</span>
          <input
            type="text"
            value={recipe.name}
            aria-label="Project name"
            onChange={(e) => {
              setRecipe({ ...recipe, name: e.target.value });
              setSavedFlag(false);
            }}
            className="hidden w-24 truncate rounded md:block lg:w-32 xl:w-40 border border-transparent bg-transparent px-1.5 py-0.5 text-xs font-medium hover:border-studio-border focus:border-studio-accent focus:bg-studio-bg focus:outline-none"
          />
          <button
            type="button"
            disabled={saving}
            onClick={() => handleSaveProject()}
            title={projectId ? 'Save the changes to this project' : 'Save this design as a new project (listed under Files)'}
            className="flex items-center gap-1 rounded border border-studio-border bg-studio-bg px-2 py-1 text-xs hover:border-studio-accent"
          >
            <Save className="h-3.5 w-3.5 text-studio-accent" />
            <span className="hidden lg:inline">{!projectId ? 'Save' : savedFlag ? 'Saved' : 'Save*'}</span>
          </button>
        </div>

        {/* Center-top: Undo/Redo, Presets, Seed, Surprise Me */}
        <div className="flex items-center gap-1.5">
          <button
            type="button"
            disabled={undoStack.length === 0}
            onClick={handleUndo}
            title={undoStack.length > 0 ? `Undo the last change (Ctrl+Z), ${undoStack.length} available` : 'Nothing to undo yet'}
            aria-label="Undo"
            className="flex items-center gap-1 rounded border border-studio-border bg-studio-bg px-2 py-1 text-xs font-medium text-studio-ink hover:border-studio-accent disabled:text-studio-muted disabled:opacity-60 disabled:hover:border-studio-border"
          >
            <Undo2 className="h-3.5 w-3.5 text-studio-accent" />
            <span className="hidden xl:inline">Undo</span>
          </button>
          <button
            type="button"
            disabled={redoStack.length === 0}
            onClick={handleRedo}
            title={redoStack.length > 0 ? 'Redo (Ctrl+Shift+Z)' : 'Nothing to redo'}
            aria-label="Redo"
            className="hidden items-center gap-1 rounded border border-studio-border bg-studio-bg px-2 py-1 text-xs font-medium text-studio-ink hover:border-studio-accent disabled:text-studio-muted disabled:opacity-60 disabled:hover:border-studio-border sm:flex"
          >
            <Redo2 className="h-3.5 w-3.5 text-studio-accent" />
            <span className="hidden xl:inline">Redo</span>
          </button>

          <div className="hidden w-32 md:block lg:w-44">
            <SearchableCombobox
              id="preset-selector"
              label="Presets"
              value={recipe.preset_id || ''}
              compact
              options={presets.map((p) => ({
                value: p.id,
                label: p.name,
                sublabel: p.shape,
                badge: p.layer_count > 1 ? `${p.layer_count}L` : undefined,
              }))}
              onChange={handleSelectPreset}
              placeholder="Choose preset..."
            />
          </div>

          <button
            type="button"
            onClick={() => handleCommitParam('variation.seed', Math.floor(Math.random() * 0x7fffffff) + 1)}
            title={`Seed ${recipe.parameters['variation.seed']} — click for new seed`}
            className="hidden xl:flex items-center gap-1 rounded border border-studio-border bg-studio-bg px-2 py-1 font-mono text-[11px] text-studio-muted hover:border-studio-accent hover:text-studio-ink"
          >
            <Dices className="h-3.5 w-3.5" />
            <span>{String(recipe.parameters['variation.seed']).slice(0, 8)}</span>
          </button>

          <button
            type="button"
            onClick={handleSurpriseMe}
            className="flex items-center gap-1 rounded border border-studio-accent/60 bg-studio-accent/15 px-2.5 py-1 text-xs font-medium text-studio-accent hover:bg-studio-accent hover:text-white transition-colors"
          >
            <Sparkles className="h-3.5 w-3.5" />
            <span className="hidden sm:inline">Surprise Me</span>
          </button>

          <button
            type="button"
            onClick={() => setRecreateOpen(true)}
            title="Upload a picture, SVG, or DXF and recreate it with this engine's parameters"
            aria-label="Upload a design to recreate"
            className="flex items-center gap-1 rounded border border-studio-border bg-studio-bg px-2 py-1 text-xs font-medium text-studio-ink hover:border-studio-accent"
          >
            <ImageUp className="h-3.5 w-3.5 text-studio-accent" />
            <span className="hidden xl:inline">Upload Design</span>
          </button>
        </div>

        {/* Right-top: One-click Export + Settings Menu + Right Drawer Toggle */}
        <div className="relative flex items-center gap-1.5">
          <div className="flex rounded overflow-hidden border border-studio-accent">
            <button
              type="button"
              disabled={exporting || revisionStatus !== 'verified'}
              onClick={() => handleExport(lastExportFormat)}
              className="flex items-center gap-1.5 bg-studio-accent px-2.5 py-1 text-xs font-semibold text-white hover:bg-studio-accentHover disabled:opacity-40"
            >
              <Download className="h-3.5 w-3.5" />
              <span className="whitespace-nowrap">
                <span className="hidden sm:inline">Export </span>
                {lastExportFormat.toUpperCase()}
              </span>
            </button>
            <button
              type="button"
              aria-label="Export settings menu"
              onClick={() => setExportMenuOpen((o) => !o)}
              className="border-l border-black/20 bg-studio-accent px-1.5 py-1 text-white hover:bg-studio-accentHover"
            >
              <ChevronDown className="h-3.5 w-3.5" />
            </button>
          </div>

          {exportMenuOpen && (
            <div className="absolute right-10 top-10 z-50 w-64 rounded-md border border-studio-border bg-studio-elevated p-3 text-xs shadow-2xl space-y-2.5">
              <div className="flex items-center justify-between font-semibold">
                <span>Export Verified Revision</span>
                <button type="button" onClick={() => setExportMenuOpen(false)}>
                  <X className="h-3.5 w-3.5 text-studio-muted" />
                </button>
              </div>
              {preview && (
                <div className="rounded bg-studio-bg p-2 font-mono text-[10px] text-studio-muted space-y-0.5">
                  <div>Size: {cutSize}</div>
                  <div>Kerf: {preview.validation.kerf_compensation} ({recipe.parameters['mfg.kerf_mm']} mm)</div>
                  <div>Layers: {recipe.multilayer.layer_count}</div>
                </div>
              )}
              <div className="grid grid-cols-2 gap-1.5">
                <button type="button" onClick={() => handleExport('svg')} className="rounded border border-studio-border bg-studio-bg py-1.5 font-medium hover:border-studio-accent">
                  SVG (mm)
                </button>
                <button type="button" onClick={() => handleExport('dxf')} className="rounded border border-studio-border bg-studio-bg py-1.5 font-medium hover:border-studio-accent">
                  DXF ({exportDxfProfile})
                </button>
                <button type="button" onClick={() => handleExport('png')} className="rounded border border-studio-border bg-studio-bg py-1.5 font-medium hover:border-studio-accent">
                  PNG ({exportPngDpi} DPI)
                </button>
                <button type="button" onClick={() => handleExport('zip')} className="rounded border border-studio-border bg-studio-bg py-1.5 font-medium hover:border-studio-accent">
                  All Layers ZIP
                </button>
              </div>
              <div className="space-y-1.5 border-t border-studio-border pt-2">
                <div className="flex items-center justify-between">
                  <span className="text-studio-muted">DXF Profile</span>
                  <select value={exportDxfProfile} onChange={(e) => setExportDxfProfile(e.target.value as 'modern' | 'compatibility')} className="rounded bg-studio-bg px-1.5 py-0.5 text-[11px]">
                    <option value="modern">Modern (Arcs/Circles)</option>
                    <option value="compatibility">Compat (Polylines)</option>
                  </select>
                </div>
                <div className="flex items-center justify-between">
                  <span className="text-studio-muted">PNG DPI / Mode</span>
                  <div className="flex gap-1">
                    <select value={exportPngDpi} onChange={(e) => setExportPngDpi(Number(e.target.value))} className="rounded bg-studio-bg px-1 py-0.5 text-[11px]">
                      <option value={150}>150</option>
                      <option value={300}>300</option>
                      <option value={600}>600</option>
                    </select>
                    <select value={exportPngMode} onChange={(e) => setExportPngMode(e.target.value as 'material' | 'contour')} className="rounded bg-studio-bg px-1 py-0.5 text-[11px]">
                      <option value="material">Material</option>
                      <option value="contour">Contours</option>
                    </select>
                  </div>
                </div>
                <div className="flex gap-1.5 pt-1">
                  <button
                    type="button"
                    onClick={handleDownloadRecipe}
                    className="flex-1 rounded bg-studio-bg py-1 text-[11px] text-studio-muted hover:text-studio-ink"
                  >
                    Recipe JSON
                  </button>
                  <a
                    href="/api/calibration/coupon.svg"
                    download="mandala-calibration-coupon-50x30mm.svg"
                    className="flex-1 rounded bg-studio-bg py-1 text-center text-[11px] text-studio-muted hover:text-studio-ink"
                  >
                    Kerf Coupon
                  </a>
                </div>
              </div>
            </div>
          )}

          <button
            type="button"
            onClick={() => updateSettings({ ...settings, theme: settings.theme === 'dark' ? 'light' : 'dark' })}
            title={`Switch to ${settings.theme === 'dark' ? 'Light' : 'Dark'} Mode`}
            aria-label="Toggle light or dark theme"
            className="hidden sm:block rounded border border-studio-border bg-studio-bg p-1.5 text-studio-muted hover:border-studio-accent hover:text-studio-ink"
          >
            {settings.theme === 'dark' ? <Sun className="h-3.5 w-3.5" /> : <Moon className="h-3.5 w-3.5" />}
          </button>

          <button
            type="button"
            onClick={() => {
              setSettingsTab('ai');
              setSettingsOpen(true);
            }}
            title="Studio Settings (AI Models, Laser Machine & Material, Appearance, Export)"
            aria-label="Open Studio Settings"
            className="rounded border border-studio-border bg-studio-bg p-1.5 text-studio-muted hover:border-studio-accent hover:text-studio-ink"
          >
            <Settings className="h-3.5 w-3.5" />
          </button>

          <button
            type="button"
            onClick={() => setRightDrawerOpen((o) => !o)}
            title="Toggle Creative / Layers / AI Drawer"
            className={`rounded border p-1.5 ${
              rightDrawerOpen ? 'border-studio-accent bg-studio-accent/20 text-studio-accent' : 'border-studio-border bg-studio-bg text-studio-muted hover:text-studio-ink'
            }`}
          >
            <PanelRight className="h-3.5 w-3.5" />
          </button>
        </div>
      </header>

      {/* MAIN STUDIO WORKSPACE */}
      <div className="relative flex flex-1 min-h-0 overflow-hidden">
        {/* Left Inspector (desktop fixed + mobile drawer) */}
        <div
          className={`${
            leftDrawerOpen ? 'fixed inset-y-12 left-0 z-40 w-80 shadow-2xl' : 'hidden'
          } lg:static lg:block lg:w-80 shrink-0 h-full`}
        >
          <InspectorPanel
            capabilities={capabilities}
            recipe={recipe}
            usedParameters={preview?.used_parameters ?? null}
            parameterNotes={preview?.parameter_notes}
            displayUnit={displayUnit}
            onDisplayUnitChange={setDisplayUnit}
            onDraftParam={handleDraftParam}
            onCommitParam={handleCommitParam}
            onToggleLock={(k) => {
              setRecipe({ ...recipe, locks: { ...recipe.locks, [k]: !recipe.locks[k] } });
              setSavedFlag(false);
            }}
            onResetParam={(k) => {
              const spec = capabilities.registry.parameters.find((p) => p.key === k);
              if (spec) handleCommitParam(k, spec.default);
            }}
            onResetFamily={(fam) => {
              const nextParams = { ...recipe.parameters };
              for (const spec of capabilities.registry.parameters) {
                if (spec.family === fam && !recipe.locks[spec.key]) {
                  nextParams[spec.key] = spec.default;
                }
              }
              commitRecipe({ ...recipe, parameters: nextParams }, `Reset ${fam}`);
            }}
            onResetAll={() => {
              if (!recipe.preset_id && recreatedRecipe) commitRecipe(recreatedRecipe, 'Reset to recreated design');
              else handleSelectPreset(recipe.preset_id || 'stella');
            }}
            onContourLinesChange={(on) => {
              const next = { ...recipe, export_profile: { ...recipe.export_profile, contour_lines: on } };
              rememberForUndo(next);
              setRecipe(next);
              setSavedFlag(false);
            }}
            onEnvelopeOptionChange={(k, v) =>
              commitRecipe({ ...recipe, envelope_options: { ...recipe.envelope_options, [k]: v } }, `Set ${k}`)
            }
          />
        </div>

        {/* Center Canvas Area */}
        <main className="relative flex flex-1 flex-col min-w-0 overflow-hidden">
          {/* Preview Mode Selector Bar */}
          <div className="flex flex-wrap items-center justify-between gap-2 border-b border-studio-border bg-studio-panel/80 px-3 py-1.5 text-xs">
            <div className="flex flex-wrap items-center gap-1" role="tablist" aria-label="Preview modes">
              {(
                [
                  ['material', 'Material'],
                  ['contours', 'Cut Contours'],
                  ['construction', 'Construction'],
                  ['structural', 'Structural Checks'],
                  ['layers', 'Layer Stack'],
                  ['exploded3d', 'Exploded 3D'],
                ] as [PreviewMode, string][]
              ).map(([m, label]) => (
                <button
                  key={m}
                  type="button"
                  role="tab"
                  aria-selected={previewMode === m}
                  onClick={() => setPreviewMode(m)}
                  className={`rounded px-2 py-1 text-[11px] font-medium transition-colors ${
                    previewMode === m
                      ? 'bg-studio-accent text-white'
                      : 'text-studio-muted hover:bg-white/5 hover:text-studio-ink'
                  }`}
                >
                  {label}
                </button>
              ))}
            </div>

            {/* Work surface & material swatches */}
            <div className="flex items-center gap-2">
              <div className="flex items-center gap-1">
                {MATERIAL_SWATCHES.map((s) => (
                  <button
                    key={s.color}
                    type="button"
                    title={s.name}
                    onClick={() => setMaterialColor(s.color)}
                    className={`h-4 w-4 rounded-full border ${
                      materialColor === s.color ? 'border-studio-accent scale-110' : 'border-white/25'
                    }`}
                    style={{ backgroundColor: s.color }}
                  />
                ))}
              </div>
              <div className="h-3.5 w-px bg-studio-border" />
              <div className="flex rounded border border-studio-border bg-studio-bg p-0.5 text-[10px]">
                {(['parchment', 'dark', 'checkerboard'] as WorkSurface[]).map((ws) => (
                  <button
                    key={ws}
                    type="button"
                    onClick={() => setWorkSurface(ws)}
                    className={`rounded px-1.5 py-0.5 capitalize ${
                      workSurface === ws ? 'bg-studio-elevated text-studio-ink' : 'text-studio-muted'
                    }`}
                  >
                    {ws === 'checkerboard' ? 'Alpha' : ws}
                  </button>
                ))}
              </div>
            </div>
          </div>

          {errorBanner && (
            <div className="flex items-center justify-between bg-red-950/90 px-3 py-1.5 text-xs text-red-200 border-b border-red-800">
              <span>{errorBanner}</span>
              <button type="button" onClick={() => setErrorBanner(null)}>
                <X className="h-3.5 w-3.5" />
              </button>
            </div>
          )}

          {/* 2D Canvas or Exploded 3D */}
          <div className="relative flex-1 min-h-0">
            {previewMode === 'exploded3d' ? (
              <Exploded3DView
                stack={multilayerStack}
                spacingMm={explodedSpacingMm}
                onSpacingChange={setExplodedSpacingMm}
                workSurface={workSurface}
              />
            ) : (
              <CanvasViewport
                preview={preview}
                previousPreview={previousPreview}
                multilayerStack={multilayerStack}
                mode={previewMode}
                workSurface={workSurface}
                materialColor={materialColor}
                contourLines={recipe.export_profile?.contour_lines === true}
                framed={framed}
                camera={camera}
                onCameraChange={setCamera}
                showGrid={showGrid}
                showRulers={showRulers}
                showDimensions={showDimensions}
                compareMode={compareMode}
                onToggleGrid={() => setShowGrid((g) => !g)}
                onToggleRulers={() => setShowRulers((r) => !r)}
                onToggleDimensions={() => setShowDimensions((d) => !d)}
                onCompareModeChange={setCompareMode}
                onFitView={handleFitView}
                pxPerMmCalibrated={pxPerMmCalibrated}
                onSetRealScale={handleSetRealScale}
              />
            )}
            {showsLayers && layerCount === 1 && (
              <div className="absolute left-1/2 top-12 z-10 w-80 max-w-[92%] -translate-x-1/2 space-y-2 rounded-md border border-studio-border bg-studio-panel p-3 text-center text-xs shadow-xl">
                <div className="text-sm font-semibold">This design has one layer</div>
                <p className="text-studio-muted">Stack several cut sheets for a design with depth. How many layers?</p>
                <div className="flex justify-center gap-2">
                  {[3, 5, 7].map((n) => (
                    <button
                      key={n}
                      type="button"
                      onClick={() => {
                        setRightTab('layers');
                        if (window.innerWidth >= 1024) setRightDrawerOpen(true);
                        handleMultilayerChange('layer_count', n);
                      }}
                      className="rounded border border-studio-accent bg-studio-accent/15 px-4 py-1.5 font-semibold text-studio-accent hover:bg-studio-accent hover:text-white"
                    >
                      {n}
                    </button>
                  ))}
                </div>
              </div>
            )}
            {showsLayers && layersBusy && (
              <div className="absolute right-3 top-8 z-10 rounded border border-studio-border bg-studio-panel px-2 py-1 text-[11px] text-studio-ink" role="status">
                Building layers…
              </div>
            )}
          </div>
        </main>

        {/* Optional Right Drawer */}
        {(rightDrawerOpen || rightDrawerUsed) && (
          <div className={rightDrawerOpen ? 'w-80 shrink-0 h-full' : 'hidden'}>
            <RightDrawer
              documentVersion={documentVersion.current}
              activeTab={rightTab}
              onTabChange={setRightTab}
              capabilities={capabilities}
              recipe={recipe}
              preview={preview}
              multilayerStack={multilayerStack}
              onApplyRecipe={commitRecipe}
              onMultilayerChange={handleMultilayerChange}
              onToggleLayerVisibility={(idx) =>
                setMultilayerStack(
                  (st) => st && { ...st, layers: st.layers.map((l) => (l.index === idx ? { ...l, visible: !l.visible } : l)) }
                )
              }
              onShowOnlyLayer={(idx) => {
                if (!showsLayers) setPreviewMode('layers');
                setMultilayerStack(
                  (st) => st && { ...st, layers: st.layers.map((l) => ({ ...l, visible: idx === null || l.index === idx })) }
                );
              }}
              layersBusy={layersBusy}
              onExportLayers={() => handleExport('zip')}
              savedProjects={savedProjects}
              projectId={projectId}
              saving={saving}
              saved={projectId !== null && savedFlag}
              onRename={(name) => {
                setRecipe({ ...recipe, name });
                setSavedFlag(false);
              }}
              onSave={() => handleSaveProject()}
              onSaveCopy={() => handleSaveProject(true)}
              onDownloadRecipe={handleDownloadRecipe}
              onOpenFile={() => setRecreateOpen(true)}
              onLoadProject={async (id) => {
                try {
                  const res = await api.getProject(id);
                  openDesign(res.project.recipe, res.project.id);
                } catch (err) {
                  setErrorBanner(err instanceof Error ? err.message : String(err));
                }
              }}
              onDeleteProject={async (id) => {
                try {
                  await api.deleteProject(id);
                  setProjectId((current) => current === id ? null : current);
                  const list = await api.listProjects();
                  setSavedProjects(list.projects);
                } catch (err) {
                  setErrorBanner(err instanceof Error ? err.message : String(err));
                }
              }}
              settings={settings}
              onOpenAISettings={() => {
                setSettingsTab('ai');
                setSettingsOpen(true);
              }}
              aiAutoRequest={aiAutoRequest}
            />
          </div>
        )}
      </div>

      {/* BOTTOM STATUS STRIP */}
      <footer className="flex min-h-8 shrink-0 flex-wrap items-center justify-between gap-2 border-t border-studio-border bg-studio-panel px-3 py-1 font-mono text-[11px] text-studio-muted">
        <div className="flex flex-wrap items-center gap-3">
          {statusBadge()}
          {preview && (
            <>
              <span>
                {cutSize}
              </span>
              <span>Openings: <strong className="text-studio-ink">{preview.validation.opening_count}</strong></span>
              <span>Pieces: <strong className="text-studio-ink">{preview.validation.piece_count}</strong></span>
              <span>Cut: <strong className="text-studio-ink">{(preview.validation.total_cut_length_mm / 1000).toFixed(2)} m</strong></span>
              <span>
                Web:{' '}
                <strong className="text-studio-ink">
                  {preview.validation.narrowest_bridge_mm !== null
                    ? `${preview.validation.narrowest_bridge_mm.toFixed(2)} mm${preview.validation.narrowest_bridge_is_estimate ? ' (est)' : ''}`
                    : 'n/a'}
                </strong>
              </span>
            </>
          )}
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {preview &&
            !fitsBed(preview.envelope.width_mm, preview.envelope.height_mm, settings) && (
              <button
                type="button"
                onClick={() => {
                  setSettingsTab('laser');
                  setSettingsOpen(true);
                }}
                title={`Design (${preview.envelope.width_mm.toFixed(0)}×${preview.envelope.height_mm.toFixed(0)} mm) exceeds configured laser bed (${settings.bedWidthMm}×${settings.bedHeightMm} mm).`}
                className="flex items-center gap-1 rounded bg-red-950/90 px-1.5 py-0.5 text-[10px] text-red-200 border border-red-800"
              >
                <AlertTriangle className="h-3 w-3 shrink-0" />
                <span>EXCEEDS_BED</span>
              </button>
            )}
          {preview &&
            preview.validation.findings.slice(0, 3).map((f, idx) => (
              <button
                key={idx}
                type="button"
                onClick={() => {
                  if (f.code === 'UNCALIBRATED_KERF') {
                    setSettingsTab('laser');
                    setSettingsOpen(true);
                  } else {
                    zoomToLocation(f.location_mm);
                  }
                }}
                title={f.code === 'UNCALIBRATED_KERF' ? `${f.message} Click to configure in Laser Settings.` : f.message}
                className={`flex items-center gap-1 rounded px-1.5 py-0.5 text-[10px] ${
                  f.severity === 'hard_error'
                    ? 'bg-red-950 text-red-200 border border-red-800'
                    : 'bg-amber-950/80 text-amber-200 border border-amber-800/70'
                } cursor-pointer hover:underline`}
              >
                <AlertTriangle className="h-3 w-3 shrink-0" />
                <span className="max-w-44 truncate">{f.code}</span>
              </button>
            ))}
          {preview && (() => {
            const hasGeomAlerts = preview.validation.findings.some((f) => f.code !== 'UNCALIBRATED_KERF');
            return (
              <>
                <button
                  type="button"
                  onClick={handleAIFixOrImprove}
                  title={
                    hasGeomAlerts
                      ? 'Run verified AI repair to clear geometry/cutting alerts'
                      : 'Use AI to propose visual and laser-cutting improvements'
                  }
                  className="flex items-center gap-1 rounded border border-studio-accent/70 bg-studio-accent/15 px-2 py-0.5 font-sans text-[11px] font-medium text-studio-accent hover:bg-studio-accent hover:text-white transition-colors"
                >
                  <Sparkles className="h-3 w-3 shrink-0" />
                  <span>{hasGeomAlerts ? 'AI Fix Alerts' : 'AI Improve Design'}</span>
                </button>
                <span>{preview.compute_time_ms.toFixed(0)} ms</span>
                <span className="uppercase">{preview.backend_used}</span>
              </>
            );
          })()}
        </div>
      </footer>

      {recreateOpen && (
        <RecreateDialog
          open={recreateOpen}
          capabilities={capabilities}
          recipe={recipe}
          displayUnit={displayUnit}
          settings={settings}
          onUse={handleUseRecreated}
          onClose={() => setRecreateOpen(false)}
        />
      )}

      <SettingsModal
        open={settingsOpen}
        initialTab={settingsTab}
        settings={settings}
        onChange={updateSettings}
        onApplyLaserProfileToDesign={handleApplyLaserProfile}
        onClose={handleCloseSettings}
      />
    </div>
  );
}
