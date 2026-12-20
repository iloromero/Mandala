"""Construction that repeats a motif taken from an uploaded design.

The recipe carries one sector per zone of the motif in `algorithm_coefficients["uploaded"]`:

    order      repeats of the main zone (1 = the motif does not repeat)
    aspect     panel height / width at upload time
    evened     true when an uneven design was rebuilt from one mirrored sector
    rib        typical rib width, as a fraction of half the panel width
    frame      width of the solid frame in the picture, in the same unit as rib (left out when it had none)
    weave      {order, lines}: where a band passes over another; each line is x0, y0, x1, y1
    zones      list of {order, start, to, polygons} from the centre outwards; a zone is bounded by plain rings, `to` is
               its outer radius as a fraction of half the panel width. Motifs with `to` get evenly spread bridges
    polygons   list of polygons; each is a list of rings (outline first, then openings); each ring is a flat
               list x0, y0, x1, y1, ... in units of half the panel width times 1e-5

The usual controls keep working: panel size scales the motif, `layout.ring_material_width_mm` makes every rib
thicker or thinner, and `symmetry.order` fits another number of repeats around the centre (other zones change in
proportion).
"""

from __future__ import annotations

import math
from typing import Any

import numpy as np
import shapely
from shapely.affinity import rotate
from shapely.geometry import Polygon

from mandala_core.constructions.base import (
    ConstructionContext,
    ConstructionOutput,
    ConstructionSpec,
    register_construction,
    safe_union,
)
from mandala_core.weave import CrossingPainter

UPLOADED_ID = "uploaded_motif"
UNITS = 1e5
MAX_POINTS = 40_000
MAX_ZONE_REPEATS = 144
MAX_COORDINATE = 3 * UNITS


def _zones(data: dict[str, Any]) -> list[dict[str, Any]]:
    """Zones of a motif; the first recipes held a single sector without a zone list."""
    return data.get("zones") or [{"order": data["order"], "start": data.get("start", 0.0), "polygons": data["polygons"]}]


def check_uploaded_motif(data: Any) -> str | None:
    """Return what is wrong with the stored motif, or None when it can be drawn."""
    if not isinstance(data, dict) or not (data.get("zones") or data.get("polygons")):
        return "This construction repeats a motif from an uploaded design. Use Upload Design to create one."
    try:
        order, aspect, rib = int(data["order"]), float(data["aspect"]), float(data["rib"])
        if not (1 <= order <= 72 and 0.02 < aspect < 50 and 0 < rib < 1):
            return "The uploaded motif has values outside their limits."
        points = 0
        for zone in _zones(data):
            if not 0 <= float(zone.get("to", 1.0)) < 100:
                return "The uploaded motif has values outside their limits."
            if not (1 <= int(zone["order"]) <= MAX_ZONE_REPEATS and abs(float(zone["start"])) < 100 and zone["polygons"]):
                return "The uploaded motif has values outside their limits."
            for ring in (r for polygon in zone["polygons"] for r in polygon):
                points += len(ring) // 2
                if len(ring) < 6 or len(ring) % 2 or points > MAX_POINTS:
                    return "The uploaded motif is damaged or too detailed."
                values = np.asarray(ring, dtype=np.float64)
                if values.ndim != 1 or not np.isfinite(values).all() or np.abs(values).max() > MAX_COORDINATE:
                    return "The uploaded motif is damaged."
        if not 0 <= float(data.get("frame", 0.0)) < 1:
            return "The uploaded motif has values outside their limits."
        if weave := data.get("weave"):
            if not 1 <= int(weave["order"]) <= 72 or len(weave["lines"]) > 4000:
                return "The uploaded motif has values outside their limits."
            values = np.asarray(weave["lines"], dtype=np.float64)
            if values.ndim != 2 or values.shape[1] != 4 or not np.isfinite(values).all() or np.abs(values).max() > MAX_COORDINATE:
                return "The uploaded motif is damaged."
    except (KeyError, TypeError, ValueError, OverflowError, AttributeError):
        return "The uploaded motif is damaged."
    return None


def _areas(geom: Any) -> Any:
    """Make a geometry valid and keep only its areas; repairs can leave stray lines and points behind."""
    parts = shapely.get_parts(shapely.make_valid(geom)).tolist()
    flat = [g for part in parts for g in shapely.get_parts(part)]
    return safe_union([g for g in flat if g.geom_type == "Polygon"])


def _resized(geom: Any, by: float) -> Any:
    """Grow or shrink every edge. Nearly straight points are dropped first; shrinking can fail on them.

    Shrinking keeps the corners of the openings sharp; rounding them would pinch the bands at their crossings.
    """
    if by < 0:
        return geom.simplify(0.01).buffer(by, join_style="mitre", mitre_limit=4.0)
    return geom.simplify(0.01).buffer(by, join_style="round", quad_segs=6)


