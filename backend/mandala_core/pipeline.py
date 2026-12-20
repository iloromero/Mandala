"""3-representation geometry pipeline: Construction Primitives -> Retained Planar Material -> Validated Contours.

Features:
- Authoritative Shapely/GEOS Boolean path with explicit precision grid
- Bounded LRU stage caching keyed by normalized dependency hashes
- Preflight complexity & workload estimator
- Weaving/interlacing, junction filleting, auto-bridging, kerf compensation, simplification
"""

from __future__ import annotations

import hashlib
import json
import math
import time
from threading import Lock
from collections import OrderedDict
from dataclasses import dataclass, field, replace
from typing import Any

import shapely
from shapely.affinity import rotate, scale, translate
from shapely.geometry import LineString, MultiLineString, MultiPolygon, Point, Polygon

from mandala_core.composition import default_construction_tree, validate_construction_tree
from mandala_core.constructions import get_construction, list_constructions
from mandala_core.constructions.base import (
    ConstructionContext,
    ConstructionOutput,
    ConstructionSpec,
    orientation_turn,
    safe_union,
)
from mandala_core.envelopes import EnvelopeResult, build_envelope
from mandala_core.even_bridges import bridge_evenly
from mandala_core.manifest import (
    DEFAULT_CHORD_ERROR_MM,
    DRAFT_CHORD_ERROR_MM,
    MAX_RECURSION_NODES,
    MAX_TOTAL_SEGMENTS,
    ROUNDING_GRID_MM,
)
from mandala_core.manufacturing import (
    BRIDGE_TILT_DEG,
    only_corners_filled,
    round_junctions_singly,
    ValidationReport,
    apply_kerf_compensation,
    auto_bridge_islands,
    finish_outlines,
    merge_short_segments,
    simplify_topology_preserving,
    validate_manufacturing,
)
from mandala_core.primitives import (
    ContourPath,
    canonical_geometry_hash,
    ring_band,
    set_precision_clean,
    stroke_polyline,
)
from mandala_core.prng import DeterministicRNG
from mandala_core.recipe import DesignRecipe
from mandala_core.registry import UPLOADED_CONSTRUCTION
from mandala_core.rib_style import RibStyle, use_style
from mandala_core.ring_layout import draw_with_layout, ring_layout
from mandala_core.sector_symmetry import SectorWarp, find_repeats, mirror_repeats


class BoundedLRUCache:
    """Thread-safe bounded LRU cache for geometry pipeline stages."""

    def __init__(self, maxsize: int = 128) -> None:
        self._lock = Lock()
        self._maxsize = maxsize
        self._store: OrderedDict[str, Any] = OrderedDict()
        self.hits = 0
        self.misses = 0

    def get(self, key: str) -> Any | None:
        with self._lock:
            if key in self._store:
                self._store.move_to_end(key)
                self.hits += 1
                return self._store[key]
            self.misses += 1
            return None

    def put(self, key: str, value: Any) -> None:
        with self._lock:
            self._store[key] = value
            self._store.move_to_end(key)
            while len(self._store) > self._maxsize:
                self._store.popitem(last=False)

    def clear(self) -> None:
        with self._lock:
            self._store.clear()

_STAGE_CACHE = BoundedLRUCache(maxsize=192)


def clear_pipeline_cache() -> None:
    _STAGE_CACHE.clear()


def get_cache_stats() -> dict[str, int]:
    return {"hits": _STAGE_CACHE.hits, "misses": _STAGE_CACHE.misses, "entries": len(_STAGE_CACHE._store)}


class _TrackedParameters(dict):
    """Parameter values that remember which of them the drawing asked for."""

    def __init__(self, values: dict[str, Any]) -> None:
        super().__init__(values)
        self.used: set[str] = set()
        self.notes: dict[str, str] = {}  # setting -> why it does less than expected on this design

    def __getitem__(self, key: str) -> Any:
        self.used.add(key)
        return super().__getitem__(key)

    def get(self, key: str, default: Any = None) -> Any:
        self.used.add(key)
        return super().get(key, default)

    def with_changes(self, changes: dict[str, Any]) -> _TrackedParameters:
        """The same values with a few replaced. What is read from the copy counts as used here."""
        copy = _TrackedParameters({**self, **changes})
        copy.used, copy.notes = self.used, self.notes
        return copy


@dataclass
class PreflightEstimate:
    """Workload and complexity preflight estimate."""

    estimated_nodes: int
    estimated_segments: int
    within_budget: bool
    warnings: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "estimated_nodes": self.estimated_nodes,
            "estimated_segments": self.estimated_segments,
            "within_budget": self.within_budget,
            "warnings": self.warnings,
        }


# Constructions that grow branches, where the child count says how many
BRANCHING_CONSTRUCTIONS = {"branching_veins", "pythagoras_tree", "barnsley_ifs"}


