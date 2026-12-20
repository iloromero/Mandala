import type { WorkSurface } from './types';

export interface StudioSettings {
  /** Raised when saved settings need a change; see `upgraded`. */
  profileVersion: number;

  // Appearance & Workspace
  theme: 'dark' | 'light';
  defaultUnit: 'mm' | 'in';
  defaultWorkSurface: WorkSurface;
  monitorPpi: number;
  draftDebounceMs: number;

  // AI & Model Configuration
  aiProvider: 'mock' | 'ollama' | 'openai_compatible';
  aiEndpointUrl: string;
  aiModelName: string;
  aiApiKey: string;
  aiAllowExternal: boolean;
  aiExtraScanHosts: string;

  // Laser Machine & Material Profile (portable defaults that work with any laser)
  laserProfileName: string;
  bedWidthMm: number;
  bedHeightMm: number;
  stockThicknessMm: number;
  kerfMm: number;
  kerfCalibrated: boolean;
  kerfCompensation: 'external_cam' | 'internal_engine' | 'off';
  minBridgeWidthMm: number;
  minOpeningWidthMm: number;
  minInternalRadiusMm: number;
  maxCutDensityMmPerCm2: number;
  simplificationChordMm: number;
  connectivity: 'single_piece' | 'multiple_allowed';
  laserSpeedMmS: number | null;
  pierceDelayS: number | null;
  hourlyRate: number | null;

  // Export & Compute Defaults
  defaultExportFormat: 'svg' | 'dxf' | 'png' | 'zip';
  svgStrokeWidthMm: number;
  dxfProfile: 'modern' | 'compatibility';
  pngDpi: number;
  pngMode: 'material' | 'contour';
  pngBackground: 'transparent' | 'white';
  computeBackend: 'auto' | 'cpu' | 'cuda';
}

/** Bed size from Creality's Falcon2 manual. A kerf depends on the material, so it stays empty until measured. */
const FALCON2_22W = {
  laserProfileName: 'Creality Falcon2 22W — 3.175 mm (1/8") Plywood',
  bedWidthMm: 400,
  bedHeightMm: 415,
  stockThicknessMm: 3.175,
  kerfMm: 0.0,
  kerfCalibrated: false,
  kerfCompensation: 'external_cam',
  minBridgeWidthMm: 2.0,
  minOpeningWidthMm: 2.0,
  minInternalRadiusMm: 0.5,
  maxCutDensityMmPerCm2: 45.0,
  simplificationChordMm: 0.05,
  laserSpeedMmS: null,
  pierceDelayS: null,
} satisfies Partial<StudioSettings>;

/** The default until version 2 of the settings. */
const FALCON_A1_PRO_20W = {
  ...FALCON2_22W,
  laserProfileName: 'Creality Falcon A1 Pro 20W — 3.175 mm (1/8") Plywood',
  bedWidthMm: 358,
  bedHeightMm: 268,
} satisfies Partial<StudioSettings>;

export const DEFAULT_SETTINGS: StudioSettings = {
  profileVersion: 3,

  theme: 'dark',
  defaultUnit: 'mm',
  defaultWorkSurface: 'parchment',
  monitorPpi: 96,
  draftDebounceMs: 70,

  aiProvider: 'mock',
  aiEndpointUrl: 'http://127.0.0.1:11434/api/chat',
  aiModelName: 'llama3.2',
  aiApiKey: '',
  aiAllowExternal: false,
  aiExtraScanHosts: '',

  ...FALCON2_22W,
  connectivity: 'single_piece',
  hourlyRate: null,

  defaultExportFormat: 'svg',
  svgStrokeWidthMm: 0.2,
  dxfProfile: 'modern',
  pngDpi: 300,
  pngMode: 'material',
  pngBackground: 'transparent',
  computeBackend: 'auto',
};

export interface LaserMachinePreset {
  id: string;
  label: string;
  patch: Partial<StudioSettings>;
}

