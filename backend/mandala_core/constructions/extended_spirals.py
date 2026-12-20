"""Extended Spiral & Botanical constructions for Mandala Studio (8 families).

Implements:
- spiral_whorl: All 6 spiral families (archimedean, logarithmic, golden, fermat, hyperbolic, lituus)
- parastichy_lattice: Opposing Fibonacci (F_k, F_{k+1}) parastichy spiral lattice
- lotus_whorl: Recursive concentric lotus petal whorls
- pinecone_scales: Phyllotactic golden-angle overlapping pinecone scale lattice
- branching_veins: Dichotomous branching botanical leaf veins
- pythagoras_tree: Symmetric Pythagoras tree radial crown
- barnsley_ifs: Connected silhouette Barnsley-inspired affine fern fronds
- nested_teardrops: Recursively nested teardrop / paisley motifs
"""

from __future__ import annotations

import cmath
import math
from typing import Any

import numpy as np
from shapely.affinity import rotate
from shapely.geometry import Point, Polygon

from mandala_core.constructions.base import (
    ConstructionContext,
    ConstructionOutput,
    ConstructionSpec,
    orientation_turn,
    register_construction,
    safe_union,
)
from mandala_core.primitives import ring_band, stroke_polyline


def _xy(z: complex) -> tuple[float, float]:
    return (float(z.real), float(z.imag))


def _radial_spokes(r_in: float, r_out: float, count: int, width: float, offset_rad: float = 0.0) -> list[Any]:
    n = max(2, count)
    return [
        stroke_polyline(
            [
                (r_in * math.cos(offset_rad + 2.0 * math.pi * i / n), r_in * math.sin(offset_rad + 2.0 * math.pi * i / n)),
                (r_out * math.cos(offset_rad + 2.0 * math.pi * i / n), r_out * math.sin(offset_rad + 2.0 * math.pi * i / n)),
            ],
            width,
            quad_segs=3,
        )
        for i in range(n)
    ]


def _branching_depth(children: int, depth: int, most_branches: int = 600) -> int:
    """Generations that fit in the budget, so that a tree with many children stays complete on every side."""
    if children < 3:
        return depth
    return max(2, min(depth, int(math.log(most_branches) / math.log(children))))


def _fan(children: int) -> list[float]:
    """Directions of the children, from 1 (left) to -1 (right). Two children give the plain fork."""
    return [0.0] if children == 1 else [1.0 - 2.0 * i / (children - 1) for i in range(children)]


def _spiral_radius_fn(family: str, r0: float, r1: float, theta_max: float):
    """Return bounded r(u) for u in [0, 1] for all 6 canonical spiral families."""
    phi = (1.0 + math.sqrt(5.0)) * 0.5
    if family == "archimedean":
        return lambda u: r0 + (r1 - r0) * u
    if family == "logarithmic":
        ratio = max(1.05, r1 / max(r0, 1.0))
        b = math.log(ratio)
        return lambda u: r0 * math.exp(b * u)
    if family == "golden":
        # Golden spiral scaled cleanly across [r0, r1]
        turns = max(0.5, theta_max / (2.0 * math.pi))
        g_span = phi ** (4.0 * turns)
        return lambda u: r0 + (r1 - r0) * ((phi ** (4.0 * turns * u) - 1.0) / max(g_span - 1.0, 1e-6))
    if family == "fermat":
        return lambda u: r0 + (r1 - r0) * math.sqrt(max(0.0, u))
    if family == "hyperbolic":
        # r = c / (theta + theta0) bounded between r1 (at u=0) and r0 (at u=1)
        alpha = r1 / max(r0, 1.0) - 1.0
        return lambda u: r1 / (1.0 + max(0.05, alpha) * u)
    if family == "lituus":
        # r = c / sqrt(theta + theta0) bounded between r1 (at u=0) and r0 (at u=1)
        alpha = (r1 / max(r0, 1.0)) ** 2 - 1.0
        return lambda u: r1 / math.sqrt(1.0 + max(0.05, alpha) * u)
    return lambda u: r0 + (r1 - r0) * u


