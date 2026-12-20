"""Manufacturing validation, spatial-indexed clearance checks, auto-bridging, kerf compensation,
topology-preserving simplification, and calibration coupon generation.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any

import numpy as np
import shapely
from shapely.geometry import LineString, MultiPolygon, Point, Polygon, box
from shapely.ops import nearest_points
from shapely.strtree import STRtree

from mandala_core.manifest import CUT_DENSITY_WINDOW_MM
from mandala_core.primitives import ContourPath, extract_canonical_contours, set_precision_clean


@dataclass
class ValidationFinding:
    """Structured manufacturing or geometric finding with exact location for click-to-zoom."""

    code: str
    severity: str  # "hard_error" | "warning" | "info"
    category: str  # "geometry" | "connectivity" | "clearance" | "density" | "calibration"
    message: str
    measured_value: float | None = None
    required_value: float | None = None
    units: str = "mm"
    is_estimate: bool = False
    location_mm: tuple[float, float] | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "code": self.code,
            "severity": self.severity,
            "category": self.category,
            "message": self.message,
            "measured_value": round(self.measured_value, 4) if self.measured_value is not None else None,
            "required_value": round(self.required_value, 4) if self.required_value is not None else None,
            "units": self.units,
            "is_estimate": self.is_estimate,
            "location_mm": [round(self.location_mm[0], 3), round(self.location_mm[1], 3)]
            if self.location_mm
            else None,
        }


@dataclass
class ValidationReport:
    """Complete manufacturing and geometry validation report."""

    status: str  # "valid" | "warnings" | "blocked"
    export_allowed: bool
    hard_error_count: int
    warning_count: int
    piece_count: int
    opening_count: int
    retained_area_mm2: float
    envelope_area_mm2: float
    waste_ratio: float
    total_cut_length_mm: float
    pierce_count: int
    narrowest_bridge_mm: float | None
    narrowest_bridge_is_estimate: bool
    narrowest_opening_mm: float | None
    max_local_cut_density_mm_per_cm2: float
    kerf_calibrated: bool
    kerf_compensation: str
    target_dimensions_mm: tuple[float, float]
    toolpath_dimensions_mm: tuple[float, float]
    estimated_as_cut_dimensions_mm: tuple[float, float]
    findings: list[ValidationFinding] = field(default_factory=list)
    estimated_cut_time_s: float | None = None
    estimated_cost: float | None = None
    cost_formula: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "status": self.status,
            "export_allowed": self.export_allowed,
            "hard_error_count": self.hard_error_count,
            "warning_count": self.warning_count,
            "piece_count": self.piece_count,
            "opening_count": self.opening_count,
            "retained_area_mm2": round(self.retained_area_mm2, 3),
            "envelope_area_mm2": round(self.envelope_area_mm2, 3),
            "waste_ratio": round(self.waste_ratio, 4),
            "total_cut_length_mm": round(self.total_cut_length_mm, 3),
            "pierce_count": self.pierce_count,
            "narrowest_bridge_mm": round(self.narrowest_bridge_mm, 3)
            if self.narrowest_bridge_mm is not None
            else None,
            "narrowest_bridge_is_estimate": self.narrowest_bridge_is_estimate,
            "narrowest_opening_mm": round(self.narrowest_opening_mm, 3)
            if self.narrowest_opening_mm is not None
            else None,
            "max_local_cut_density_mm_per_cm2": round(self.max_local_cut_density_mm_per_cm2, 3),
            "kerf_calibrated": self.kerf_calibrated,
            "kerf_compensation": self.kerf_compensation,
            "target_dimensions_mm": [round(self.target_dimensions_mm[0], 4), round(self.target_dimensions_mm[1], 4)],
            "toolpath_dimensions_mm": [round(self.toolpath_dimensions_mm[0], 4), round(self.toolpath_dimensions_mm[1], 4)],
            "estimated_as_cut_dimensions_mm": [
                round(self.estimated_as_cut_dimensions_mm[0], 4),
                round(self.estimated_as_cut_dimensions_mm[1], 4),
            ],
            "findings": [f.to_dict() for f in self.findings],
            "estimated_cut_time_s": round(self.estimated_cut_time_s, 2) if self.estimated_cut_time_s is not None else None,
            "estimated_cost": round(self.estimated_cost, 2) if self.estimated_cost is not None else None,
            "cost_formula": self.cost_formula,
        }


def _estimate_narrowest_web(
    geom: Polygon | MultiPolygon,
    min_bridge_mm: float,
) -> tuple[float | None, bool, tuple[float, float] | None]:
    """Measure narrowest retained web via binary-search erosion + spatial segment clearance.

    Erosion alone cannot certify minimum width, so we combine binary-search erosion
    for global connectivity collapse with STRtree opposing-edge clearance on sampled holes.
    """
    if geom.is_empty:
        return None, True, None

    # 1. Binary search erosion threshold where geometry splits or loses major components
    polys = [geom] if isinstance(geom, Polygon) else list(geom.geoms)
    base_count = len(polys)
    lo, hi = 0.1, max(min_bridge_mm * 3.0, 12.0)
    worst_loc: tuple[float, float] | None = None

    for _ in range(9):
        mid = 0.5 * (lo + hi)
        eroded = geom.buffer(-mid / 2.0, quad_segs=6)
        if eroded.is_empty:
            hi = mid
            continue
        eroded_polys = [eroded] if isinstance(eroded, Polygon) else list(eroded.geoms)
        # If erosion breaks a connected piece into more pieces, web is thinner than mid
        if len(eroded_polys) > base_count:
            hi = mid
            if len(eroded_polys) >= 2:
                p1, p2 = nearest_points(eroded_polys[0], eroded_polys[1])
                worst_loc = (0.5 * (p1.x + p2.x), 0.5 * (p1.y + p2.y))
        else:
            lo = mid

    # 2. Direct spatial-index hole-to-hole and hole-to-exterior clearance check
    min_dist = hi
    is_estimate = True
    hole_polys = []
    for p in polys:
        for interior in p.interiors:
            hp = Polygon(interior)
            if hp.area > 0.5:
                hole_polys.append(hp)

    if len(hole_polys) >= 2:
        tree = STRtree(hole_polys)
        search_r = max(min_bridge_mm * 1.8, 4.0)
        for i, hp in enumerate(hole_polys[:300]):  # bounded for interactive speed
            candidates = tree.query(hp.buffer(search_r))
            for j in candidates:
                if j <= i:
                    continue
                d = float(hp.distance(hole_polys[j]))
                if 1e-4 < d < min_dist:
                    min_dist = d
                    is_estimate = False
                    p1, p2 = nearest_points(hp, hole_polys[j])
                    worst_loc = (0.5 * (p1.x + p2.x), 0.5 * (p1.y + p2.y))

    return min_dist, is_estimate, worst_loc


def _measure_narrowest_opening(
    geom: Polygon | MultiPolygon,
) -> tuple[float | None, tuple[float, float] | None]:
    """Measure narrowest interior opening width using inscribed-circle approximation (2 * max distance)."""
    polys = [geom] if isinstance(geom, Polygon) else list(geom.geoms)
    narrowest: float | None = None
    loc: tuple[float, float] | None = None
    for p in polys:
        for interior in p.interiors:
            hp = Polygon(interior)
            if hp.area <= 1e-5:
                continue
            # Estimate opening width via area / (0.5 * perimeter) and bounding box min dim
            minx, miny, maxx, maxy = hp.bounds
            bbox_min = min(maxx - minx, maxy - miny)
            hydraulic_w = 4.0 * hp.area / max(hp.length, 1e-6)
            est_w = min(bbox_min, hydraulic_w)
            if narrowest is None or est_w < narrowest:
                narrowest = est_w
                c = hp.representative_point()
                loc = (float(c.x), float(c.y))
    return narrowest, loc


def _compute_local_cut_density(
    contours: list[ContourPath],
    bounds: tuple[float, float, float, float],
    window_mm: float = CUT_DENSITY_WINDOW_MM,
) -> tuple[float, tuple[float, float] | None]:
    """Compute max cut path length per 10x10 mm (1 cm^2) grid cell.

    Long straight edges (such as a 304.8 mm outer frame side) are subdivided into
    <= 2.5 mm chunks so each 1 cm^2 cell only accumulates the path inside that cell.
    """
    if not contours:
        return 0.0, None
    minx, miny, maxx, maxy = bounds
    cell_lengths: dict[tuple[int, int], float] = {}
    max_chunk = window_mm * 0.25
    for c in contours:
        pts = c.points
        n = len(pts)
        for i in range(n):
            x1, y1 = pts[i]
            x2, y2 = pts[(i + 1) % n]
            seg_len = math.hypot(x2 - x1, y2 - y1)
            if seg_len <= 1e-9:
                continue
            steps = max(1, int(math.ceil(seg_len / max_chunk)))
            sub_len = seg_len / steps
            dx = (x2 - x1) / steps
            dy = (y2 - y1) / steps
            for s in range(steps):
                mx = x1 + (s + 0.5) * dx
                my = y1 + (s + 0.5) * dy
                gx = int(math.floor((mx - minx) / window_mm))
                gy = int(math.floor((my - miny) / window_mm))
                cell_lengths[(gx, gy)] = cell_lengths.get((gx, gy), 0.0) + sub_len

    if not cell_lengths:
        return 0.0, None
    best_cell, max_len = max(cell_lengths.items(), key=lambda kv: kv[1])
    loc = (
        minx + (best_cell[0] + 0.5) * window_mm,
        miny + (best_cell[1] + 0.5) * window_mm,
    )
    area_cm2 = (window_mm / 10.0) ** 2
    return max_len / area_cm2, loc


def apply_kerf_compensation(
    geom: Polygon | MultiPolygon,
    kerf_mm: float,
    mode: str,
) -> Polygon | MultiPolygon:
    """Apply internal kerf compensation (+kerf/2 toward waste) using nesting parity.

    - Exterior expands outward by +k/2 (buffer(+k/2)).
    - Interior holes shrink inward by k/2 (automatically handled by Polygon.buffer(+k/2)!).
    - Never applied when mode is 'off' or 'external_cam'.
    """
    if mode != "internal_engine" or kerf_mm <= 0.0 or geom.is_empty:
        return geom
    compensated = geom.buffer(kerf_mm / 2.0, join_style="round", quad_segs=16)
    return set_precision_clean(compensated)


def simplify_topology_preserving(
    geom: Polygon | MultiPolygon,
    chord_mm: float,
) -> Polygon | MultiPolygon:
    """Simplify geometry while preserving topology and verifying validity."""
    if geom.is_empty or chord_mm <= 0.0:
        return geom
    simplified = geom.simplify(chord_mm, preserve_topology=True)
    simplified = set_precision_clean(simplified)
    if simplified.is_empty or not simplified.is_valid:
        return geom
    return simplified


BRIDGE_TILT_DEG = {"radial": 0.0, "diagonal": 45.0, "tangential": 90.0}


def bridge_line(part: Any, target: Any, orientation: str, starts: Any = None) -> LineString:
    """Line from a loose part to `target` in the wanted direction, or the shortest one when that way is blocked or too long.

    Directions are measured from the line that leads outwards from the centre of the panel. `starts` limits where it may begin.
    """
    shortest = shapely.shortest_line(part, target)
    tilt = BRIDGE_TILT_DEG.get(orientation)
    if tilt is None or shortest.length < 1e-6:
        return shortest
    if starts is None:
        edge = part.exterior
        starts = shapely.line_interpolate_point(edge, np.arange(36) / 36.0, normalized=True)
    xy = shapely.get_coordinates(starts)
    longest = 4.0 * shortest.length + 15.0
    angle = np.arctan2(xy[:, 1], xy[:, 0]) + math.radians(tilt)
    way = longest * np.column_stack([np.cos(angle), np.sin(angle)])
    origin = np.concatenate([xy, xy])
    rays = shapely.linestrings(np.stack([origin, np.concatenate([xy + way, xy - way])], axis=1))
    reached = shapely.intersection(rays, target)
    lines = shapely.shortest_line(shapely.points(origin), reached)
    through = shapely.length(shapely.intersection(lines, part))  # a line through the part itself starts on the wrong side
    usable = [line for line, inside in zip(lines, through) if line is not None and not line.is_empty and inside < 0.05]
    return min(usable, key=lambda line: line.length, default=shortest)


def far_side_line(part: Any, target: Any, orientation: str, first: tuple[float, float]) -> LineString | None:
    """Line in the wanted direction from the side of a part that lies opposite its first bridge, or None for the usual choice."""
    if orientation not in BRIDGE_TILT_DEG:
        return None
    centre = part.centroid
    edge = shapely.line_interpolate_point(part.exterior, np.arange(36) / 36.0, normalized=True)
    xy = shapely.get_coordinates(edge) - (centre.x, centre.y)
    away = (xy * (np.asarray(first) - (centre.x, centre.y))).sum(axis=1) < 0.0
    line = bridge_line(part, target, orientation, starts=edge[away])
    (x, y), start = first, line.coords[0]
    opposite = (start[0] - centre.x) * (x - centre.x) + (start[1] - centre.y) * (y - centre.y) < 0.0
    return line if opposite else None


def auto_bridge_islands(
    geom: Polygon | MultiPolygon,
    bridge_width_mm: float,
    required_connections: int = 1,
    orientation: str = "symmetry_aware",
    symmetry_order: int = 8,
    envelope_outer: Polygon | None = None,
) -> tuple[Polygon | MultiPolygon, list[dict[str, Any]]]:
    """Connect disconnected islands to the main body with positive-overlap structural bridges."""
    if isinstance(geom, Polygon) or geom.is_empty:
        return geom, []

    components = sorted(
        [g for g in geom.geoms if isinstance(g, Polygon) and g.area > 0.5],
        key=lambda g: g.area,
        reverse=True,
    )
    if len(components) <= 1:
        return components[0] if components else Polygon(), []

    main_body = components[0]
    bridges_added: list[dict[str, Any]] = []
    bridge_geoms: list[Polygon] = []

    for island in components[1:]:
        line = bridge_line(island, main_body, orientation)
        p_island, p_main = Point(line.coords[0]), Point(line.coords[-1])
        dx = p_main.x - p_island.x
        dy = p_main.y - p_island.y
        dist = math.hypot(dx, dy)
        if dist < 1e-6:
            continue
        ux, uy = dx / dist, dy / dist
        overlap = max(bridge_width_mm * 0.45, 0.8)
        start = (p_island.x - ux * overlap, p_island.y - uy * overlap)
        end = (p_main.x + ux * overlap, p_main.y + uy * overlap)
        b_geom = LineString([start, end]).buffer(bridge_width_mm / 2.0, cap_style="flat", quad_segs=6)
        if envelope_outer is not None:
            b_geom = b_geom.intersection(envelope_outer)
        bridge_geoms.append(b_geom)
        bridges_added.append(
            {
                "start_mm": [round(p_island.x, 3), round(p_island.y, 3)],
                "end_mm": [round(p_main.x, 3), round(p_main.y, 3)],
                "width_mm": round(bridge_width_mm, 3),
                "length_mm": round(dist, 3),
                "orientation": orientation,
            }
        )
        # Optional second connection for large islands
        if required_connections >= 2 and island.area > 25.0:
            c = island.centroid
            opp_pt = Point(2.0 * c.x - p_island.x, 2.0 * c.y - p_island.y)
            _, p_main2 = nearest_points(opp_pt, main_body)
            p_isl2, _ = nearest_points(island, p_main2)
            far = far_side_line(island, main_body, orientation, (p_island.x, p_island.y))
            if far is not None:
                p_isl2, p_main2 = Point(far.coords[0]), Point(far.coords[-1])
            dx2, dy2 = p_main2.x - p_isl2.x, p_main2.y - p_isl2.y
            d2 = math.hypot(dx2, dy2)
            if d2 > 1e-6 and math.hypot(p_isl2.x - p_island.x, p_isl2.y - p_island.y) > bridge_width_mm:
                ux2, uy2 = dx2 / d2, dy2 / d2
                b2 = LineString(
                    [(p_isl2.x - ux2 * overlap, p_isl2.y - uy2 * overlap), (p_main2.x + ux2 * overlap, p_main2.y + uy2 * overlap)]
                ).buffer(bridge_width_mm / 2.0, cap_style="flat", quad_segs=6)
                if envelope_outer is not None:
                    b2 = b2.intersection(envelope_outer)
                bridge_geoms.append(b2)
                bridges_added.append(
                    {
                        "start_mm": [round(p_isl2.x, 3), round(p_isl2.y, 3)],
                        "end_mm": [round(p_main2.x, 3), round(p_main2.y, 3)],
                        "width_mm": round(bridge_width_mm, 3),
                        "length_mm": round(d2, 3),
                        "orientation": orientation,
                    }
                )

    merged = set_precision_clean(shapely.union_all([geom, *bridge_geoms]))
    return merged, bridges_added


def only_corners_filled(before: Any, after: Any, radius_mm: float) -> bool:
    """Check a rounding step. On intricate drawings, growing and shrinking a shape can lose a part or fill an opening."""
    if before.difference(after).area > 0.5:
        return False
    return shapely.difference(after, before).buffer(-1.5 * radius_mm, quad_segs=2).area < 0.01


def round_junctions_singly(geom: Polygon | MultiPolygon, radius_mm: float) -> Polygon | MultiPolygon:
    """Fill the sharp corners of each opening by itself. Slower than rounding everything at once, but it cannot lose parts."""
    parts = []
    for part in shapely.get_parts(geom):
        openings = []
        for ring in part.interiors:
            hole = Polygon(ring)
            soft = hole.buffer(-radius_mm, quad_segs=6).buffer(radius_mm, quad_segs=6).intersection(hole)
            openings += [Polygon(g.exterior) for g in shapely.get_parts(soft) if g.geom_type == "Polygon"]
        parts.append(Polygon(part.exterior, [g.exterior for g in openings]))
    return MultiPolygon(parts)


def round_openings(geom: Polygon | MultiPolygon, radius_mm: float, checked: bool = False) -> Polygon | MultiPolygon:
    """Give the corners of every opening at least this radius. A small opening gets the largest radius that fits."""

    def rounded(ring: Any) -> Any:
        hole = Polygon(ring)
        radius = min(radius_mm, 0.45 * 4.0 * hole.area / max(hole.length, 1e-9))
        while radius > 0.1:
            soft = hole.buffer(-radius, join_style="mitre").buffer(radius, quad_segs=12)
            if soft.area > 0.8 * hole.area:
                return soft.intersection(hole)
            radius *= 0.7
        return hole

    parts = [
        Polygon(part.exterior).difference(shapely.union_all([rounded(ring) for ring in part.interiors]))
        for part in shapely.get_parts(geom)
        if part.geom_type == "Polygon"
    ]
    result = set_precision_clean(shapely.union_all(parts)) if parts else geom
    if not checked or only_corners_filled(geom, result, radius_mm):
        return result
    single = []
    for part in shapely.get_parts(geom):
        soft = [g for ring in part.interiors for g in shapely.get_parts(rounded(ring)) if g.geom_type == "Polygon"]
        single.append(Polygon(part.exterior, [g.exterior for g in soft]))
    return set_precision_clean(MultiPolygon(single))


def merge_short_segments(geom: Polygon | MultiPolygon, shortest_mm: float) -> Polygon | MultiPolygon:
    """Drop points until no edge is shorter than this. Corners are kept in favour of points along a curve."""
    if shortest_mm <= 0.0 or geom.is_empty:
        return geom

    def merged(ring: Any) -> list[tuple[float, float]]:
        p = shapely.get_coordinates(ring)[:-1]
        limit = min(shortest_mm, ring.length / 12.0)  # a small round hole stays round
        a, b = p - np.roll(p, 1, axis=0), np.roll(p, -1, axis=0) - p
        turn = np.abs(np.arctan2(a[:, 0] * b[:, 1] - a[:, 1] * b[:, 0], (a * b).sum(axis=1)))
        order = np.roll(np.arange(len(p)), -int(turn.argmax()))

        def gap(i: int, j: int) -> float:
            return math.hypot(*(p[i] - p[j]))

        kept = [int(order[0])]
        for i in order[1:].tolist():
            if gap(i, kept[-1]) >= limit:
                kept.append(i)
            elif len(kept) > 1 and turn[i] > turn[kept[-1]] and gap(i, kept[-2]) >= limit:
                kept[-1] = i
        while len(kept) > 3 and gap(kept[-1], kept[0]) < limit:
            kept.pop()
        return [tuple(p[i]) for i in kept] if len(kept) >= 3 else list(ring.coords)

    parts = []
    for part in shapely.get_parts(geom):
        new = Polygon(merged(part.exterior), [merged(ring) for ring in part.interiors])
        parts.append(new if new.is_valid else part)
    return set_precision_clean(shapely.union_all(parts))


def finish_outlines(geom: Polygon | MultiPolygon, params: dict[str, Any], checked: bool = False) -> Polygon | MultiPolygon:
    """Round the openings to the laser's minimum radius, unless junction rounding has done more than that already."""
    radius = float(params["mfg.min_internal_radius_mm"])
    if radius > float(params["interconnect.junction_rounding_mm"]) and not geom.is_empty:
        return round_openings(geom, radius, checked)
    return geom


