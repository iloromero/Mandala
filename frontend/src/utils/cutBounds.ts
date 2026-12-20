import type { PreviewData } from '../types';

/** Outer bounds of the piece that is cut: the panel, or the motif itself when the outer shape is left out. */
export function cutBounds(data: PreviewData, framed: boolean): [number, number, number, number] {
  const panel = data.envelope.bounding_box_mm;
  if (framed) return panel;
  let [minx, miny, maxx, maxy] = [Infinity, Infinity, -Infinity, -Infinity];
  for (const contour of data.contours) {
    if (!contour.is_exterior) continue;
    for (const [x, y] of contour.points) {
      minx = Math.min(minx, x);
      miny = Math.min(miny, y);
      maxx = Math.max(maxx, x);
      maxy = Math.max(maxy, y);
    }
  }
  return minx < maxx ? [minx, miny, maxx, maxy] : panel;
}