# ---------------------------------------------------------------------------
# 1. Spiral Whorl (All 6 Spiral Families)
# ---------------------------------------------------------------------------
def gen_spiral_whorl(ctx: ConstructionContext) -> ConstructionOutput:
    R = ctx.radius_mm * 0.94
    w = max(1.4, min(float(ctx.params.get("layout.ring_material_width_mm", 2.8)), R * 0.08))
    family = str(ctx.params.get("curvature.spiral_family", "logarithmic"))
    if ctx.coefficients.get("variant") in ("archimedean", "logarithmic", "golden", "fermat", "hyperbolic", "lituus"):
        family = str(ctx.coefficients["variant"])
    handedness = str(ctx.params.get("curvature.spiral_handedness", "alternating"))
    turns = max(0.35, min(2.5, abs(float(ctx.params.get("curvature.spiral_turns", 0.65))) or 0.65))
    order = max(4, min(24, int(ctx.params.get("symmetry.order", 10))))
    rings = max(1, min(3, int(ctx.params.get("layout.ring_count", 2))))
    r_core = max(R * 0.16, min(R * 0.45, float(ctx.params.get("layout.central_opening_mm", 14.0))))
    qsegs = 14 if ctx.draft else 36
    steps = 28 if ctx.draft else 64

    theta_max = 2.0 * math.pi * turns
    parts: list[Any] = [
        ring_band(0.0, 0.0, R, w * 1.08, quad_segs=qsegs),
        ring_band(0.0, 0.0, r_core, w, quad_segs=qsegs),
    ]
    lines: list[list[tuple[float, float]]] = []

    band_bounds = np.linspace(r_core, R, rings + 1)
    for b_idx in range(rings):
        r0 = float(band_bounds[b_idx])
        r1 = float(band_bounds[b_idx + 1])
        r_fn = _spiral_radius_fn(family, r0, r1, theta_max)
        if b_idx > 0:
            parts.append(ring_band(0.0, 0.0, r0, w * 0.9, quad_segs=qsegs))
        directions = (1.0, -1.0) if handedness == "alternating" else ((1.0,) if handedness == "counterclockwise" else (-1.0,))
        for dir_sgn in directions:
            base_arm: list[tuple[float, float]] = []
            for k in range(steps + 1):
                u = k / steps
                rad = r_fn(u)
                th = dir_sgn * theta_max * u
                base_arm.append((rad * math.cos(th), rad * math.sin(th)))
            arm_geom = stroke_polyline(base_arm, w * 0.85, closed=False, quad_segs=4)
            for i in range(order):
                parts.append(rotate(arm_geom, i * 360.0 / order + b_idx * (180.0 / order), origin=(0.0, 0.0)))
            lines.append(base_arm)

    return ConstructionOutput(solid=safe_union(parts), construction_lines=lines, effective_depth=rings)


# ---------------------------------------------------------------------------
# 2. Parastichy Lattice (Opposing Fibonacci Spirals)
# ---------------------------------------------------------------------------
def gen_parastichy_lattice(ctx: ConstructionContext) -> ConstructionOutput:
    R = ctx.radius_mm * 0.94
    w = max(1.4, min(float(ctx.params.get("layout.ring_material_width_mm", 2.4)), R * 0.08))
    depth = max(1, min(4, int(ctx.params.get("recursion.max_depth", 3))))
    fibs = [(5, 8), (8, 13), (13, 21), (21, 34)]
    idx = min(len(fibs) - 1, (0 if ctx.draft else depth - 1))
    f_cw, f_ccw = fibs[idx]
    r_core = max(R * 0.16, min(R * 0.35, float(ctx.params.get("layout.central_opening_mm", 12.0))))
    qsegs = 14 if ctx.draft else 36
    steps = 28 if ctx.draft else 60

    parts: list[Any] = [
        ring_band(0.0, 0.0, R, w * 1.1, quad_segs=qsegs),
        ring_band(0.0, 0.0, r_core, w, quad_segs=qsegs),
    ]
    ratio = math.log(R / r_core)

    for count, sgn, sweep in ((f_cw, 1.0, 0.52 * 2.0 * math.pi), (f_ccw, -1.0, 0.38 * 2.0 * math.pi)):
        pts = [
            (
                r_core * math.exp(ratio * (k / steps)) * math.cos(sgn * sweep * (k / steps)),
                r_core * math.exp(ratio * (k / steps)) * math.sin(sgn * sweep * (k / steps)),
            )
            for k in range(steps + 1)
        ]
        arm = stroke_polyline(pts, w * 0.82, closed=False, quad_segs=3)
        for i in range(count):
            parts.append(rotate(arm, i * 360.0 / count, origin=(0.0, 0.0)))

    return ConstructionOutput(solid=safe_union(parts), effective_depth=idx + 1)


