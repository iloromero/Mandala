"""Exact outer envelopes for the 5 supported base shapes: Circle, Square, Rectangle, Hexagon, Octagon.

Never exposes a 6th outer shape. Preserves true geometric regularity for circles and polygons,
computes across-flats and across-corners measurements, and generates frame bands and corner ornaments.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any

import numpy as np
import shapely
from shapely.geometry import Point, Polygon, box

from mandala_core.registry import ALLOWED_BASE_SHAPES


@dataclass(frozen=True)
class EnvelopeResult:
    """Computed outer envelope, inner working area, frame solid, and physical metrics."""

    shape: str
    outer_polygon: Polygon
    inner_polygon: Polygon
    frame_solid: Polygon
    is_exact_circle: bool
    outer_radius_mm: float | None
    width_mm: float
    height_mm: float
    bounding_box_mm: tuple[float, float, float, float]
    across_flats_mm: float
    across_corners_mm: float
    inscribed_radius_mm: float
    circumscribed_radius_mm: float
    polygon_orientation: str

    def metrics_dict(self) -> dict[str, Any]:
        minx, miny, maxx, maxy = self.bounding_box_mm
        return {
            "base_shape": self.shape,
            "polygon_orientation": self.polygon_orientation,
            "width_mm": round(maxx - minx, 4),
            "height_mm": round(maxy - miny, 4),
            "bounding_box_mm": [round(minx, 4), round(miny, 4), round(maxx, 4), round(maxy, 4)],
            "across_flats_mm": round(self.across_flats_mm, 4),
            "across_corners_mm": round(self.across_corners_mm, 4),
            "inscribed_radius_mm": round(self.inscribed_radius_mm, 4),
            "circumscribed_radius_mm": round(self.circumscribed_radius_mm, 4),
            "is_exact_circle": self.is_exact_circle,
        }


def _regular_polygon(sides: int, circumradius: float, start_angle_rad: float) -> Polygon:
    angles = [start_angle_rad + 2.0 * math.pi * i / sides for i in range(sides)]
    coords = [(circumradius * math.cos(a), circumradius * math.sin(a)) for a in angles]
    return Polygon(coords)


def build_envelope(
    shape: str,
    width_mm: float,
    height_mm: float,
    frame_width_mm: float,
    frame_treatment: str = "matching_outline",
    frame_band_count: int = 1,
    frame_spacing_mm: float = 6.0,
    polygon_orientation: str = "flat_top",
    circle_quad_segs: int = 128,
) -> EnvelopeResult:
    """Build exact outer envelope and frame solid centered at (0, 0) in mm."""
    if shape not in ALLOWED_BASE_SHAPES:
        raise ValueError(f"Unsupported base shape '{shape}'. Allowed: {ALLOWED_BASE_SHAPES}")

    is_exact_circle = False
    outer_radius: float | None = None

    if shape == "circle":
        r = width_mm / 2.0
        outer = Point(0.0, 0.0).buffer(r, quad_segs=circle_quad_segs)
        is_exact_circle = True
        outer_radius = r
        across_flats = width_mm
        across_corners = width_mm
        inscribed_r = r
        circum_r = r
    elif shape == "square":
        half = width_mm / 2.0
        outer = box(-half, -half, half, half)
        across_flats = width_mm
        across_corners = width_mm * math.sqrt(2.0)
        inscribed_r = half
        circum_r = half * math.sqrt(2.0)
    elif shape == "rectangle":
        hw = width_mm / 2.0
        hh = height_mm / 2.0
        outer = box(-hw, -hh, hw, hh)
        across_flats = min(width_mm, height_mm)
        across_corners = math.hypot(width_mm, height_mm)
        inscribed_r = min(hw, hh)
        circum_r = math.hypot(hw, hh)
    elif shape == "hexagon":
        # Regular hexagon: width_mm is the outer horizontal extent.
        if polygon_orientation == "point_top":
            # Point-top: flat sides left/right => width = across_flats = sqrt(3) * R
            inscribed_r = width_mm / 2.0
            circum_r = inscribed_r / math.cos(math.pi / 6.0)
            start_angle = math.pi / 2.0
        else:
            # Flat-top: vertices left/right => width = across_corners = 2 * R
            circum_r = width_mm / 2.0
            inscribed_r = circum_r * math.cos(math.pi / 6.0)
            start_angle = 0.0
        outer = _regular_polygon(6, circum_r, start_angle)
        across_flats = 2.0 * inscribed_r
        across_corners = 2.0 * circum_r
    elif shape == "octagon":
        # Regular octagon: width_mm is across flats for flat-top, across corners for point-top
        if polygon_orientation == "point_top":
            circum_r = width_mm / 2.0
            inscribed_r = circum_r * math.cos(math.pi / 8.0)
            start_angle = 0.0
        else:
            inscribed_r = width_mm / 2.0
            circum_r = inscribed_r / math.cos(math.pi / 8.0)
            start_angle = math.pi / 8.0
        outer = _regular_polygon(8, circum_r, start_angle)
        across_flats = 2.0 * inscribed_r
        across_corners = 2.0 * circum_r
    else:  # pragma: no cover
        raise ValueError(f"Unhandled shape {shape}")

    join_style = "round" if shape == "circle" else "mitre"
    inner = outer.buffer(-frame_width_mm, join_style=join_style, mitre_limit=5.0, quad_segs=circle_quad_segs)
    if inner.is_empty or not isinstance(inner, Polygon):
        raise ValueError("Frame width leaves no interior region.")

    frame_parts: list[Any] = [outer.difference(inner)]

    # Additional nested frame bands
    current_inner = inner
    if frame_band_count > 1 or frame_treatment == "nested":
        bands = max(frame_band_count, 2 if frame_treatment == "nested" else 1)
        band_w = max(frame_width_mm * 0.65, 2.2)
        for b in range(1, bands):
            gap_poly = current_inner.buffer(-frame_spacing_mm, join_style=join_style, mitre_limit=5.0)
            if gap_poly.is_empty:
                break
            next_inner = gap_poly.buffer(-band_w, join_style=join_style, mitre_limit=5.0)
            if next_inner.is_empty:
                break
            frame_parts.append(gap_poly.difference(next_inner))
            current_inner = next_inner

    # Internally scalloped frame treatment (keeps exact outer boundary unchanged)
    if frame_treatment == "internally_scalloped":
        perim = inner.exterior
        n_scallops = 24 if shape in ("circle", "octagon") else 16
        scallop_r = max(frame_width_mm * 0.55, 2.5)
        scallops = []
        for i in range(n_scallops):
            pt = perim.interpolate(i / n_scallops, normalized=True)
            scallops.append(pt.buffer(scallop_r, quad_segs=16))
        scallop_union = shapely.union_all(scallops).intersection(outer)
        frame_parts.append(scallop_union)

    # Corner ornament brackets (kept strictly inside outer boundary)
    if frame_treatment == "corner_ornament" and shape in ("square", "rectangle", "hexagon", "octagon"):
        coords = list(outer.exterior.coords)[:-1]
        corner_r = min(inscribed_r * 0.16, frame_width_mm * 3.0)
        for vx, vy in coords:
            c_ring = Point(vx, vy).buffer(corner_r, quad_segs=24).difference(
                Point(vx, vy).buffer(max(corner_r - frame_width_mm * 0.7, 1.5), quad_segs=24)
            )
            frame_parts.append(c_ring.intersection(outer))

    frame_solid = shapely.union_all(frame_parts).intersection(outer)
    if frame_solid.geom_type == "MultiPolygon":
        frame_solid = max(frame_solid.geoms, key=lambda g: g.area)

    bounds = outer.bounds
    return EnvelopeResult(
        shape=shape,
        outer_polygon=outer,
        inner_polygon=current_inner,
        frame_solid=frame_solid,
        is_exact_circle=is_exact_circle,
        outer_radius_mm=outer_radius,
        width_mm=bounds[2] - bounds[0],
        height_mm=bounds[3] - bounds[1],
        bounding_box_mm=bounds,
        across_flats_mm=across_flats,
        across_corners_mm=across_corners,
        inscribed_radius_mm=inscribed_r,
        circumscribed_radius_mm=circum_r,
        polygon_orientation=polygon_orientation,
    )


def compatible_symmetry_orders(shape: str) -> list[int]:
    """Return rotational orders compatible with exact whole-panel symmetry."""
    if shape == "circle":
        return list(range(1, 73))
    if shape == "square":
        return [1, 2, 4, 8, 12, 16, 20, 24, 32, 36, 48, 64, 72]
    if shape == "rectangle":
        return [1, 2, 4]
    if shape == "hexagon":
        return [1, 2, 3, 6, 12, 18, 24, 36, 48, 72]
    if shape == "octagon":
        return [1, 2, 4, 8, 16, 24, 32, 48, 64, 72]
    return [1]
