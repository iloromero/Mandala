import type { DesignRecipe, ParameterSpec } from '../types';

export const MIN_SIDE_MM = 50;
export const MAX_SIDE_MM = 1200;

/** One way to state the size of a shape; value = stored width × factor. */
export interface SizeMeasure {
  id: string;
  label: string;
  factor: number;
}

const COS_22 = Math.cos(Math.PI / 8);

/** Measures that make sense for a shape, the usual one first. The design always stores the outer width. */
export function sizeMeasures(shape: string, orientation: string): SizeMeasure[] {
  const pointTop = orientation === 'point_top';
  switch (shape) {
    case 'circle':
      return [
        { id: 'diameter', label: 'Diameter', factor: 1 },
        { id: 'radius', label: 'Radius', factor: 0.5 },
      ];
    case 'square':
      return [{ id: 'side', label: 'Side length', factor: 1 }];
    case 'hexagon': {
      // The width runs corner to corner with a flat top, and flat to flat with a point on top
      const corners = pointTop ? 2 / Math.sqrt(3) : 1;
      return [
        { id: 'flats', label: 'Across flats', factor: (corners * Math.sqrt(3)) / 2 },
        { id: 'corners', label: 'Across corners', factor: corners },
        { id: 'side', label: 'Side length', factor: corners / 2 },
      ];
    }
    case 'octagon': {
      const corners = pointTop ? 1 : 1 / COS_22;
      return [
        { id: 'flats', label: 'Across flats', factor: corners * COS_22 },
        { id: 'corners', label: 'Across corners', factor: corners },
        { id: 'side', label: 'Side length', factor: corners * Math.sin(Math.PI / 8) },
      ];
    }
    default:
      return [{ id: 'width', label: 'Width', factor: 1 }];
  }
}

const clampSide = (mm: number) => Math.min(MAX_SIDE_MM, Math.max(MIN_SIDE_MM, Math.round(mm * 100) / 100));

/** Apply one change and keep width, height, and ratio consistent with the shape. */
export function withLinkedSize(
  params: DesignRecipe['parameters'],
  key: string,
  val: number | string
): DesignRecipe['parameters'] {
  const next = { ...params, [key]: val };
  const width = Number(next['global.width_mm']);
  if (next['global.base_shape'] !== 'rectangle') {
    next['global.height_mm'] = width;
    next['global.aspect_ratio'] = 1.0;
    return next;
  }
  if (key === 'global.base_shape' && params['global.base_shape'] !== 'rectangle') {
    // Start as a clear rectangle (3:2); equal sides would look like the square that was there before
    next['global.height_mm'] = width / 1.5 >= MIN_SIDE_MM ? clampSide(width / 1.5) : clampSide(width * 1.5);
  } else if (key === 'global.aspect_ratio' && Number(val) > 0) {
    next['global.height_mm'] = clampSide(width / Number(val));
  }
  next['global.aspect_ratio'] = Math.round((width / Math.max(1, Number(next['global.height_mm']))) * 10000) / 10000;
  return next;
}

/** Outer height of a shape for each mm of its width. */
function heightPerWidth(recipe: DesignRecipe): number {
  const shape = recipe.parameters['global.base_shape'];
  if (shape === 'rectangle') return Number(recipe.parameters['global.height_mm']) / Number(recipe.parameters['global.width_mm']);
  if (shape === 'hexagon') return recipe.envelope_options.polygon_orientation === 'point_top' ? 2 / Math.sqrt(3) : Math.sqrt(3) / 2;
  return 1;
}

/**
 * Give a design the largest size that fits the laser bed, lying or standing.
 * When it grows, ribs, frame, and other lengths grow with it, so it keeps its look. They never get thinner.
 */
export function sizedToBed(
  recipe: DesignRecipe,
  specs: ParameterSpec[],
  bed: { bedWidthMm: number; bedHeightMm: number }
): DesignRecipe {
  const width = Number(recipe.parameters['global.width_mm']);
  const height = width * heightPerWidth(recipe);
  const bedShort = Math.min(bed.bedWidthMm, bed.bedHeightMm);
  const bedLong = Math.max(bed.bedWidthMm, bed.bedHeightMm, 0);
  if (!(width > 0 && height > 0 && bedShort >= MIN_SIDE_MM)) return recipe;
  const longest = Math.max(width, height);
  const factor = Math.min(bedShort / Math.min(width, height), bedLong / longest, MAX_SIDE_MM / longest);
  // Rounded down, so the design never ends up a hair larger than the bed
  const scaledSide = (mm: number) => Math.max(MIN_SIDE_MM, Math.floor(mm * factor * 100 + 1e-6) / 100);

  const parameters = { ...recipe.parameters };
  if (factor > 1) {
    for (const spec of specs) {
      if (spec.units !== 'mm' || spec.key.startsWith('mfg.') || spec.key.startsWith('global.')) continue;
      const scaled = Math.round(Number(parameters[spec.key]) * factor * 100) / 100;
      if (!Number.isFinite(scaled)) continue;
      parameters[spec.key] = Math.min(Number(spec.max ?? scaled), Math.max(Number(spec.min ?? scaled), scaled));
    }
  }
  if (parameters['global.base_shape'] === 'rectangle') parameters['global.height_mm'] = scaledSide(height);
  return { ...recipe, parameters: withLinkedSize(parameters, 'global.width_mm', scaledSide(width)) };
}