# ---------------------------------------------------------------------------
# 3. Recursive Lotus Petal Whorls
# ---------------------------------------------------------------------------
def gen_lotus_whorl(ctx: ConstructionContext) -> ConstructionOutput:
    R = ctx.radius_mm * 0.94
    w = max(1.4, min(float(ctx.params.get("layout.ring_material_width_mm", 2.6)), R * 0.08))
    petals = max(4, min(20, int(ctx.params.get("motif.petal_count", 8))))
    whorls = max(2, min(5, int(ctx.params.get("layout.ring_count", 3))))
    sharpness = max(0.4, min(2.2, float(ctx.params.get("motif.tip_sharpness", 0.9))))
    qsegs = 14 if ctx.draft else 36
    n_t = 16 if ctx.draft else 32

    r_core = max(R * 0.14, float(ctx.params.get("layout.central_opening_mm", 10.0)) * 0.8)
    parts: list[Any] = [
        ring_band(0.0, 0.0, R, w * 1.08, quad_segs=qsegs),
        ring_band(0.0, 0.0, r_core, w * 0.95, quad_segs=qsegs),
    ]

    for tier in range(whorls):
        r_in = r_core + (R - r_core) * (tier / (whorls + 0.3)) * 0.65
        r_out = r_core + (R - r_core) * ((tier + 1.25) / (whorls + 0.25))
        r_out = min(R, r_out)
        half_ang = math.pi / petals * 0.92
        ts = np.linspace(0.0, 1.0, n_t)
        right_pts: list[tuple[float, float]] = []
        left_pts: list[tuple[float, float]] = []
        for tv in ts:
            t = float(tv)
            rad = r_in + (r_out - r_in) * t
            ang = half_ang * (math.sin(math.pi * t) ** sharpness)
            right_pts.append((rad * math.cos(ang), rad * math.sin(ang)))
            left_pts.append((rad * math.cos(-ang), rad * math.sin(-ang)))
        petal_poly = right_pts + left_pts[::-1]
        petal_band = stroke_polyline(petal_poly, w * 0.85, closed=True, quad_segs=4)
        mid_rib = stroke_polyline([(r_in, 0.0), (r_out, 0.0)], w * 0.68, quad_segs=3)
        unit = safe_union([petal_band, mid_rib])
        phase = tier * (180.0 / petals)
        for k in range(petals):
            angle = phase + k * 360.0 / petals
            turn = orientation_turn(ctx.params, angle, k)
            petal = rotate(unit, turn, origin=(0.5 * (r_in + r_out), 0.0)) if turn else unit
            parts.append(rotate(petal, angle, origin=(0.0, 0.0)))

    parts.extend(_radial_spokes(r_core, R, petals, w * 0.78))
    return ConstructionOutput(solid=safe_union(parts), effective_depth=whorls)


