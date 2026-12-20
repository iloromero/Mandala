export interface ParameterSpec {
  index: number;
  key: string;
  family: string;
  family_label: string;
  label: string;
  type: 'float' | 'int' | 'uint32' | 'enum';
  units: string;
  step: number | null;
  default: number | string;
  min: number | null;
  max: number | null;
  options: string[];
  suggested_random_range: (number | string)[] | null;
  dependencies: string[];
  affected_stages: string[];
  default_locked: boolean;
  essential: boolean;
  help: string;
}

export interface SupplementalField {
  /** Stored in older designs but without any effect. */
  unused?: boolean;
  key: string;
  label: string;
  type: 'int' | 'float' | 'enum';
  min?: number;
  max?: number;
  options?: string[];
  default: number | string;
  units?: string;
}

export interface ConstructionSpec {
  id: string;
  name: string;
  group: string;
  tier: 'foundation' | 'extended';
  equation_ref: string;
  expected_symmetry: string;
  roles: string[];
  complexity_weight: number;
  stopping_rule: string;
  variants: string[];
  implemented: boolean;
}

export interface CapabilitiesResponse {
  manifest: Record<string, unknown>;
  registry: {
    total_first_class_parameters: number;
    family_order: string[];
    family_labels: Record<string, string>;
    family_counts: Record<string, number>;
    allowed_base_shapes: string[];
    parameters: ParameterSpec[];
    supplemental_registries: {
      multilayer_12: SupplementalField[];
      envelope_options: SupplementalField[];
    };
  };
  constructions: ConstructionSpec[];
  cuda: {
    available: boolean;
    device_name: string | null;
    active_in_auto: boolean;
    fallback_reason: string;
  };
  ai_enabled: boolean;
}

export interface DesignRecipe {
  name: string;
  schema_version: string;
  engine_version: string;
  prng_version: string;
  preset_id: string | null;
  recipe_hash?: string;
  parameters: Record<string, number | string>;
  locks: Record<string, boolean>;
  envelope_options: Record<string, string>;
  multilayer: Record<string, number | string>;
  layer_overrides: Record<string, unknown>[];
  ring_overrides: Record<string, Record<string, unknown>>;
  algorithm_coefficients: Record<string, unknown>;
  construction_tree: ConstructionNode[];
  ancestry: string[];
  material_profile: Record<string, unknown>;
  export_profile: Record<string, unknown>;
  ui_state: Record<string, unknown>;
}

export interface ConstructionNode {
  id: string;
  name: string;
  op: string;
  visible: boolean;
  locked: boolean;
  params: Record<string, unknown>;
}

export interface ContourPath {
  id: string;
  is_exterior: boolean;
  nesting_depth: number;
  exact_circle: [number, number, number] | null;
  layer_tag: string;
  area_mm2: number;
  perimeter_mm: number;
  points: [number, number][];
}

export interface ValidationFinding {
  code: string;
  severity: 'hard_error' | 'warning' | 'info';
  category: string;
  message: string;
  measured_value: number | null;
  required_value: number | null;
  units: string;
  is_estimate: boolean;
  location_mm: [number, number] | null;
}

export interface ValidationReport {
  status: 'valid' | 'warnings' | 'blocked';
  export_allowed: boolean;
  hard_error_count: number;
  warning_count: number;
  piece_count: number;
  opening_count: number;
  retained_area_mm2: number;
  envelope_area_mm2: number;
  waste_ratio: number;
  total_cut_length_mm: number;
  pierce_count: number;
  narrowest_bridge_mm: number | null;
  narrowest_bridge_is_estimate: boolean;
  narrowest_opening_mm: number | null;
  max_local_cut_density_mm_per_cm2: number;
  kerf_calibrated: boolean;
  kerf_compensation: string;
  target_dimensions_mm: [number, number];
  toolpath_dimensions_mm: [number, number];
  estimated_as_cut_dimensions_mm: [number, number];
  findings: ValidationFinding[];
}

