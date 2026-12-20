"""Multilayer laser-cut stack generator (1-12 layers, 7-layer 1/8 in preset = 22.225 mm).

Supports:
- Strictly nested stack: M[i] contained in M[i+1] within tolerance, shared envelope & origin
- Artistic stack: non-nested layers with explicit support/overhang warnings
- Optional layer-3 circle/secondary motifs (preset choice)
- Solid backing silhouette (registration holes off by default; only permitted exception when enabled)
- Independent per-layer validation, overlap/glue area, and aligned numbered exports
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any

import shapely
from shapely.affinity import rotate
from shapely.geometry import LineString, MultiPolygon, Point, Polygon

from mandala_core.manifest import ROUNDING_GRID_MM
from mandala_core.manufacturing import (
    ValidationReport,
    auto_bridge_islands,
    finish_outlines,
    merge_short_segments,
    validate_manufacturing,
)
from mandala_core.pipeline import PipelineResult, has_outer_shape, run_pipeline
from mandala_core.primitives import (
    ContourPath,
    canonical_geometry_hash,
    ring_band,
    set_precision_clean,
)
from mandala_core.recipe import DesignRecipe

PALETTES: dict[str, list[str]] = {
    "walnut_gradient": ["#f2e6d5", "#dfc29f", "#c49a6c", "#9e7045", "#764f2c", "#52341b", "#331e0e", "#24150a", "#1c1008", "#150c06", "#100904", "#0a0603"],
    "birch_natural": ["#f8f1e5", "#efe1ca", "#e4cfad", "#d6ba8e", "#c6a371", "#b38c57", "#9b7441", "#825e31", "#6a4b25", "#543a1c", "#3f2b14", "#2b1d0d"],
    "slate_indigo": ["#d8e2ec", "#b3c7dc", "#8aa9c9", "#6288b2", "#426894", "#2c4c73", "#1b3352", "#12233a", "#0c1829", "#08101c", "#050a12", "#03060a"],
    "terracotta_warm": ["#f6dfd3", "#ebbca5", "#dd9675", "#c9704b", "#ad502f", "#8a3a20", "#682915", "#4c1d0f", "#38140a", "#280e07", "#1c0904", "#120603"],
    "forest_teal": ["#d6ebe8", "#a8d5cf", "#78bab1", "#4d9c92", "#2e7c73", "#1b5d56", "#11423d", "#0b2e2b", "#07201e", "#051615", "#030e0d", "#020808"],
}


@dataclass
class LayerResult:
    index: int  # 1-based from top (front) to bottom (back)
    name: str
    thickness_mm: float
    z_offset_mm: float
    color: str
    visible: bool
    retained_geometry: Polygon | MultiPolygon
    contours: list[ContourPath]
    geometry_hash: str
    validation: ValidationReport
    registration_holes: list[tuple[float, float, float]]
    nested_in_below: bool
    glue_overlap_area_mm2: float
    warnings: list[str] = field(default_factory=list)
    weave_lines: list[list[tuple[float, float]]] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "index": self.index,
            "name": self.name,
            "thickness_mm": round(self.thickness_mm, 4),
            "z_offset_mm": round(self.z_offset_mm, 4),
            "color": self.color,
            "visible": self.visible,
            "geometry_hash": self.geometry_hash,
            "contours": [c.to_dict() for c in self.contours],
            "validation": self.validation.to_dict(),
            "registration_holes": [[round(x, 3), round(y, 3), round(r, 3)] for x, y, r in self.registration_holes],
            "nested_in_below": self.nested_in_below,
            "glue_overlap_area_mm2": round(self.glue_overlap_area_mm2, 3),
            "warnings": self.warnings,
        }


@dataclass
class MultilayerStackResult:
    layer_count: int
    total_thickness_mm: float
    stack_mode: str
    envelope_bounds_mm: tuple[float, float, float, float]
    layers: list[LayerResult]
    stack_valid: bool
    stack_warnings: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "layer_count": self.layer_count,
            "total_thickness_mm": round(self.total_thickness_mm, 4),
            "stack_mode": self.stack_mode,
            "envelope_bounds_mm": [round(v, 4) for v in self.envelope_bounds_mm],
            "stack_valid": self.stack_valid,
            "stack_warnings": self.stack_warnings,
            "layers": [layer.to_dict() for layer in self.layers],
        }


ALIGNMENT_HOLE_DIAMETER_MM = 3.2  # for 3 mm or 1/8 in (3.175 mm) pins


def _alignment_holes(
    outline: Polygon | MultiPolygon, placement: str, radius_mm: float, rim_mm: float
) -> list[tuple[float, float, float]]:
    """Place the alignment holes as far out as they go while leaving `rim_mm` of material to the outer edge."""
    if placement == "off":
        return []
    room = outline.buffer(-(radius_mm + rim_mm), join_style="mitre")
    if room.is_empty:
        return []
    minx, miny, maxx, maxy = room.bounds
    # Image coordinates: negative y is the top of the panel
    if placement == "two_corners":
        directions = [(minx, miny), (maxx, maxy)]
    elif placement == "four_corners":
        directions = [(minx, miny), (maxx, miny), (maxx, maxy), (minx, maxy)]
    else:  # frame_tabs
        directions = [(0.0, miny), (0.0, maxy)]
    holes = []
    for dx, dy in directions:
        inside = LineString([(0.0, 0.0), (dx, dy)]).intersection(room)
        if not inside.is_empty:
            x, y = max(shapely.get_coordinates(inside).tolist(), key=lambda p: math.hypot(*p))
            holes.append((x, y, radius_mm))
    return holes


def _filled(geom: Polygon | MultiPolygon) -> Polygon | MultiPolygon:
    """The same outline without any openings."""
    return shapely.union_all([Polygon(g.exterior) for g in shapely.get_parts(geom) if g.geom_type == "Polygon"])


def build_multilayer_stack(
    recipe: DesignRecipe,
    draft: bool = False,
) -> MultilayerStackResult:
    """Build 1..12 aligned physical layers sharing identical envelope and origin."""
    ml = recipe.multilayer
    layer_count = max(1, min(12, int(ml.get("layer_count", 1))))
    thickness = float(ml.get("thickness_per_layer_mm", 3.175))
    expansion_mm = float(ml.get("material_expansion_mm", 1.2))
    rot_inc = float(ml.get("rotation_increment_deg", 0.0))
    motif_vis = str(ml.get("motif_visibility", "progressive"))
    backing_style = str(ml.get("backing_style", "solid_silhouette"))
    reg_mode = str(ml.get("registration_placement", "off"))
    palette_name = str(ml.get("material_palette", "walnut_gradient"))
    stack_mode = str(recipe.envelope_options.get("stack_mode", "strictly_nested"))
    colors = PALETTES.get(palette_name, PALETTES["walnut_gradient"])

    # Compute top (layer 1) via standard pipeline
    top_res: PipelineResult = run_pipeline(recipe, draft=draft)
    envelope = top_res.envelope
    framed = has_outer_shape(recipe)
    kerf_offset = (
        float(recipe.parameters["mfg.kerf_mm"]) / 2.0 if recipe.parameters["mfg.kerf_compensation"] == "internal_engine" else 0.0
    )
    # The front sheet already carries the kerf offset, so the sheets behind it are cut to the same outline
    outer = envelope.outer_polygon.buffer(kerf_offset) if kerf_offset else envelope.outer_polygon
    # Without the outer shape, the stack follows the outline of the motif
    rim = max(2.0, float(recipe.parameters["mfg.min_bridge_width_mm"]))
    reg_holes = _alignment_holes(
        outer if framed else _filled(top_res.retained_geometry), reg_mode, ALIGNMENT_HOLE_DIAMETER_MM / 2.0 - kerf_offset, rim
    )
    drills = [Point(x, y).buffer(r, quad_segs=24) for x, y, r in reg_holes]
    # Openings next to a hole are filled, so every sheet has material all around the pin
    rims = [Point(x, y).buffer(r + rim, quad_segs=24) for x, y, r in reg_holes]

    def drilled(geom: Polygon | MultiPolygon) -> Polygon | MultiPolygon:
        if not drills:
            return geom
        solid = shapely.union_all([geom, *rims])
        return set_precision_clean(solid.difference(shapely.union_all(drills)), ROUNDING_GRID_MM)

    layer_geoms: list[Polygon | MultiPolygon] = []
    layer_names: list[str] = []
    stack_warnings: list[str] = []

    if layer_count == 1:
        layer_geoms.append(drilled(top_res.retained_geometry))
        layer_names.append("Layer 1 — Top Cut")
    else:
        prev_geom = top_res.retained_geometry
        for i in range(layer_count):
            idx = i + 1
            is_back = idx == layer_count

            if idx == 1:
                g = top_res.retained_geometry
                name = "Layer 1 — Decorative Top"
            elif is_back and backing_style == "solid_silhouette":
                g = outer if framed else _filled(prev_geom)
                name = f"Layer {idx} — Solid Backing"
            else:
                # Progressive structural support expansion
                grow = expansion_mm * (1.0 + 0.35 * i)
                expanded = prev_geom.buffer(grow, join_style="round", quad_segs=8).intersection(outer)
                if abs(rot_inc) > 1e-4:
                    rotated = rotate(top_res.retained_geometry, rot_inc * i, origin=(0.0, 0.0)).intersection(outer)
                    expanded = shapely.union_all([expanded, rotated])

                # Optional circles introduced on layer 3 (preset choice)
                if idx == 3 and motif_vis == "layer3_circles":
                    r_circ = envelope.inscribed_radius_mm * 0.52
                    c_ring = ring_band(0.0, 0.0, r_circ, max(float(recipe.parameters["layout.ring_material_width_mm"]) * 1.4, 4.0), quad_segs=48)
                    c_ring2 = ring_band(0.0, 0.0, r_circ * 0.55, max(float(recipe.parameters["layout.ring_material_width_mm"]) * 1.3, 3.6), quad_segs=48)
                    expanded = shapely.union_all([expanded, c_ring, c_ring2]).intersection(outer)
                    name = "Layer 3 — Accent Circles & Support"
                elif idx == 2:
                    name = "Layer 2 — Upper Support"
                elif idx == layer_count - 1:
                    name = f"Layer {idx} — Deep Support Frame"
                else:
                    name = f"Layer {idx} — Intermediate Detail"

                # Strictly nested discipline: M[i] contained in M[i+1]
                if stack_mode == "strictly_nested":
                    g = set_precision_clean(
                        shapely.union_all([prev_geom, expanded]).intersection(outer),
                        ROUNDING_GRID_MM,
                    )
                else:
                    g = set_precision_clean(expanded.intersection(outer), ROUNDING_GRID_MM)

            # Ensure single-piece connectivity on intermediate layers
            if isinstance(g, MultiPolygon):
                g, _ = auto_bridge_islands(
                    g,
                    bridge_width_mm=float(recipe.parameters["interconnect.bridge_width_mm"]),
                    orientation=str(recipe.parameters["interconnect.bridge_orientation"]),
                    envelope_outer=outer,
                )

            # Registration holes (only permitted exception to solid back when enabled)
            if idx > 1:
                g = finish_outlines(g, recipe.parameters)
                g = merge_short_segments(g, float(recipe.parameters["mfg.min_segment_length_mm"]))
            g = drilled(g)

            layer_geoms.append(g)
            layer_names.append(name)
            prev_geom = g

    # Validate each layer & verify nesting / glue area
    layers: list[LayerResult] = []
    all_valid = True
    exact_circle = (
        (0.0, 0.0, float(envelope.outer_radius_mm) + kerf_offset)
        if framed and envelope.is_exact_circle and envelope.outer_radius_mm is not None
        else None
    )

    for i, g in enumerate(layer_geoms):
        idx = i + 1
        l_warnings: list[str] = []
        nested_ok = True
        glue_area = float(g.area)

        if i < len(layer_geoms) - 1:
            below = layer_geoms[i + 1]
            diff = g.difference(below.buffer(0.08))
            if not diff.is_empty and diff.area > 0.5:
                nested_ok = False
                msg = f"Layer {idx} overhangs Layer {idx + 1} by {diff.area:.1f} mm²."
                l_warnings.append(msg)
                if stack_mode == "strictly_nested":
                    stack_warnings.append(msg)
            glue_area = float(g.intersection(below).area)

        val, contours = validate_manufacturing(
            retained_geom=g,
            envelope_outer=envelope.outer_polygon,
            params=recipe.parameters,
            material_profile=recipe.material_profile,
            framed=framed,
            exact_outer_circle=exact_circle,
        )
        if not val.export_allowed:
            all_valid = False
        layers.append(
            LayerResult(
                index=idx,
                name=layer_names[i],
                thickness_mm=thickness,
                z_offset_mm=round((layer_count - idx) * thickness, 4),
                color=colors[i % len(colors)],
                visible=True,
                retained_geometry=g,
                contours=contours,
                geometry_hash=canonical_geometry_hash(contours),
                validation=val,
                registration_holes=reg_holes,
                nested_in_below=nested_ok,
                glue_overlap_area_mm2=glue_area,
                warnings=l_warnings,
                weave_lines=top_res.weave_lines if idx == 1 else [],
            )
        )

    total_thickness = round(layer_count * thickness, 4)
    return MultilayerStackResult(
        layer_count=layer_count,
        total_thickness_mm=total_thickness,
        stack_mode=stack_mode,
        envelope_bounds_mm=envelope.bounding_box_mm,
        layers=layers,
        stack_valid=all_valid,
        stack_warnings=stack_warnings,
    )