# ---------------------------------------------------------------------------
# 4. Phyllotactic Pinecone Scales
# ---------------------------------------------------------------------------
def gen_pinecone_scales(ctx: ConstructionContext) -> ConstructionOutput:
    R = ctx.radius_mm * 0.94
    w = max(1.4, min(float(ctx.params.get("layout.ring_material_width_mm", 2.4)), R * 0.08))
    n_scales = (42 if ctx.draft else min(110, 40 + int(ctx.params.get("recursion.max_depth", 3)) * 20))
    golden_angle = math.pi * (3.0 - math.sqrt(5.0))
    qsegs = 14 if ctx.draft else 32

    r_core = R * 0.14
    parts: list[Any] = [
        ring_band(0.0, 0.0, R, w * 1.08, quad_segs=qsegs),
        ring_band(0.0, 0.0, r_core, w * 0.9, quad_segs=qsegs),
    ]
    c_scale = (R * 0.88) / math.sqrt(max(n_scales, 1))

    centers: list[complex] = []
    for idx in range(1, n_scales + 1):
        r_c = r_core + (R * 0.92 - r_core) * math.sqrt(idx / n_scales)
        th = idx * golden_angle
        scale_w = max(w * 1.6, c_scale * 1.55 * (0.55 + 0.65 * (r_c / R)))
        scale_h = scale_w * 0.85
        u = cmath.rect(1.0, th)
        c = cmath.rect(r_c, th)
        centers.append(c)
        turn = orientation_turn(ctx.params, math.degrees(th), idx)
        if turn:
            u *= cmath.rect(1.0, math.radians(turn))
        # Pointed shield / pinecone scale outline
        p0 = c - u * (scale_h * 0.45)
        p1 = c + u * (scale_h * 0.15) + 1j * u * (scale_w * 0.55)
        p2 = c + u * (scale_h * 0.65)
        p3 = c + u * (scale_h * 0.15) - 1j * u * (scale_w * 0.55)
        parts.append(stroke_polyline([_xy(p0), _xy(p1), _xy(p2), _xy(p3)], w * 0.78, closed=True, quad_segs=3))

    # Connect scales along Fibonacci parastichy chains (step 8 & step 13) to central hub
    for i, c in enumerate(centers):
        if i >= 8:
            parts.append(stroke_polyline([_xy(centers[i - 8]), _xy(c)], w * 0.72, quad_segs=3))
        else:
            ang = cmath.phase(c)
            parts.append(stroke_polyline([(r_core * math.cos(ang), r_core * math.sin(ang)), _xy(c)], w * 0.72, quad_segs=3))

    parts.extend(_radial_spokes(r_core, R, 8, w * 0.8))
    clip_disk = Point(0.0, 0.0).buffer(R + w * 0.55, quad_segs=qsegs)
    solid = safe_union(parts).intersection(clip_disk)
    solid = safe_union([solid, ring_band(0.0, 0.0, R, w * 1.08, quad_segs=qsegs)])
    return ConstructionOutput(solid=solid, effective_depth=2)