def estimate_workload(recipe: DesignRecipe) -> PreflightEstimate:
    """Estimate node count and segment count before running expensive geometry."""
    p = recipe.parameters
    depth = int(p.get("recursion.max_depth", 3))
    children = int(p.get("recursion.child_count", 2))
    order = int(p.get("symmetry.order", 8))
    rings = int(p.get("layout.ring_count", 3))
    primary_id = str(p.get("motif.primary", "islamic_star_strapwork"))
    spec = get_construction(primary_id)
    weight = spec.complexity_weight if spec else 1.2
    if primary_id not in BRANCHING_CONSTRUCTIONS:
        children = 2

    est_nodes = int(min(100_000, order * rings * (1 + min(children, 4) ** min(depth, 5)) * 0.25))
    est_segments = int(est_nodes * 24 * weight)
    warnings: list[str] = []
    within = True
    if est_nodes > MAX_RECURSION_NODES:
        warnings.append(f"Estimated recursion nodes ({est_nodes}) exceed interactive budget ({MAX_RECURSION_NODES}); depth will be bounded by min child extent.")
    if est_segments > MAX_TOTAL_SEGMENTS:
        within = False
        warnings.append(f"Estimated segments ({est_segments}) exceed safety limit ({MAX_TOTAL_SEGMENTS}); reduce depth, order, or simplify.")
    return PreflightEstimate(est_nodes, est_segments, within, warnings)


@dataclass
class PipelineResult:
    """Complete output of the 3-representation geometry pipeline."""

    recipe_hash: str
    geometry_hash: str
    draft: bool
    backend_used: str
    compute_time_ms: float
    envelope: EnvelopeResult
    retained_geometry: Polygon | MultiPolygon
    contours: list[ContourPath]
    construction_lines: list[list[tuple[float, float]]]
    bridges_added: list[dict[str, Any]]
    validation: ValidationReport
    effective_depth: int
    skipped_branches: int
    preflight: PreflightEstimate
    stage_timings_ms: dict[str, float] = field(default_factory=dict)
    weave_lines: list[list[tuple[float, float]]] = field(default_factory=list)
    used_parameters: list[str] = field(default_factory=list)
    parameter_notes: dict[str, str] = field(default_factory=dict)

    def to_preview_dict(self) -> dict[str, Any]:
        return {
            "recipe_hash": self.recipe_hash,
            "geometry_hash": self.geometry_hash,
            "draft": self.draft,
            "backend_used": self.backend_used,
            "compute_time_ms": round(self.compute_time_ms, 2),
            "envelope": self.envelope.metrics_dict(),
            "contours": [c.to_dict() for c in self.contours],
            "construction_lines": [
                [[round(x, 3), round(y, 3)] for x, y in line]
                for line in self.construction_lines[:400]
            ],
            "weave_lines": [[[round(x, 3), round(y, 3)] for x, y in line] for line in self.weave_lines],
            "bridges_added": self.bridges_added,
            "validation": self.validation.to_dict(),
            "effective_depth": self.effective_depth,
            "skipped_branches": self.skipped_branches,
            "preflight": self.preflight.to_dict(),
            "used_parameters": self.used_parameters,
            "parameter_notes": self.parameter_notes,
            "stage_timings_ms": {k: round(v, 2) for k, v in self.stage_timings_ms.items()},
        }


