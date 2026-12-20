"""Analytic construction primitives, adaptive sampling, canonical contour ordering, and SHA-256 hashing."""

from __future__ import annotations

import hashlib
import json
import math
from dataclasses import dataclass, field
from typing import Any, Callable, Sequence

import numpy as np
import shapely
from shapely.geometry import LineString, MultiPolygon, Point, Polygon
from shapely.geometry.polygon import orient

from mandala_core.manifest import (
    DEFAULT_CHORD_ERROR_MM,
    HASH_QUANTIZATION_MM,
    MAX_SEGMENTS_PER_CURVE,
    ROUNDING_GRID_MM,
)
from mandala_core.rib_style import current_style


@dataclass(frozen=True)
class ContourPath:
    """Validated closed machine contour (either exact circle or closed vertex ring)."""

    contour_id: str
    is_exterior: bool
    nesting_depth: int
    points: tuple[tuple[float, float], ...]
    exact_circle: tuple[float, float, float] | None = None  # (cx, cy, r) if exact unmodified circle
    layer_tag: str = "CUT_INNER"
    area_mm2: float = 0.0
    perimeter_mm: float = 0.0

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.contour_id,
            "is_exterior": self.is_exterior,
            "nesting_depth": self.nesting_depth,
            "exact_circle": list(self.exact_circle) if self.exact_circle else None,
            "layer_tag": self.layer_tag,
            "area_mm2": round(self.area_mm2, 4),
            "perimeter_mm": round(self.perimeter_mm, 4),
            "points": [[round(x, 4), round(y, 4)] for x, y in self.points],
        }


def adaptive_sample_parametric(
    fn: Callable[[float], tuple[float, float]],
    t0: float,
    t1: float,
    chord_error_mm: float = DEFAULT_CHORD_ERROR_MM,
    min_segments: int = 24,
    max_segments: int = MAX_SEGMENTS_PER_CURVE,
) -> list[tuple[float, float]]:
    """Sample a 2D parametric curve adaptively by midpoint chord deviation."""
    ts = np.linspace(t0, t1, max(min_segments, 8) + 1)
    pts = [fn(float(t)) for t in ts]
    out_t = [float(ts[0])]
    out_p = [pts[0]]

    stack: list[tuple[float, tuple[float, float], float, tuple[float, float], int]] = []
    for i in range(len(ts) - 1, 0, -1):
        stack.append((float(ts[i - 1]), pts[i - 1], float(ts[i]), pts[i], 0))

    max_depth = 8
    while stack and len(out_p) < max_segments:
        ta, pa, tb, pb, depth = stack.pop()
        tm = 0.5 * (ta + tb)
        pm = fn(tm)
        mx = 0.5 * (pa[0] + pb[0])
        my = 0.5 * (pa[1] + pb[1])
        err = math.hypot(pm[0] - mx, pm[1] - my)
        if err > chord_error_mm and depth < max_depth and len(out_p) + len(stack) < max_segments:
            stack.append((tm, pm, tb, pb, depth + 1))
            stack.append((ta, pa, tm, pm, depth + 1))
        else:
            out_t.append(tb)
            out_p.append(pb)

    return out_p


def stroke_polyline(
    pts: Sequence[tuple[float, float]],
    width_mm: float,
    closed: bool = False,
    quad_segs: int = 8,
) -> Polygon:
    """Expand a 2D centerline polyline into a solid material band of width_mm."""
    if len(pts) < 2:
        return Polygon()
    style = current_style()
    if style is not None:
        drawn = style.rib_width(width_mm)
        if drawn is None:
            return Polygon()
        pts, width_mm = style.shaped(pts, closed), drawn
    coords = list(pts)
    if closed and coords[0] != coords[-1]:
        coords.append(coords[0])
    geom = LineString(coords).buffer(
        width_mm / 2.0,
        cap_style="round",
        join_style="round",
        quad_segs=quad_segs,
    )
    if geom.is_empty:
        return Polygon()
    return geom