# ---------------------------------------------------------------------------
# 5. Dichotomous Branching Botanical Veins
# ---------------------------------------------------------------------------
def gen_branching_veins(ctx: ConstructionContext) -> ConstructionOutput:
    R = ctx.radius_mm * 0.94
    w = max(1.4, min(float(ctx.params.get("layout.ring_material_width_mm", 2.6)), R * 0.08))
    order = max(4, min(16, int(ctx.params.get("symmetry.order", 8))))
    max_depth = min(3 if ctx.draft else 5, max(2, int(ctx.params.get("recursion.max_depth", 4))))
    branch_ang = math.radians(max(14.0, min(55.0, float(ctx.params.get("recursion.branch_angle_deg", 26.0)))))
    decay = max(0.55, min(0.84, float(ctx.params.get("recursion.length_decay", 0.72))))
    w_decay = max(0.70, min(0.95, float(ctx.params.get("recursion.width_decay", 0.82))))
    min_ext = max(float(ctx.params.get("recursion.min_child_extent_mm", 8.0)) * 0.6, 5.0)
    intensity = float(ctx.params.get("variation.intensity", 0.0))
    children = int(ctx.params.get("recursion.child_count", 2))
    max_depth = _branching_depth(children, max_depth)
    # More branches need a wider fork, or they would lie on top of each other
    spread = max(branch_ang, min(math.radians(80.0), branch_ang * (1.0 + 0.3 * (children - 2))))
    qsegs = 14 if ctx.draft else 32

    r_core = max(R * 0.14, float(ctx.params.get("layout.central_opening_mm", 8.0)) * 0.7)
    branch_parts: list[Any] = []
    lines: list[list[tuple[float, float]]] = []
    eff_depth = 0
    skipped = 0

    def grow(p0: complex, length: float, angle: float, width_cur: float, depth: int) -> None:
        nonlocal eff_depth, skipped
        if depth > max_depth or length < min_ext or len(branch_parts) >= ctx.max_nodes:
            skipped += 1
            return
        eff_depth = max(eff_depth, depth)
        p1 = p0 + cmath.rect(length, angle)
        branch_parts.append(stroke_polyline([_xy(p0), _xy(p1)], max(w * 0.55, width_cur), quad_segs=3))
        lines.append([_xy(p0), _xy(p1)])
        jit = (ctx.rng.uniform(-0.12, 0.12) * intensity) if intensity > 0.0 else 0.0
        for side in _fan(children):
            grow(p1, length * decay, angle + side * spread + jit, width_cur * w_decay, depth + 1)

    init_len = (R - r_core) * (1.0 - decay) / max(1.0 - (decay ** max_depth), 0.25) * 0.95
    grow(complex(r_core, 0.0), max(init_len, R * 0.28), 0.0, w, 1)
    master_sector = safe_union(branch_parts)

    parts: list[Any] = [
        ring_band(0.0, 0.0, R, w * 1.08, quad_segs=qsegs),
        ring_band(0.0, 0.0, r_core, w, quad_segs=qsegs),
    ]
    for k in range(order):
        parts.append(rotate(master_sector, k * 360.0 / order, origin=(0.0, 0.0)))
    parts.extend(_radial_spokes(r_core, R, order, w * 0.8))

    clip_disk = Point(0.0, 0.0).buffer(R + w * 0.55, quad_segs=qsegs)
    solid = safe_union(parts).intersection(clip_disk)
    solid = safe_union([solid, ring_band(0.0, 0.0, R, w * 1.08, quad_segs=qsegs)])
    return ConstructionOutput(solid=solid, construction_lines=lines, effective_depth=eff_depth, skipped_branches=skipped)


# ---------------------------------------------------------------------------
# 6. Symmetric Pythagoras Tree Radial Crown
# ---------------------------------------------------------------------------
def gen_pythagoras_tree(ctx: ConstructionContext) -> ConstructionOutput:
    R = ctx.radius_mm * 0.94
    w = max(1.4, min(float(ctx.params.get("layout.ring_material_width_mm", 2.2)), R * 0.07))
    order = max(4, min(8, int(ctx.params.get("symmetry.order", 6))))
    max_depth = min(3 if ctx.draft else 5, max(2, int(ctx.params.get("recursion.max_depth", 4))))
    min_ext = max(float(ctx.params.get("recursion.min_child_extent_mm", 8.0)) * 0.65, 5.0)
    tilt_deg = max(25.0, min(65.0, float(ctx.params.get("recursion.branch_angle_deg", 45.0))))
    alpha = math.radians(tilt_deg)
    children = int(ctx.params.get("recursion.child_count", 2))
    max_depth = _branching_depth(children, max_depth)
    qsegs = 14 if ctx.draft else 32

    # Central regular polygon hub
    base_side = R * 0.26
    r_poly = base_side / (2.0 * math.sin(math.pi / order))
    tree_parts: list[Any] = []
    eff_depth = 0
    skipped = 0

    def add_square(p0: complex, p1: complex, depth: int) -> None:
        nonlocal eff_depth, skipped
        v = p1 - p0
        side = abs(v)
        if depth > max_depth or side < min_ext or len(tree_parts) >= ctx.max_nodes:
            skipped += 1
            return
        eff_depth = max(eff_depth, depth)
        perp = 1j * v  # outward normal (CCW square above base edge p0->p1)
        p2 = p1 + perp
        p3 = p0 + perp
        if max(abs(p0), abs(p1), abs(p2), abs(p3)) > R * 1.02:
            skipped += 1
            return
        tree_parts.append(stroke_polyline([_xy(p0), _xy(p1), _xy(p2), _xy(p3)], max(w * 0.65, side * 0.14), closed=True, quad_segs=3))
        if children != 2:
            # Any other number of squares stands on an arch over the top edge; a single one is a smaller copy on top
            if children == 1:
                inset = 0.14 * (p2 - p3)
                add_square(p3 + inset, p2 - inset, depth + 1)
                return
            middle, half = 0.5 * (p3 + p2), 0.5 * (p2 - p3)
            arch = [middle + half * cmath.rect(1.0, math.pi * (1.0 - i / children)) for i in range(children + 1)]
            for a, b in zip(arch, arch[1:]):
                add_square(a, b, depth + 1)
            return
        # Apex of right triangle on top edge p3 -> p2
        top_v = p2 - p3
        apex = p3 + top_v * (math.cos(alpha) * cmath.exp(1j * alpha))
        add_square(p3, apex, depth + 1)
        add_square(apex, p2, depth + 1)

    hub_pts = [cmath.rect(r_poly, 2.0 * math.pi * i / order - math.pi / order) for i in range(order)]
    add_square(hub_pts[1], hub_pts[0], 1)  # outward normal points radially outward
    crown_sector = safe_union(tree_parts)

    parts: list[Any] = [
        ring_band(0.0, 0.0, R, w * 1.1, quad_segs=qsegs),
        stroke_polyline([_xy(p) for p in hub_pts], w * 1.0, closed=True, quad_segs=3),
    ]
    for k in range(order):
        parts.append(rotate(crown_sector, k * 360.0 / order, origin=(0.0, 0.0)))
    parts.extend(_radial_spokes(r_poly * 0.85, R, order, w * 0.82))
    clip_disk = Point(0.0, 0.0).buffer(R + w * 0.55, quad_segs=qsegs)
    solid = safe_union(parts).intersection(clip_disk)
    solid = safe_union([solid, ring_band(0.0, 0.0, R, w * 1.1, quad_segs=qsegs)])
    return ConstructionOutput(solid=solid, effective_depth=eff_depth, skipped_branches=skipped)