def _stage_key(stage: str, payload: dict[str, Any]) -> str:
    raw = json.dumps({"s": stage, "p": payload}, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _build_border_ornament(envelope: EnvelopeResult, params: dict[str, Any], draft: bool) -> Any:
    ornament = params.get("frame.border_ornament", "plain")
    if ornament == "plain":
        return Polygon()
    perim = envelope.inner_polygon.exterior
    w = max(float(params.get("layout.ring_material_width_mm", 3.0)) * 0.75, 1.8)
    count = 16 if draft else 32
    parts = []
    if ornament == "bead":
        r = max(w * 0.9, 2.2)
        for i in range(count):
            pt = perim.interpolate(i / count, normalized=True)
            parts.append(ring_band(pt.x, pt.y, r, w * 0.65, quad_segs=10))
    elif ornament in ("repeating_petal", "geometric", "braid", "recursive"):
        r = max(w * 1.4, 3.5)
        for i in range(count):
            pt = perim.interpolate(i / count, normalized=True)
            parts.append(ring_band(pt.x, pt.y, r, w * 0.7, quad_segs=8 if ornament == "geometric" else 14))
    return safe_union(parts).intersection(envelope.outer_polygon)


def _apply_corner_treatment(envelope: EnvelopeResult, params: dict[str, Any]) -> Any:
    treatment = params.get("frame.corner_treatment", "sharp")
    if treatment == "sharp" or envelope.shape == "circle":
        return Polygon()
    coords = list(envelope.inner_polygon.exterior.coords)[:-1]
    r_c = min(envelope.inscribed_radius_mm * 0.14, max(float(params.get("frame.material_width_mm", 6.0)) * 2.2, 8.0))
    w = max(float(params.get("layout.ring_material_width_mm", 3.0)) * 0.8, 2.0)
    parts = []
    for vx, vy in coords:
        if treatment == "rounded":
            parts.append(Point(vx, vy).buffer(r_c * 0.55, quad_segs=12))
        elif treatment == "fan":
            for k in range(3):
                rad = r_c * (0.4 + 0.3 * k)
                parts.append(ring_band(vx, vy, rad, w * 0.75, quad_segs=14))
        elif treatment == "rosette":
            parts.append(ring_band(vx, vy, r_c * 0.65, w * 0.85, quad_segs=16))
        elif treatment == "stepped":
            s = r_c * 0.5
            parts.append(Polygon([(vx - s, vy - s), (vx + s, vy - s), (vx + s, vy + s), (vx - s, vy + s)]))
    return safe_union(parts).intersection(envelope.outer_polygon)


def _reach_edges(weave: Any, solid: Any, farthest_mm: float) -> MultiLineString:
    """Lengthen the over/under marks to the edge of the bands again after its corners were rounded."""
    edge = solid.boundary
    shapely.prepare(edge)

    def reached(end: tuple[float, float], before: tuple[float, float]) -> tuple[float, float]:
        length = math.hypot(end[0] - before[0], end[1] - before[1])
        if length < 1e-9 or not solid.contains(Point(end)):
            return end
        k = farthest_mm / length
        ahead = LineString([end, (end[0] + (end[0] - before[0]) * k, end[1] + (end[1] - before[1]) * k)])
        closest = edge.interpolate(edge.project(Point(end))).coords[0]
        nearby = math.dist(closest, end)
        hits = [tuple(xy) for xy in shapely.get_coordinates(ahead.intersection(edge)).tolist()]
        straight = min(hits, key=lambda xy: math.dist(xy, end), default=None)
        if straight is not None and math.dist(straight, end) < 1.5 * nearby:
            return straight
        return closest if nearby < farthest_mm else end  # the mark points just past a rounded tip

    lines = []
    for part in shapely.get_parts(weave):
        xy = list(part.coords)
        if len(xy) > 1:
            lines.append([reached(xy[0], xy[1]), *xy[1:-1], reached(xy[-1], xy[-2])])
    return MultiLineString(lines)


def hidden_parts(recipe: DesignRecipe) -> set[str]:
    """IDs of the construction parts that are switched off, such as `node_primary`."""
    return {str(node.get("id")) for node in recipe.construction_tree if node.get("visible") is False}


def has_outer_shape(recipe: DesignRecipe) -> bool:
    """False when the design is cut along its own edge, without the circle, square, or other panel around it."""
    return recipe.envelope_options.get("outer_shape", "on") != "off"


def _without_uploaded_frame(pattern: Any, recipe: DesignRecipe, envelope: EnvelopeResult) -> Any:
    """Take off the part of an uploaded motif that belonged to the frame in the picture."""
    motif = recipe.algorithm_coefficients.get("uploaded")
    if recipe.parameters["motif.primary"] != UPLOADED_CONSTRUCTION or not isinstance(motif, dict):
        return pattern
    depth = float(motif.get("frame", 0.0)) * envelope.width_mm / 2.0
    return pattern.intersection(envelope.outer_polygon.buffer(-depth, join_style="mitre")) if depth > 0.0 else pattern


def motif_zones(recipe: DesignRecipe, envelope: EnvelopeResult) -> list[tuple[float, int]]:
    """Outer radius in mm and repeats of each zone of an uploaded motif; empty for motifs stored without radii."""
    motif = recipe.algorithm_coefficients.get("uploaded")
    if recipe.parameters["motif.primary"] != UPLOADED_CONSTRUCTION or not isinstance(motif, dict):
        return []
    zones = motif.get("zones") or []
    if not zones or any("to" not in z for z in zones):
        return []
    base = int(motif["order"])
    ratio = int(recipe.parameters["symmetry.order"]) / base if base > 1 else 1.0
    half = envelope.width_mm / 2.0
    return [(float(z["to"]) * half, max(1, round(int(z["order"]) * ratio)) if int(z["order"]) > 1 else 1) for z in zones]


def _repeat_counts(count: int) -> dict[str, int]:
    """Settings that decide how often a pattern repeats around its centre; constructions differ in which one they use."""
    return {
        "symmetry.order": max(1, count),
        "motif.petal_count": max(3, min(48, count)),
        "motif.star_points": max(3, min(32, count)),
        "motif.polygon_sides": max(3, min(24, count)),
    }


def _medallion_places(share: float, count: int, strict: bool, rng: DeterministicRNG) -> list[int]:
    """Which of `count` places around the centre get a medallion. Strict symmetry keeps them evenly spaced."""
    if strict:
        even = [n for n in range(1, count + 1) if count % n == 0 and (n > 1 or count == 1)]
        number = min(even, key=lambda n: (abs(n - share * count), n))
        return list(range(0, count, count // number))
    places = list(range(count))
    number = max(1, round(share * count))
    return sorted(places.pop(rng.randint(0, len(places) - 1)) for _ in range(number))


def _add_medallions(
    pattern: Any, weave: Any, spec: ConstructionSpec, p: _TrackedParameters, style: RibStyle, radius_mm: float, seed: int,
    draft: bool, chord_err: float, coefficients: dict[str, Any],
) -> tuple[Any, Any]:
    """Replace round parts of the pattern by small copies of the second pattern, each inside its own ring."""
    share = float(p["variation.secondary_probability"])
    count = min(24, int(p["symmetry.secondary_order"]) or int(p["symmetry.order"]))
    distance = 0.72 * radius_mm

    def size_for(n: int) -> float:
        return min(0.2 * radius_mm, 0.92 * distance * math.sin(math.pi / n)) if n > 1 else 0.2 * radius_mm

    smallest = max(9.0, 0.08 * radius_mm)
    while count > 1 and size_for(count) < smallest:
        count = next((count // d for d in (2, 3, 5, 7) if count % d == 0), 1)  # too many to fit: every second one, and so on
    size = size_for(count)
    rib = max(float(p["mfg.min_bridge_width_mm"]), 0.7 * float(p["layout.ring_material_width_mm"]))
    disc = Point(0.0, 0.0).buffer(size, quad_segs=24 if draft else 48)
    repeats = int(p["symmetry.secondary_order"])
    ctx = ConstructionContext(
        radius_mm=size,
        inner_bounds=disc.bounds,
        inner_polygon=disc,
        params=p.with_changes({
            **(_repeat_counts(repeats) if repeats else {}),
            "layout.ring_count": 1,
            "layout.ring_material_width_mm": rib,
            "layout.central_opening_mm": 0.0,
            "curvature.wave_amplitude_mm": 0.0,
            "recursion.max_depth": min(1, int(p["recursion.max_depth"])),
        }),
        rng=DeterministicRNG.for_scope(seed, "medallion", spec.id),
        chord_error_mm=chord_err,
        draft=draft,
        coefficients=coefficients,
    )
    with use_style(style):
        motif = spec.generator(ctx).solid
    medallion = safe_union([motif.intersection(disc), ring_band(0.0, 0.0, size, rib, quad_segs=24 if draft else 48)])
    strict = str(p["variation.symmetry_preservation"]) == "strict"
    places = _medallion_places(share, count, strict, DeterministicRNG.for_scope(seed, "medallion_places"))
    discs, copies = [], []
    for index, place in enumerate(places):
        angle = 360.0 * place / count
        x, y = distance * math.cos(math.radians(angle)), distance * math.sin(math.radians(angle))
        turned = rotate(medallion, angle + orientation_turn(p, angle, index, repeats or max(1, int(p["symmetry.order"]))), origin=(0.0, 0.0))
        copies.append(translate(turned, x, y))
        discs.append(translate(disc, x, y))
    room = safe_union(discs)
    return safe_union([pattern.difference(room), *copies]), weave.difference(room)


def _with_sector_symmetry(
    out: ConstructionOutput, draw: Any, layout: Any, p: _TrackedParameters, style: RibStyle, radius_mm: float, draft: bool
) -> ConstructionOutput:
    """Apply the reflection and the rotation of every second repeat to a finished primary pattern."""
    reflection = str(p["symmetry.reflection"])
    turn = float(p["symmetry.alternating_rotation_deg"]) if p["symmetry.type"] == "alternating_radial" else 0.0
    if (reflection == "as_drawn" and not turn) or out.solid.is_empty:
        return out
    repeats = find_repeats(out.solid, radius_mm)
    curved = reflection == "off" and repeats.mirrored
    if reflection == "off" and not repeats.mirrored:
        p.notes["symmetry.reflection"] = "This pattern is not mirrored anyway, so Off changes nothing."
    if turn and repeats.order < 2:
        p.notes["symmetry.alternating_rotation_deg"] = "This pattern does not repeat around its centre, so there is no second repeat to turn."
        turn = 0.0
    if turn or curved:
        warp = SectorWarp(layout, radius_mm, repeats, turn, curved)
        if abs(turn) > warp.limit_deg:
            p.notes["symmetry.alternating_rotation_deg"] = (
                f"Limited to {warp.limit_deg:.0f}° with {repeats.order} repeats, so that they do not run into each other."
            )
        out = draw_with_layout(draw, warp, style, draft)
    if reflection in ("local_motif", "whole_sector"):
        if turn:
            repeats = find_repeats(out.solid, radius_mm)
        if repeats.mirrored:
            p.notes["symmetry.reflection"] = "This pattern is mirrored already, so this choice changes nothing. Off gives it a direction."
        else:
            solid, weave = mirror_repeats(out.solid, out.weave_lines, repeats, reflection == "local_motif", radius_mm)
            out = replace(out, solid=solid, weave_lines=weave)
    return out


def _support_bar(envelope: EnvelopeResult, angle: float, start_mm: float, orientation: str) -> list[tuple[float, float]]:
    """Centre line of a bar that leads from the pattern into the frame."""
    reach = envelope.circumscribed_radius_mm * 1.05
    x, y = start_mm * math.cos(angle), start_mm * math.sin(angle)
    if orientation == "shortest_valid":
        edge = envelope.inner_polygon.exterior
        near = edge.interpolate(edge.project(Point(x, y)))
        length = math.hypot(near.x - x, near.y - y)
        if length > 1e-6:
            further = (length + reach - start_mm) / length  # through the frame; what sticks out of the panel is cut off later
            return [(x, y), (x + (near.x - x) * further, y + (near.y - y) * further)]
    tilt = math.radians(BRIDGE_TILT_DEG.get(orientation, 0.0))
    if tilt:
        # How far it is in this direction to a circle outside the panel
        along = -start_mm * math.cos(tilt) + math.sqrt(reach**2 - (start_mm * math.sin(tilt)) ** 2)
        return [(x, y), (x + along * math.cos(angle + tilt), y + along * math.sin(angle + tilt))]
    return [(x, y), (reach * math.cos(angle), reach * math.sin(angle))]


def build_pattern(
    recipe: DesignRecipe,
    envelope: EnvelopeResult,
    draft: bool,
    chord_err: float,
) -> tuple[Any, list[list[tuple[float, float]]], int, int, Any]:
    """Build the placed interior pattern: motifs, rotation, offset, and radial bridges.

    Returns (pattern_solid, construction_lines, effective_depth, skipped_branches, weave_lines). The pattern
    is not yet clipped to the envelope or joined to the frame.
    """
    p = recipe.parameters if isinstance(recipe.parameters, _TrackedParameters) else _TrackedParameters(recipe.parameters)
    env_opts = recipe.envelope_options
    framed = has_outer_shape(recipe)
    hidden = hidden_parts(recipe)
    seed = int(p["variation.seed"])
    inscribed_mode = env_opts.get("inscribed_circle_layout", "off") == "on"
    work_radius = envelope.inscribed_radius_mm - float(p["frame.material_width_mm"]) * 0.5
    work_poly = (
        Point(0.0, 0.0).buffer(work_radius, quad_segs=48 if draft else 96)
        if inscribed_mode
        else envelope.inner_polygon
    )

    style = RibStyle(
        tension=float(dict.__getitem__(p, "curvature.tension")), corner_mm=float(dict.__getitem__(p, "motif.corner_rounding_mm"))
    )

    def draw_primary() -> ConstructionOutput:
        return primary_spec.generator(
            ConstructionContext(
                radius_mm=max(work_radius, 10.0),
                inner_bounds=work_poly.bounds,
                inner_polygon=work_poly,
                params=p,
                rng=DeterministicRNG.for_scope(seed, "primary", str(p["motif.primary"])),
                chord_error_mm=chord_err,
                draft=draft,
                coefficients=recipe.algorithm_coefficients,
            )
        )

    primary_spec = get_construction(str(p["motif.primary"]))
    if primary_spec is None:
        raise ValueError(f"Unknown primary construction: {p['motif.primary']}")
    if "node_primary" in hidden:
        primary_out = ConstructionOutput(Polygon())
    else:
        layout = ring_layout(p, max(work_radius, 10.0), work_poly, seed)
        if layout:
            primary_out = draw_with_layout(draw_primary, layout, style, draft)
        else:
            with use_style(style):
                primary_out = draw_primary()
        primary_out = _with_sector_symmetry(primary_out, draw_primary, layout, p, style, max(work_radius, 10.0), draft)
    parts: list[Any] = [primary_out.solid]
    construction_lines = list(primary_out.construction_lines)
    weave = MultiLineString([line for line in primary_out.weave_lines if len(line) > 1])
    eff_depth = primary_out.effective_depth
    skipped_branches = primary_out.skipped_branches

    # Optional secondary motif
    sec_id = str(p["motif.secondary"])
    if sec_id != "none" and "node_secondary" not in hidden:
        sec_spec = get_construction(sec_id)
        if sec_spec is not None:
            rng_sec = DeterministicRNG.for_scope(seed, "secondary", sec_id)
            repeats = int(p["symmetry.secondary_order"])
            sec_ctx = ConstructionContext(
                radius_mm=max(work_radius * 0.58, 8.0),
                inner_bounds=work_poly.bounds,
                inner_polygon=work_poly,
                params=p.with_changes(_repeat_counts(repeats)) if repeats else p,
                rng=rng_sec,
                chord_error_mm=chord_err,
                draft=draft,
                coefficients=recipe.algorithm_coefficients,
            )
            with use_style(style):
                sec_out = sec_spec.generator(sec_ctx)
            phase = float(p.get("symmetry.phase_deg", 22.5))
            sec_geom = rotate(sec_out.solid, phase, origin=(0.0, 0.0)) if phase else sec_out.solid
            parts.append(sec_geom)
            eff_depth = max(eff_depth, sec_out.effective_depth)
            skipped_branches += sec_out.skipped_branches
            if float(p["variation.secondary_probability"]) > 0.0:
                solid, weave = _add_medallions(
                    safe_union(parts), weave, sec_spec, p, style, max(work_radius, 10.0), seed, draft, chord_err,
                    recipe.algorithm_coefficients,
                )
                parts = [solid]
    if style.has_curves:
        p.used.add("curvature.tension")
    if style.has_corners:
        p.used.add("motif.corner_rounding_mm")

    # Optional inscribed circle ring boundary
    if inscribed_mode:
        parts.append(ring_band(0.0, 0.0, work_radius, float(p["layout.ring_material_width_mm"]), quad_segs=48))
        # Tie inscribed ring to outer frame corners
        for k in range(4 if framed else 0):
            ang = math.radians(k * 90.0 + 45.0)
            parts.append(
                stroke_polyline(
                    [(work_radius * 0.95 * math.cos(ang), work_radius * 0.95 * math.sin(ang)),
                     (envelope.circumscribed_radius_mm * math.cos(ang), envelope.circumscribed_radius_mm * math.sin(ang))],
                    float(p["interconnect.bridge_width_mm"]),
                    quad_segs=4,
                )
            )

    # Global pattern rotation & center offset (outer envelope stays fixed!)
    pattern_solid = safe_union(parts)
    rot_deg = float(p["global.rotation_deg"])
    if abs(rot_deg) > 1e-6 and not pattern_solid.is_empty:
        pattern_solid = rotate(pattern_solid, rot_deg, origin=(0.0, 0.0))
        weave = rotate(weave, rot_deg, origin=(0.0, 0.0))
    ox = (float(p["global.center_x_offset_pct"]) / 100.0) * envelope.width_mm
    oy = (float(p["global.center_y_offset_pct"]) / 100.0) * envelope.height_mm
    if (abs(ox) > 1e-6 or abs(oy) > 1e-6) and not pattern_solid.is_empty:
        pattern_solid = translate(pattern_solid, xoff=ox, yoff=oy)
        weave = translate(weave, xoff=ox, yoff=oy)

    # Optional radial structural bridges
    b_count = int(p.get("interconnect.bridge_count", 0)) if framed and "node_bridges" not in hidden else 0
    b_width = float(p.get("interconnect.bridge_width_mm", 3.0))
    if b_count > 0 and not pattern_solid.is_empty:
        orientation = str(p["interconnect.bridge_orientation"])
        b_parts = []
        for i in range(b_count):
            ang = 2.0 * math.pi * i / b_count + math.radians(float(p["symmetry.start_angle_deg"]))
            b_parts.append(
                stroke_polyline(
                    _support_bar(envelope, ang, work_radius * 0.85, orientation),
                    b_width,
                    quad_segs=4,
                )
            )
        pattern_solid = safe_union([pattern_solid, *b_parts])

    return pattern_solid, construction_lines, eff_depth, skipped_branches, weave


def _notes_on_settings(p: _TrackedParameters, has_bars: bool, has_bridges: bool, found: dict[str, str]) -> dict[str, str]:
    """Explain settings that do nothing on this design although others like it use them."""
    notes = dict(found)
    if p["symmetry.type"] != "alternating_radial":
        if p["motif.primary"] != "truchet_tiles":
            notes["symmetry.type"] = "Choose alternating radial to turn every second repeat. The other types do not change this pattern."
    elif not p["symmetry.alternating_rotation_deg"]:
        notes["symmetry.type"] = "Now set the Alternating motif rotation."
    if not has_bridges:
        bars = has_bars and int(p["interconnect.bridge_count"]) > 0
        if not bars:
            notes["interconnect.bridge_orientation"] = "This design has no support bars and no loose parts, so there is no bridge to direct."
        elif p["interconnect.bridge_orientation"] == "radial" or (
            p["interconnect.bridge_orientation"] == "shortest_valid" and p["global.base_shape"] == "circle"
        ):
            notes["interconnect.bridge_orientation"] = "The bars of this design already run this way."
    return notes


def run_pipeline(
    recipe: DesignRecipe,
    draft: bool = False,
    use_cache: bool = True,
    backend_preference: str = "cpu",
) -> PipelineResult:
    """Execute the full deterministic 3-representation geometry pipeline."""
    t_start = time.perf_counter()
    timings: dict[str, float] = {}

    recipe = recipe.clone().normalize_and_validate(strict_unknown=True)
    # Public identifiers refer to the submitted recipe. The cache uses the expanded tree.
    input_hash = recipe.recipe_hash()
    if recipe.construction_tree:
        validate_construction_tree(recipe.construction_tree)
    else:
        recipe.construction_tree = default_construction_tree(
            str(recipe.parameters["motif.primary"]),
            str(recipe.parameters["motif.secondary"]),
        )

    r_hash = recipe.recipe_hash()
    preflight = estimate_workload(recipe)
    recipe.parameters = p = _TrackedParameters(recipe.parameters)
    p.used |= {"mfg.simplification_chord_mm", "mfg.min_internal_radius_mm"}  # read at full tolerance only
    hidden = hidden_parts(recipe)
    env_opts = recipe.envelope_options

    # Stage 1: Envelope
    t0 = time.perf_counter()
    env_key = _stage_key(
        "envelope",
        {
            "shape": p["global.base_shape"],
            "w": p["global.width_mm"],
            "h": p["global.height_mm"],
            "fw": p["frame.material_width_mm"],
            "ft": p["frame.treatment"],
            "fbc": p["frame.band_count"],
            "fs": p["frame.spacing_mm"],
            "po": env_opts.get("polygon_orientation", "flat_top"),
            "draft": draft,
        },
    )
    envelope: EnvelopeResult | None = _STAGE_CACHE.get(env_key) if use_cache else None
    if envelope is None:
        envelope = build_envelope(
            shape=str(p["global.base_shape"]),
            width_mm=float(p["global.width_mm"]),
            height_mm=float(p["global.height_mm"]),
            frame_width_mm=float(p["frame.material_width_mm"]),
            frame_treatment=str(p["frame.treatment"]),
            frame_band_count=int(p["frame.band_count"]),
            frame_spacing_mm=float(p["frame.spacing_mm"]),
            polygon_orientation=str(env_opts.get("polygon_orientation", "flat_top")),
            circle_quad_segs=48 if draft else 128,
        )
        if use_cache:
            _STAGE_CACHE.put(env_key, envelope)
    timings["envelope"] = (time.perf_counter() - t0) * 1000.0

    # Stage 2: Construction Primitives (Primary + optional Secondary)
    t1 = time.perf_counter()
    chord_err = DRAFT_CHORD_ERROR_MM if draft else float(p["mfg.simplification_chord_mm"])
    prim_key = _stage_key(
        "primitives",
        {
            "recipe_hash": r_hash,
            "draft": draft,
            "chord": chord_err,
        },
    )
    cached_prim = _STAGE_CACHE.get(prim_key) if use_cache else None
    if cached_prim is not None:
        pattern_solid, construction_lines, eff_depth, skipped_branches, weave, used, notes = cached_prim
        p.used |= used
        p.notes.update(notes)
    else:
        pattern_solid, construction_lines, eff_depth, skipped_branches, weave = build_pattern(
            recipe, envelope, draft=draft, chord_err=chord_err
        )
        if use_cache:
            _STAGE_CACHE.put(prim_key, (pattern_solid, construction_lines, eff_depth, skipped_branches, weave, frozenset(p.used), dict(p.notes)))
    timings["primitives"] = (time.perf_counter() - t1) * 1000.0

    # Stage 3: Authoritative Planar Boolean Union + Clip to Envelope + Frame + Junction Fillet
    t2 = time.perf_counter()
    framed = has_outer_shape(recipe)
    zones = motif_zones(recipe, envelope)
    clipped_pattern = pattern_solid.intersection(envelope.outer_polygon) if not pattern_solid.is_empty else Polygon()
    if framed:
        border_orn = Polygon() if "node_border" in hidden else _build_border_ornament(envelope, p, draft=draft)
        corner_orn = Polygon() if "node_corners" in hidden else _apply_corner_treatment(envelope, p)
        parts = [envelope.frame_solid, clipped_pattern, border_orn, corner_orn]
        weave = weave.difference(safe_union([envelope.frame_solid, border_orn, corner_orn]))
    else:
        parts = [_without_uploaded_frame(clipped_pattern, recipe, envelope)]
        weave = weave.intersection(parts[0])
    retained = set_precision_clean(safe_union(parts), grid_size=ROUNDING_GRID_MM)

    # Central opening cutout (only if > 0; 0 = solid center preserved)
    # Note: we do not overwrite existing central aperture unless solid material completely covers origin
    central_open = float(p.get("layout.central_opening_mm", 0.0))
    if central_open > 0.5 and retained.contains(Point(0.0, 0.0)):
        # Check if origin is solidly covered beyond the frame
        hole = Point(0.0, 0.0).buffer(central_open * 0.5, quad_segs=24 if draft else 48)
        retained = set_precision_clean(retained.difference(hole), grid_size=ROUNDING_GRID_MM)

    # Junction rounding (morphological closing: buffer(+r).buffer(-r) inside outer envelope)
    j_rad = float(p.get("interconnect.junction_rounding_mm", 0.8))
    if j_rad > 0.05 and not draft and not retained.is_empty:
        closed = retained.buffer(j_rad, join_style="round", quad_segs=6).buffer(-j_rad, join_style="round", quad_segs=6)
        if closed.area < retained.area - 0.01:
            # Rounding only fills corners. A loss means the buffer collapsed a small part, so put it back.
            closed = safe_union([closed, retained])
        # Checked for copied pictures only: the presets and older designs keep the drawing they always had
        if zones and not only_corners_filled(retained, closed, j_rad):
            closed = round_junctions_singly(retained, j_rad)
        retained = set_precision_clean(closed.intersection(envelope.outer_polygon), grid_size=ROUNDING_GRID_MM)

    if not draft:
        sharp = retained
        retained = finish_outlines(retained, p, checked=bool(zones))
        if retained is not sharp and not weave.is_empty:
            weave = _reach_edges(weave, retained, 4.0 * float(p["mfg.min_internal_radius_mm"]))

    # Remove microscopic sliver holes (< 0.8 mm^2) that cause laser charring
    if isinstance(retained, Polygon) and retained.interiors:
        min_hole_r = max(float(p["mfg.min_opening_width_mm"]) * 0.25, 0.35)
        kept_holes = [
            ring for ring in retained.interiors
            if Polygon(ring).area > 1.0 and Polygon(ring).buffer(-min_hole_r).area > 0.2
        ]
        retained = set_precision_clean(Polygon(retained.exterior, kept_holes), grid_size=ROUNDING_GRID_MM)
    timings["boolean"] = (time.perf_counter() - t2) * 1000.0

    # Stage 4: Island Handling / Auto-Bridging
    t3 = time.perf_counter()
    bridges_added: list[dict[str, Any]] = []
    island_mode = str(p.get("interconnect.island_handling", "auto_bridge"))
    if isinstance(retained, MultiPolygon):
        if island_mode == "auto_bridge" and zones:
            retained, bridges_added = bridge_evenly(
                retained, zones, float(p["interconnect.bridge_width_mm"]), float(p["mfg.min_bridge_width_mm"]), envelope.outer_polygon,
                int(p["interconnect.required_connections"]), str(p["interconnect.bridge_orientation"]),
            )
            retained = set_precision_clean(retained)
        if island_mode == "auto_bridge" and isinstance(retained, MultiPolygon):
            retained, bridges_added = auto_bridge_islands(
                retained,
                bridge_width_mm=float(p["interconnect.bridge_width_mm"]),
                required_connections=int(p["interconnect.required_connections"]),
                orientation=str(p["interconnect.bridge_orientation"]),
                symmetry_order=int(p["symmetry.order"]),
                envelope_outer=envelope.outer_polygon,
            )
        elif isinstance(retained, MultiPolygon) and island_mode == "remove_below_threshold":
            polys = sorted(list(retained.geoms), key=lambda g: g.area, reverse=True)
            retained = polys[0] if polys else Polygon()
    timings["bridges"] = (time.perf_counter() - t3) * 1000.0

    # Stage 5: Kerf Compensation & Topology-Preserving Simplification
    t4 = time.perf_counter()
    kerf_mm = float(p["mfg.kerf_mm"])
    kerf_mode = str(p["mfg.kerf_compensation"])
    if kerf_mode == "internal_engine" and kerf_mm > 0.0:
        retained = apply_kerf_compensation(retained, kerf_mm=kerf_mm, mode=kerf_mode)

    simp_tol = DRAFT_CHORD_ERROR_MM if draft else float(p["mfg.simplification_chord_mm"])
    retained = simplify_topology_preserving(retained, chord_mm=simp_tol)
    retained = merge_short_segments(retained, float(p["mfg.min_segment_length_mm"]))
    timings["kerf_simplify"] = (time.perf_counter() - t4) * 1000.0

    # Stage 6: Manufacturing Validation & Canonical Contour Hashing
    t5 = time.perf_counter()
    exact_circle = (
        (0.0, 0.0, float(envelope.outer_radius_mm) + (kerf_mm / 2.0 if kerf_mode == "internal_engine" else 0.0))
        if framed and envelope.is_exact_circle and envelope.outer_radius_mm is not None
        else None
    )
    validation, contours = validate_manufacturing(
        retained_geom=retained,
        envelope_outer=envelope.outer_polygon,
        params=p,
        material_profile=recipe.material_profile,
        framed=framed,
        exact_outer_circle=exact_circle,
    )
    g_hash = canonical_geometry_hash(contours)
    timings["validate"] = (time.perf_counter() - t5) * 1000.0

    total_ms = (time.perf_counter() - t_start) * 1000.0
    return PipelineResult(
        recipe_hash=input_hash,
        geometry_hash=g_hash,
        draft=draft,
        backend_used="cpu",
        used_parameters=sorted(p.used),
        parameter_notes=_notes_on_settings(p, framed and "node_bridges" not in hidden, bool(bridges_added), p.notes),
        compute_time_ms=total_ms,
        envelope=envelope,
        retained_geometry=retained,
        contours=contours,
        construction_lines=construction_lines,
        bridges_added=bridges_added,
        validation=validation,
        effective_depth=eff_depth,
        skipped_branches=skipped_branches,
        preflight=preflight,
        stage_timings_ms=timings,
        weave_lines=[list(g.coords) for g in shapely.get_parts(weave) if g.geom_type == "LineString" and g.length > 0.3],
    )