def validate_manufacturing(
    retained_geom: Polygon | MultiPolygon,
    envelope_outer: Polygon,
    params: dict[str, Any],
    material_profile: dict[str, Any] | None = None,
    exact_outer_circle: tuple[float, float, float] | None = None,
    framed: bool = True,
) -> tuple[ValidationReport, list[ContourPath]]:
    """Run full geometric and fabrication validation suite on retained material."""
    findings: list[ValidationFinding] = []
    material_profile = material_profile or {}

    if retained_geom.is_empty:
        findings.append(
            ValidationFinding(
                code="EMPTY_GEOMETRY",
                severity="hard_error",
                category="geometry",
                message="Retained material geometry is empty; nothing to cut.",
            )
        )

    if not retained_geom.is_valid:
        findings.append(
            ValidationFinding(
                code="INVALID_GEOMETRY",
                severity="hard_error",
                category="geometry",
                message="Retained material contains invalid rings or self-intersections.",
            )
        )

    # Border violation check
    if not retained_geom.is_empty:
        # Compensated cut lines lie half a kerf outside the finished edge on purpose
        offset = float(params.get("mfg.kerf_mm", 0.0)) / 2.0 if params.get("mfg.kerf_compensation") == "internal_engine" else 0.0
        overflow = retained_geom.difference(envelope_outer.buffer(0.05 + offset))
        if not overflow.is_empty and overflow.area > 0.1:
            pt = overflow.representative_point()
            findings.append(
                ValidationFinding(
                    code="BORDER_VIOLATION",
                    severity="hard_error",
                    category="geometry",
                    message="Geometry exceeds the permitted outer panel envelope.",
                    measured_value=float(overflow.area),
                    required_value=0.0,
                    units="mm2",
                    location_mm=(float(pt.x), float(pt.y)),
                )
            )

    contours = extract_canonical_contours(retained_geom, exact_outer_circle=exact_outer_circle)
    polys = (
        [retained_geom]
        if isinstance(retained_geom, Polygon) and not retained_geom.is_empty
        else [g for g in getattr(retained_geom, "geoms", []) if isinstance(g, Polygon) and g.area > 1e-5]
    )
    piece_count = len(polys)
    opening_count = sum(1 for c in contours if not c.is_exterior)
    total_cut_length = sum(c.perimeter_mm for c in contours)
    pierce_count = len(contours)

    # Connectivity check
    if params.get("mfg.connectivity", "single_piece") == "single_piece" and piece_count > 1:
        island = min(polys, key=lambda p: p.area)
        pt = island.representative_point()
        findings.append(
            ValidationFinding(
                code="DISCONNECTED_ISLANDS",
                severity="hard_error",
                category="connectivity",
                message=f"Single-piece requirement violated: found {piece_count} disconnected pieces ({piece_count - 1} island(s)).",
                measured_value=float(piece_count),
                required_value=1.0,
                units="pieces",
                location_mm=(float(pt.x), float(pt.y)),
            )
        )

    # Narrowest bridge check
    min_bridge_req = float(params.get("mfg.min_bridge_width_mm", 2.0))
    narrow_bridge, bridge_is_est, bridge_loc = _estimate_narrowest_web(retained_geom, min_bridge_req)
    if narrow_bridge is not None and narrow_bridge < min_bridge_req:
        findings.append(
            ValidationFinding(
                code="THIN_WEB",
                severity="warning",
                category="clearance",
                message=(
                    f"{'Estimated' if bridge_is_est else 'Measured'} narrowest web ({narrow_bridge:.2f} mm) "
                    f"is below target minimum ({min_bridge_req:.2f} mm)."
                ),
                measured_value=narrow_bridge,
                required_value=min_bridge_req,
                units="mm",
                is_estimate=bridge_is_est,
                location_mm=bridge_loc,
            )
        )

    # Thick stock needs wider webs than the limit for usual sheets
    web_for_stock = 0.5 * float(params.get("mfg.stock_thickness_mm", 3.175))
    if web_for_stock > min_bridge_req and (narrow_bridge is None or narrow_bridge >= min_bridge_req):
        web, estimated, where = _estimate_narrowest_web(retained_geom, web_for_stock)
        if web is not None and web < web_for_stock:
            findings.append(
                ValidationFinding(
                    code="THIN_FOR_STOCK",
                    severity="warning",
                    category="clearance",
                    message=(
                        f"Narrowest web ({web:.2f} mm) is less than half the sheet thickness ({web_for_stock * 2:.2f} mm); "
                        "it can break or burn. Use wider ribs or a thinner sheet."
                    ),
                    measured_value=web,
                    required_value=web_for_stock,
                    units="mm",
                    is_estimate=estimated,
                    location_mm=where,
                )
            )

    # Narrowest opening check
    min_open_req = float(params.get("mfg.min_opening_width_mm", 2.0))
    narrow_open, open_loc = _measure_narrowest_opening(retained_geom)
    if narrow_open is not None and narrow_open < min_open_req:
        findings.append(
            ValidationFinding(
                code="NARROW_OPENING",
                severity="warning",
                category="clearance",
                message=f"Narrowest opening ({narrow_open:.2f} mm) is below minimum ({min_open_req:.2f} mm).",
                measured_value=narrow_open,
                required_value=min_open_req,
                units="mm",
                is_estimate=True,
                location_mm=open_loc,
            )
        )

    # Local cut density check (10x10 mm = 1 cm^2 window)
    max_density_req = float(params.get("mfg.max_cut_density_mm_per_cm2", 45.0))
    max_density, density_loc = _compute_local_cut_density(contours, envelope_outer.bounds)
    if max_density > max_density_req:
        findings.append(
            ValidationFinding(
                code="HIGH_CUT_DENSITY",
                severity="warning",
                category="density",
                message=f"Peak local cut density ({max_density:.1f} mm/cm²) exceeds limit ({max_density_req:.1f} mm/cm²).",
                measured_value=max_density,
                required_value=max_density_req,
                units="mm/cm2",
                location_mm=density_loc,
            )
        )

    # Kerf calibration status
    kerf_mm = float(params.get("mfg.kerf_mm", 0.0))
    kerf_comp = str(params.get("mfg.kerf_compensation", "external_cam"))
    kerf_calibrated = bool(material_profile.get("kerf_calibrated", False)) and kerf_mm > 0.0
    if not kerf_calibrated:
        findings.append(
            ValidationFinding(
                code="UNCALIBRATED_KERF",
                severity="warning",
                category="calibration",
                message=(
                    (f"The kerf of {kerf_mm:g} mm is a typical value, not measured on your laser. " if kerf_mm > 0 else "The kerf is not measured yet. ")
                    + "Cut and measure the calibration coupon before the final piece."
                ),
                measured_value=kerf_mm,
                required_value=None,
                units="mm",
            )
        )

    # Dimensions: target vs toolpath vs estimated as-cut
    eb = envelope_outer.bounds
    target_dims = (eb[2] - eb[0], eb[3] - eb[1])
    if not retained_geom.is_empty:
        rb = retained_geom.bounds
        toolpath_dims = (rb[2] - rb[0], rb[3] - rb[1])
    else:
        toolpath_dims = (0.0, 0.0)

    if kerf_comp == "internal_engine" and kerf_mm > 0:
        # Toolpath was offset +k/2 outward; laser removes k/2 on each side => as-cut ≈ target
        as_cut_dims = (toolpath_dims[0] - kerf_mm, toolpath_dims[1] - kerf_mm)
    elif kerf_comp == "off" and kerf_mm > 0:
        as_cut_dims = (toolpath_dims[0] - kerf_mm, toolpath_dims[1] - kerf_mm)
    else:
        as_cut_dims = target_dims if framed else toolpath_dims
    if not framed:
        # With no panel, the finished motif itself defines the intended size.
        target_dims = toolpath_dims if kerf_comp != "internal_engine" else as_cut_dims

    # Optional machine time/cost estimate ONLY when user entered machine parameters
    cut_time_s: float | None = None
    cost: float | None = None
    formula: str | None = None
    speed = material_profile.get("laser_speed_mm_s")
    pierce_delay = material_profile.get("pierce_delay_s")
    rate = material_profile.get("hourly_rate")
    if isinstance(speed, (int, float)) and speed > 0:
        pd = float(pierce_delay) if isinstance(pierce_delay, (int, float)) and pierce_delay >= 0 else 0.0
        cut_time_s = total_cut_length / float(speed) + pierce_count * pd
        formula = f"time_s = cut_length({total_cut_length:.1f} mm) / speed({speed} mm/s) + pierces({pierce_count}) * delay({pd} s)"
        if isinstance(rate, (int, float)) and rate >= 0:
            cost = (cut_time_s / 3600.0) * float(rate)
            formula += f"; cost = (time_s / 3600) * rate({rate}/hr)"

    hard_errors = sum(1 for f in findings if f.severity == "hard_error")
    warnings = sum(1 for f in findings if f.severity == "warning")
    status = "blocked" if hard_errors > 0 else ("warnings" if warnings > 0 else "valid")

    env_area = max(float(envelope_outer.area), 1e-6)
    ret_area = float(retained_geom.area) if not retained_geom.is_empty else 0.0
    waste_ratio = max(0.0, min(1.0, 1.0 - (ret_area / env_area)))

    report = ValidationReport(
        status=status,
        export_allowed=(hard_errors == 0),
        hard_error_count=hard_errors,
        warning_count=warnings,
        piece_count=piece_count,
        opening_count=opening_count,
        retained_area_mm2=ret_area,
        envelope_area_mm2=env_area,
        waste_ratio=waste_ratio,
        total_cut_length_mm=total_cut_length,
        pierce_count=pierce_count,
        narrowest_bridge_mm=narrow_bridge,
        narrowest_bridge_is_estimate=bridge_is_est,
        narrowest_opening_mm=narrow_open,
        max_local_cut_density_mm_per_cm2=max_density,
        kerf_calibrated=kerf_calibrated,
        kerf_compensation=kerf_comp,
        target_dimensions_mm=target_dims,
        toolpath_dimensions_mm=toolpath_dims,
        estimated_as_cut_dimensions_mm=as_cut_dims,
        findings=findings,
        estimated_cut_time_s=cut_time_s,
        estimated_cost=cost,
        cost_formula=formula,
    )
    return report, contours


def build_calibration_coupon(
    outer_w_mm: float = 50.0,
    outer_h_mm: float = 30.0,
    hole_w_mm: float = 20.0,
    hole_h_mm: float = 10.0,
    kerf_mm: float = 0.0,
    kerf_compensation: str = "off",
) -> tuple[Polygon, list[ContourPath]]:
    """Generate a known rectangle + inner hole calibration coupon to verify scale and kerf."""
    outer = box(-outer_w_mm / 2.0, -outer_h_mm / 2.0, outer_w_mm / 2.0, outer_h_mm / 2.0)
    hole = box(-hole_w_mm / 2.0, -hole_h_mm / 2.0, hole_w_mm / 2.0, hole_h_mm / 2.0)
    coupon = outer.difference(hole)
    compensated = apply_kerf_compensation(coupon, kerf_mm=kerf_mm, mode=kerf_compensation)
    contours = extract_canonical_contours(compensated)
    return compensated, contours