export interface PreviewData {
  recipe_hash: string;
  geometry_hash: string;
  draft: boolean;
  backend_used: string;
  compute_time_ms: number;
  envelope: {
    base_shape: string;
    polygon_orientation: string;
    width_mm: number;
    height_mm: number;
    bounding_box_mm: [number, number, number, number];
    across_flats_mm: number;
    across_corners_mm: number;
    inscribed_radius_mm: number;
    circumscribed_radius_mm: number;
    is_exact_circle: boolean;
  };
  contours: ContourPath[];
  construction_lines: [number, number][][];
  weave_lines: [number, number][][];
  /** Settings this drawing depends on; all others have no effect on it. */
  used_parameters: string[];
  /** Why a setting changes nothing here, or was limited. */
  parameter_notes?: Record<string, string>;
  bridges_added: Record<string, unknown>[];
  validation: ValidationReport;
  effective_depth: number;
  skipped_branches: number;
}

export interface LayerData {
  index: number;
  name: string;
  thickness_mm: number;
  z_offset_mm: number;
  color: string;
  visible: boolean;
  geometry_hash: string;
  contours: ContourPath[];
  validation: ValidationReport;
  registration_holes: [number, number, number][];
  nested_in_below: boolean;
  glue_overlap_area_mm2: number;
  warnings: string[];
}

export interface MultilayerStackData {
  layer_count: number;
  total_thickness_mm: number;
  stack_mode: string;
  envelope_bounds_mm: [number, number, number, number];
  stack_valid: boolean;
  stack_warnings: string[];
  layers: LayerData[];
}

/** Names for a design, chosen by an AI model or built from its recipe. */
export interface DesignNames {
  name: string;
  alternatives: string[];
  rationale: string;
  classification: string;
  source: 'model' | 'built_in';
  model_name: string | null;
  note: string | null;
}

export interface PresetSummary {
  id: string;
  name: string;
  description: string;
  shape: string;
  category: string;
  layer_count: number;
}

export type PreviewMode =
  | 'material'
  | 'contours'
  | 'construction'
  | 'structural'
  | 'layers'
  | 'exploded3d';

export type RevisionStatus = 'draft' | 'validating' | 'verified' | 'failed' | 'stale';
export type WorkSurface = 'parchment' | 'dark' | 'checkerboard';
/** A language model server that answered the search in the settings. */
export interface ModelServer {
  provider: 'ollama' | 'openai_compatible';
  software: string;
  base_url: string;
  endpoint_url: string;
  local: boolean;
  needs_key: boolean;
  model_names: string[];
}

export type RightTab = 'variations' | 'evolution' | 'layers' | 'tree' | 'history' | 'ai';

export type ReverseEngineerReadAs = 'auto' | 'dark' | 'light' | 'lines';

export interface DesignMatch {
  score: number;
  quality: 'exact' | 'close' | 'similar' | 'loose' | 'copy' | 'evened';
  construction: string;
  secondary_construction: string;
  measured: {
    read_as: string;
    base_shape: string;
    polygon_orientation: string;
    shape_overlap: number;
    width_mm: number;
    height_mm: number;
    width_source: 'request' | 'file' | 'laser_bed' | 'current_design';
    frame_width_mm: number | null;
    rib_width_mm: number;
    symmetry_order: number;
    straightened_deg: number;
  } | null;
  cleaned_image: string | null;
  notes: string[];
  recipe: DesignRecipe;
  preview: PreviewData;
}

export interface ReverseEngineerJob {
  job_id: string;
  state: 'queued' | 'running' | 'completed' | 'cancelled' | 'failed';
  stage: string;
  progress: number;
  error: string | null;
  result: {
    source: 'image' | 'vector' | 'recipe';
    matches: DesignMatch[];
    candidates_compared: number;
    elapsed_s: number;
  } | null;
}

/** Outlines simplified for a small picture. */
export interface Thumbnail {
  contours: { points: [number, number][] }[];
  bounds_mm: [number, number, number, number];
}