export const LASER_MACHINE_PRESETS: LaserMachinePreset[] = [
  {
    id: 'falcon2_22w',
    label: 'Creality Falcon2 22W — 3.175 mm (1/8") Plywood (default)',
    patch: FALCON2_22W,
  },
  {
    id: 'falcon_a1_pro_20w',
    label: 'Creality Falcon A1 Pro 20W — 3.175 mm (1/8") Plywood',
    patch: FALCON_A1_PRO_20W,
  },
  {
    id: 'universal',
    label: 'Universal Safe Default (Any Laser — 3.175 mm / 1/8")',
    patch: {
      laserProfileName: 'Universal Safe Default (3.175 mm / 1/8")',
      bedWidthMm: 600,
      bedHeightMm: 400,
      stockThicknessMm: 3.175,
      kerfMm: 0.0,
      kerfCalibrated: false,
      kerfCompensation: 'external_cam',
      minBridgeWidthMm: 2.0,
      minOpeningWidthMm: 2.0,
      minInternalRadiusMm: 0.5,
      maxCutDensityMmPerCm2: 45.0,
      simplificationChordMm: 0.05,
      laserSpeedMmS: null,
      pierceDelayS: null,
    },
  },
  {
    id: 'co2_birch',
    label: 'CO₂ Laser (40–100W) — 3 mm Baltic Birch / Acrylic',
    patch: {
      laserProfileName: 'CO₂ Laser — 3 mm Birch / Acrylic',
      bedWidthMm: 700,
      bedHeightMm: 500,
      stockThicknessMm: 3.0,
      kerfMm: 0.15,
      kerfCalibrated: false,
      kerfCompensation: 'external_cam',
      minBridgeWidthMm: 1.8,
      minOpeningWidthMm: 1.8,
      minInternalRadiusMm: 0.4,
      maxCutDensityMmPerCm2: 50.0,
      simplificationChordMm: 0.05,
      laserSpeedMmS: 18,
      pierceDelayS: 0.05,
    },
  },
  {
    id: 'diode_wood',
    label: 'Diode Laser (10–40W) — 3 mm Basswood / Plywood',
    patch: {
      laserProfileName: 'Diode Laser — 3 mm Basswood',
      bedWidthMm: 400,
      bedHeightMm: 400,
      stockThicknessMm: 3.0,
      kerfMm: 0.12,
      kerfCalibrated: false,
      kerfCompensation: 'external_cam',
      minBridgeWidthMm: 2.0,
      minOpeningWidthMm: 2.0,
      minInternalRadiusMm: 0.5,
      maxCutDensityMmPerCm2: 42.0,
      simplificationChordMm: 0.05,
      laserSpeedMmS: 8,
      pierceDelayS: 0.08,
    },
  },
  {
    id: 'fiber_metal',
    label: 'Fiber / Galvo Laser — 1 mm Thin Metal Sheet',
    patch: {
      laserProfileName: 'Fiber Laser — 1 mm Metal Sheet',
      bedWidthMm: 300,
      bedHeightMm: 300,
      stockThicknessMm: 1.0,
      kerfMm: 0.05,
      kerfCalibrated: false,
      kerfCompensation: 'external_cam',
      minBridgeWidthMm: 1.0,
      minOpeningWidthMm: 1.0,
      minInternalRadiusMm: 0.2,
      maxCutDensityMmPerCm2: 80.0,
      simplificationChordMm: 0.02,
      laserSpeedMmS: 45,
      pierceDelayS: 0.03,
    },
  },
  {
    id: 'cardstock',
    label: 'Paper / Heavy Cardstock / Craft Cutter',
    patch: {
      laserProfileName: 'Heavy Cardstock (0.5 mm)',
      bedWidthMm: 305,
      bedHeightMm: 305,
      stockThicknessMm: 0.5,
      kerfMm: 0.08,
      kerfCalibrated: false,
      kerfCompensation: 'off',
      minBridgeWidthMm: 1.2,
      minOpeningWidthMm: 1.2,
      minInternalRadiusMm: 0.3,
      maxCutDensityMmPerCm2: 65.0,
      simplificationChordMm: 0.05,
      laserSpeedMmS: 35,
      pierceDelayS: 0.02,
    },
  },
];

const STORAGE_KEY = 'mandala_studio_settings_v1';

/** Bring settings saved by an older version up to date. */
function upgraded(saved: Partial<StudioSettings>): Partial<StudioSettings> {
  if ((saved.profileVersion ?? 1) >= DEFAULT_SETTINGS.profileVersion) return saved;
  const next = { ...saved, profileVersion: DEFAULT_SETTINGS.profileVersion };
  // Ready-made profiles used to mark their typical kerf as measured
  const readyMade = LASER_MACHINE_PRESETS.find((p) => p.patch.laserProfileName === saved.laserProfileName);
  if (readyMade && saved.kerfMm === readyMade.patch.kerfMm) next.kerfCalibrated = false;
  // A browser that still has an old default machine gets the new one; a kerf and limits set by hand stay
  if (
    saved.laserProfileName === FALCON_A1_PRO_20W.laserProfileName &&
    saved.bedWidthMm === FALCON_A1_PRO_20W.bedWidthMm &&
    saved.bedHeightMm === FALCON_A1_PRO_20W.bedHeightMm
  ) {
    const { laserProfileName, bedWidthMm, bedHeightMm } = FALCON2_22W;
    return { ...next, laserProfileName, bedWidthMm, bedHeightMm };
  }
  const oldDefault =
    (saved.laserProfileName ?? '').startsWith('Universal Safe Default') &&
    saved.bedWidthMm === 600 &&
    saved.bedHeightMm === 400 &&
    !saved.kerfMm;
  return oldDefault ? { ...next, ...FALCON2_22W } : next;
}

export function loadSettings(): StudioSettings {
  try {
    const raw = localStorage.getItem(STORAGE_KEY);
    if (!raw) return { ...DEFAULT_SETTINGS };
    return { ...DEFAULT_SETTINGS, ...upgraded(JSON.parse(raw)) };
  } catch {
    return { ...DEFAULT_SETTINGS };
  }
}

export function saveSettings(s: StudioSettings): void {
  try {
    localStorage.setItem(STORAGE_KEY, JSON.stringify(s));
  } catch {
    // ignore storage quota errors
  }
}