# ---------------------------------------------------------------------------
# 7. Connected Silhouette Barnsley-Inspired Fern Fronds
# ---------------------------------------------------------------------------
def gen_barnsley_ifs(ctx: ConstructionContext) -> ConstructionOutput:
    R = ctx.radius_mm * 0.94
    w = max(1.4, min(float(ctx.params.get("layout.ring_material_width_mm", 2.2)), R * 0.07))
    order = max(4, min(12, int(ctx.params.get("symmetry.order", 6))))
    max_depth = min(3 if ctx.draft else 4, max(2, int(ctx.params.get("recursion.max_depth", 3))))
    intensity = float(ctx.params.get("variation.intensity", 0.0))
    qsegs = 14 if ctx.draft else 32

    children = int(ctx.params.get("recursion.child_count", 2))
    if children > 2:
        max_depth = min(max_depth, 3 if children == 3 else 2)  # denser ferns would close up into solid leaves
    r_core = max(R * 0.14, float(ctx.params.get("layout.central_opening_mm", 8.0)) * 0.7)
    frond_len = R - r_core
    frond_parts: list[Any] = []
    eff_depth = 0

    def build_frond(p0: complex, length: float, angle: float, curl: float, depth: int) -> None:
        nonlocal eff_depth
        if depth > max_depth or length < max(w * 2.2, 5.0) or len(frond_parts) >= ctx.max_nodes:
            return
        eff_depth = max(eff_depth, depth)
        segs = 5 if depth == 1 else 4
        spine: list[complex] = [p0]
        cur = p0
        cur_ang = angle
        step_len = length / segs
        for s in range(segs):
            cur_ang += curl * 0.14
            cur = cur + cmath.rect(step_len, cur_ang)
            spine.append(cur)
        frond_parts.append(stroke_polyline([_xy(z) for z in spine], max(w * 0.65, w * (0.95 ** depth)), quad_segs=3))

        # Opposite pinnae along the rachis (Barnsley-style contractions)
        for s_idx in range(1, segs):
            t_pos = s_idx / segs
            p_node = spine[s_idx]
            pinna_len = length * (0.42 * (1.0 - 0.55 * t_pos))
            if pinna_len < w * 1.6:
                continue
            # One child alternates between the sides of the stem; two are a pair
            for side in [(-1.0) ** s_idx] if children == 1 else [-direction for direction in _fan(children)]:
                jit = (ctx.rng.uniform(-0.08, 0.08) * intensity) if intensity > 0.0 else 0.0
                if depth < max_depth:
                    build_frond(p_node, pinna_len, angle + side * 1.02 + jit, side * 0.25, depth + 1)
                elif children < 4 or abs(side) == 1.0:
                    tip = p_node + cmath.rect(pinna_len, angle + side * 1.02)
                    frond_parts.append(stroke_polyline([_xy(p_node), _xy(tip)], max(w * 0.58, 1.5), quad_segs=3))

    build_frond(complex(r_core, 0.0), frond_len, 0.0, 0.12, 1)
    master_frond = safe_union(frond_parts)

    parts: list[Any] = [
        ring_band(0.0, 0.0, R, w * 1.08, quad_segs=qsegs),
        ring_band(0.0, 0.0, r_core, w * 0.95, quad_segs=qsegs),
    ]
    for k in range(order):
        parts.append(rotate(master_frond, k * 360.0 / order, origin=(0.0, 0.0)))
    parts.extend(_radial_spokes(r_core, R, order, w * 0.78))

    clip_disk = Point(0.0, 0.0).buffer(R + w * 0.55, quad_segs=qsegs)
    solid = safe_union(parts).intersection(clip_disk)
    solid = safe_union([solid, ring_band(0.0, 0.0, R, w * 1.08, quad_segs=qsegs)])
    return ConstructionOutput(solid=solid, effective_depth=eff_depth)