def ring_band(
    cx: float,
    cy: float,
    radius_mm: float,
    width_mm: float,
    quad_segs: int = 64,
) -> Polygon:
    """Create a circular material ring centered at (cx, cy)."""
    style = current_style()
    if style is not None:
        drawn = style.rib_width(width_mm)
        if drawn is None:
            return Polygon()
        width_mm = drawn
    r_out = radius_mm + width_mm / 2.0
    r_in = max(radius_mm - width_mm / 2.0, 0.0)
    p = Point(cx, cy)
    outer = p.buffer(r_out, quad_segs=quad_segs)
    if r_in <= 1e-6:
        return outer
    return outer.difference(p.buffer(r_in, quad_segs=quad_segs))


def set_precision_clean(geom: Any, grid_size: float = ROUNDING_GRID_MM) -> Any:
    """Apply explicit GEOS precision model and make valid deterministically."""
    if geom is None or geom.is_empty:
        return Polygon()
    snapped = shapely.set_precision(geom, grid_size=grid_size)
    if not snapped.is_valid:
        snapped = shapely.make_valid(snapped)
    if snapped.geom_type not in ("Polygon", "MultiPolygon"):
        # Shapes that only touch the panel edge leave lines or points behind, which are not material
        parts = [g for part in shapely.get_parts(snapped) for g in shapely.get_parts(part)]
        snapped = shapely.union_all([g for g in parts if g.geom_type == "Polygon"])
        if snapped.is_empty:
            return Polygon()
    return snapped


def _canonicalize_ring(
    coords: Sequence[tuple[float, float]],
    ccw: bool,
) -> tuple[tuple[float, float], ...]:
    """Rotate closed ring to lexicographically smallest vertex and enforce winding."""
    pts = list(coords)
    if len(pts) > 1 and math.hypot(pts[0][0] - pts[-1][0], pts[0][1] - pts[-1][1]) < 1e-9:
        pts = pts[:-1]
    if len(pts) < 3:
        return tuple((float(x), float(y)) for x, y in pts)

    # Signed area
    area2 = 0.0
    n = len(pts)
    for i in range(n):
        x1, y1 = pts[i]
        x2, y2 = pts[(i + 1) % n]
        area2 += x1 * y2 - x2 * y1
    is_ccw = area2 > 0.0
    if is_ccw != ccw:
        pts.reverse()

    # Rotate to deterministic lexicographic minimum (quantized)
    min_idx = min(
        range(len(pts)),
        key=lambda i: (round(pts[i][0], 4), round(pts[i][1], 4)),
    )
    rotated = pts[min_idx:] + pts[:min_idx]
    return tuple((float(x), float(y)) for x, y in rotated)


def detect_exact_circle(
    pts: Sequence[tuple[float, float]],
    tol_mm: float = 0.05,
) -> tuple[float, float, float] | None:
    """Detect if a closed ring represents a circle within tol_mm."""
    if len(pts) < 24:
        return None
    arr = np.asarray(pts, dtype=np.float64)
    cx = float(np.mean(arr[:, 0]))
    cy = float(np.mean(arr[:, 1]))
    dists = np.hypot(arr[:, 0] - cx, arr[:, 1] - cy)
    r = float(np.mean(dists))
    if r < 1.0:
        return None
    # All points of a square with rounded corners are equally far out as well; only a circle has no long edges
    if float(np.max(np.hypot(*(arr - np.roll(arr, 1, axis=0)).T))) > 0.55 * r:
        return None
    if float(np.max(np.abs(dists - r))) <= tol_mm:
        return (round(cx, 5), round(cy, 5), round(r, 5))
    return None