def _draw_zone(zone: dict[str, Any], scale: float, ratio: float) -> Any:
    """Draw one zone with its number of repeats multiplied by `ratio`."""
    base_order = int(zone["order"])
    order = max(1, round(base_order * ratio)) if base_order > 1 else 1
    parts = []
    for polygon in zone["polygons"]:
        outline, *openings = [np.reshape(ring, (-1, 2)) * scale for ring in polygon]
        parts.append(_areas(Polygon(outline, openings)))
    sector = safe_union(parts)
    if order != base_order:
        # Fit the sector into its new angle; long edges are split first so they bend instead of cutting corners
        start, squeeze = float(zone["start"]), base_order / order
        margin = math.pi / base_order  # the sector reaches slightly past its start

        def bend(xy: np.ndarray) -> np.ndarray:
            radius, angle = np.hypot(xy[:, 0], xy[:, 1]), np.arctan2(xy[:, 1], xy[:, 0])
            turned = start + (np.mod(angle - start + margin, 2 * math.pi) - margin) * squeeze
            return np.column_stack([radius * np.cos(turned), radius * np.sin(turned)])

        sector = _areas(shapely.transform(shapely.segmentize(sector, 1.0), bend))
    return safe_union([rotate(sector, 360.0 * k / order, origin=(0.0, 0.0)) for k in range(order)])


def _draw_crossings(data: dict[str, Any], scale: float, ratio: float, band: float, solid: Any) -> list[list[tuple[float, float]]]:
    """Draw the over/under lines on the finished bands."""
    weave = data.get("weave")
    if not weave:
        return []
    order = int(weave["order"]) * ratio
    if abs(order - round(order)) > 1e-6:
        return []  # over and under cannot alternate evenly with this number of repeats
    order = round(order)
    start = float(_zones(data)[0]["start"])
    painter = CrossingPainter(solid, band)
    placed = []
    for flat in weave["lines"]:
        ends = np.reshape(np.asarray(flat, dtype=np.float64), (2, 2)) * scale
        if ratio != 1.0:
            radius, angle = np.hypot(*ends.T), np.unwrap(np.arctan2(ends[:, 1], ends[:, 0]))
            turned = start + (angle - start) / ratio
            ends = np.column_stack([radius * np.cos(turned), radius * np.sin(turned)])
        for k in range(order):
            c, s = math.cos(2 * math.pi * k / order), math.sin(2 * math.pi * k / order)
            line = painter.draw(ends @ np.array([[c, s], [-s, c]]))
            if line:
                placed.append(line)
    return placed


def gen_uploaded_motif(ctx: ConstructionContext) -> ConstructionOutput:
    data = ctx.coefficients.get("uploaded")
    problem = check_uploaded_motif(data)
    if problem:
        raise ValueError(problem)
    p = ctx.params
    half = float(p["global.width_mm"]) / 2
    if p["global.base_shape"] == "rectangle":
        half = min(half, float(p["global.height_mm"]) / 2 / float(data["aspect"]))
    scale = half / UNITS

    base_order = int(data["order"])
    ratio = max(1, int(p["symmetry.order"])) / base_order if base_order > 1 else 1.0
    solid = safe_union([_draw_zone(zone, scale, ratio) for zone in _zones(data)])

    natural = float(data["rib"]) * half
    if data.get("evened"):
        # Mirrored halves can meet at a very shallow angle; take off the splinters that leaves
        solid = _resized(_resized(_resized(solid, -0.1 * natural), 0.2 * natural), -0.1 * natural)
    if data.get("weave"):
        solid = _areas(CrossingPainter(solid, natural).sharpened(solid))
    change = max((float(p["layout.ring_material_width_mm"]) - natural) / 2, -0.25 * natural)
    if abs(change) > 0.02:
        solid = _resized(solid, change)
    solid = _areas(solid)
    return ConstructionOutput(solid=solid, weave_lines=_draw_crossings(data, scale, ratio, natural + 2 * change, solid), effective_depth=1)


def register_uploaded_motif() -> None:
    register_construction(
        ConstructionSpec(
            id=UPLOADED_ID,
            name="Uploaded Motif",
            group="uploaded",
            tier="extended",
            equation_ref="One sector measured from an uploaded design, repeated around the centre.",
            expected_symmetry="as uploaded",
            roles=("primary_layout",),
            complexity_weight=1.0,
            stopping_rule="Fixed: one sector per repeat.",
            generator=gen_uploaded_motif,
        )
    )