# ---------------------------------------------------------------------------
# 8. Recursively Nested Teardrop Motifs
# ---------------------------------------------------------------------------
def gen_nested_teardrops(ctx: ConstructionContext) -> ConstructionOutput:
    R = ctx.radius_mm * 0.94
    w = max(1.4, min(float(ctx.params.get("layout.ring_material_width_mm", 2.5)), R * 0.08))
    order = max(4, min(16, int(ctx.params.get("symmetry.order", 8))))
    nest_depth = max(2, min(4 if ctx.draft else 6, int(ctx.params.get("recursion.max_depth", 4))))
    scale_ratio = max(0.55, min(0.84, float(ctx.params.get("recursion.child_scale_ratio", 0.72))))
    qsegs = 14 if ctx.draft else 32
    n_pts = 28 if ctx.draft else 60

    r_core = max(R * 0.16, float(ctx.params.get("layout.central_opening_mm", 10.0)) * 0.8)
    ts = np.linspace(0.0, 2.0 * math.pi, n_pts, endpoint=False)

    # Master teardrop pointing radially outward along +x
    spoke = stroke_polyline([(r_core, 0.0), (R, 0.0)], w * 0.8, quad_segs=3)
    teardrop_parts: list[Any] = []
    max_len = R - r_core
    max_half_w = R * math.sin(math.pi / order) * 0.82

    for d in range(nest_depth):
        f = scale_ratio ** d
        cur_len = max_len * f
        cur_w = max_half_w * f
        if cur_w < w * 1.4:
            break
        # Parametric teardrop: x from tip at r_core + cur_len inward, smooth rounded outer bulb
        pts = []
        for tv in ts:
            t = float(tv)
            u = 0.5 * (1.0 - math.cos(t))  # 0 at tip (r_core), 1 at outer dome
            x = r_core + cur_len * u
            y = cur_w * math.sin(t) * (math.sin(0.5 * t) ** 0.7)
            pts.append((x, y))
        teardrop_parts.append(stroke_polyline(pts, w * max(0.65, 1.0 - 0.08 * d), closed=True, quad_segs=4))

    motif = safe_union(teardrop_parts)
    parts: list[Any] = [
        ring_band(0.0, 0.0, R, w * 1.08, quad_segs=qsegs),
        ring_band(0.0, 0.0, r_core, w, quad_segs=qsegs),
    ]
    for k in range(order):
        angle = k * 360.0 / order
        turn = orientation_turn(ctx.params, angle, k)
        turned = rotate(motif, turn, origin=(0.5 * (r_core + R), 0.0)) if turn else motif
        parts.append(rotate(safe_union([spoke, turned]), angle, origin=(0.0, 0.0)))

    return ConstructionOutput(solid=safe_union(parts), effective_depth=nest_depth)