def extract_canonical_contours(
    retained_geom: Polygon | MultiPolygon,
    exact_outer_circle: tuple[float, float, float] | None = None,
) -> list[ContourPath]:
    """Extract canonically ordered, winding-normalized machine contours.

    Order: all inner holes first (sorted by deterministic geometric key), then exteriors last.
    """
    if retained_geom.is_empty:
        return []

    polys: list[Polygon] = []
    if isinstance(retained_geom, Polygon):
        polys = [retained_geom]
    elif isinstance(retained_geom, MultiPolygon):
        polys = [g for g in retained_geom.geoms if isinstance(g, Polygon) and g.area > 1e-6]
    else:
        polys = [g for g in getattr(retained_geom, "geoms", []) if isinstance(g, Polygon) and g.area > 1e-6]

    inner_entries: list[tuple[tuple[float, float, float, float], ContourPath]] = []
    outer_entries: list[tuple[tuple[float, float, float, float], ContourPath]] = []

    for poly in polys:
        p_orient = orient(poly, sign=1.0)  # CCW exterior, CW interiors
        ext_pts = _canonicalize_ring(list(p_orient.exterior.coords), ccw=True)
        ext_area = float(p_orient.area)
        ext_perim = float(p_orient.exterior.length)
        ext_bounds = p_orient.bounds
        ext_circle = exact_outer_circle if (exact_outer_circle and len(polys) == 1) else detect_exact_circle(ext_pts)
        outer_key = (round(ext_bounds[0], 3), round(ext_bounds[1], 3), round(ext_area, 3), round(ext_perim, 3))
        outer_entries.append(
            (
                outer_key,
                ContourPath(
                    contour_id="",
                    is_exterior=True,
                    nesting_depth=0,
                    points=ext_pts,
                    exact_circle=ext_circle,
                    layer_tag="CUT_OUTER",
                    area_mm2=ext_area,
                    perimeter_mm=ext_perim,
                ),
            )
        )

        for interior in p_orient.interiors:
            h_poly = Polygon(interior)
            h_area = float(h_poly.area)
            if h_area <= 1e-5:
                continue
            h_pts = _canonicalize_ring(list(interior.coords), ccw=False)
            h_perim = float(interior.length)
            hb = h_poly.bounds
            h_circle = detect_exact_circle(h_pts)
            h_key = (round(hb[0], 3), round(hb[1], 3), round(h_area, 3), round(h_perim, 3))
            inner_entries.append(
                (
                    h_key,
                    ContourPath(
                        contour_id="",
                        is_exterior=False,
                        nesting_depth=1,
                        points=h_pts,
                        exact_circle=h_circle,
                        layer_tag="CUT_INNER",
                        area_mm2=h_area,
                        perimeter_mm=h_perim,
                    ),
                )
            )

    inner_entries.sort(key=lambda item: item[0])
    outer_entries.sort(key=lambda item: item[0])

    contours: list[ContourPath] = []
    for idx, (_, c) in enumerate(inner_entries, start=1):
        contours.append(
            ContourPath(
                contour_id=f"Contour-Inner-{idx}",
                is_exterior=False,
                nesting_depth=c.nesting_depth,
                points=c.points,
                exact_circle=c.exact_circle,
                layer_tag="CUT_INNER",
                area_mm2=c.area_mm2,
                perimeter_mm=c.perimeter_mm,
            )
        )
    for idx, (_, c) in enumerate(outer_entries, start=1):
        contours.append(
            ContourPath(
                contour_id=f"Contour-Outer-{idx}",
                is_exterior=True,
                nesting_depth=0,
                points=c.points,
                exact_circle=c.exact_circle,
                layer_tag="CUT_OUTER",
                area_mm2=c.area_mm2,
                perimeter_mm=c.perimeter_mm,
            )
        )
    return contours


def canonical_geometry_hash(
    contours: Sequence[ContourPath],
    quant_mm: float = HASH_QUANTIZATION_MM,
) -> str:
    """Compute a deterministic SHA-256 hash of quantized canonical contours."""
    inv = 1.0 / quant_mm
    payload = []
    for c in contours:
        q_pts = [[int(round(x * inv)), int(round(y * inv))] for x, y in c.points]
        payload.append(
            {
                "ext": c.is_exterior,
                "d": c.nesting_depth,
                "pts": q_pts,
            }
        )
    raw = json.dumps(payload, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()