def register_extended_spirals() -> None:
    specs = [
        ConstructionSpec(
            "spiral_whorl", "Spiral Whorl (6 Analytic Families)", "spiral_botanical", "extended",
            "Supports archimedean, logarithmic, golden, fermat, hyperbolic r=a/(t+t0), and lituus r=a/sqrt(t+t0).",
            "Cyclic C_n / Alternating", ("primary_layout", "motif", "inlay"), 1.2, "Finite angular sweep & ring count",
            gen_spiral_whorl, variants=("logarithmic", "archimedean", "golden", "fermat", "hyperbolic", "lituus"),
        ),
        ConstructionSpec(
            "parastichy_lattice", "Fibonacci Parastichy Lattice", "spiral_botanical", "extended",
            "Opposing (F_k, F_{k+1}) Fibonacci logarithmic spiral lattice forming botanical diamond cells.",
            "Cyclic C_Fk / C_Fk+1", ("primary_layout", "infill"), 1.4, "Fibonacci pair cap (21, 34)",
            gen_parastichy_lattice, variants=("parastichy_8_13", "parastichy_13_21"),
        ),
        ConstructionSpec(
            "lotus_whorl", "Recursive Lotus Petal Whorls", "spiral_botanical", "extended",
            "Concentric staggered whorls of pointed lotus petals theta = A*sin^p(pi*t).",
            "Dihedral D_n", ("primary_layout", "motif"), 1.3, "Whorl tier count",
            gen_lotus_whorl, variants=("staggered_lotus",),
        ),
        ConstructionSpec(
            "pinecone_scales", "Phyllotactic Pinecone Scales", "spiral_botanical", "extended",
            "Vogel golden-angle spiral centers theta_n = n*pi*(3-sqrt(5)) with overlapping scale arches.",
            "Spiral parastichy", ("primary_layout", "infill"), 1.5, "Scale count cap",
            gen_pinecone_scales, variants=("pinecone_golden",),
        ),
        ConstructionSpec(
            "branching_veins", "Dichotomous Branching Veins", "spiral_botanical", "extended",
            "Recursive dichotomous botanical vein bifurcation with length & width decay across radial sectors.",
            "Dihedral D_n", ("primary_layout", "motif", "recursive_child"), 1.5, "Max depth <= 5 & min branch length",
            gen_branching_veins, variants=("dichotomous_leaf",),
        ),
        ConstructionSpec(
            "pythagoras_tree", "Pythagoras Tree Radial Crown", "spiral_botanical", "extended",
            "Symmetric right-triangle square branching crown replicated radially around a central polygon.",
            "Dihedral D_n", ("primary_layout", "recursive_child"), 1.6, "Max depth <= 5 & min square extent",
            gen_pythagoras_tree, variants=("radial_pythagoras",),
        ),
        ConstructionSpec(
            "barnsley_ifs", "Barnsley-Inspired Fern Fronds", "spiral_botanical", "extended",
            "Connected affine recursive fern frond silhouettes arranged radially without disconnected dust.",
            "Cyclic C_n / Dihedral D_n", ("primary_layout", "motif"), 1.6, "Max depth <= 4 & min pinna length",
            gen_barnsley_ifs, variants=("connected_fern_crown",),
        ),
        ConstructionSpec(
            "nested_teardrops", "Recursively Nested Teardrops", "spiral_botanical", "extended",
            "Concentric scaled teardrop curves anchored radially between central hub and outer border.",
            "Dihedral D_n", ("primary_layout", "motif"), 1.2, "Nesting depth & min width",
            gen_nested_teardrops, variants=("paisley_whorl",),
        ),
    ]
    for s in specs:
        register_construction(s)
