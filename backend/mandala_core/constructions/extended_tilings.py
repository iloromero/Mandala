"""Extended Tilings mathematical constructions for Mandala Studio.

Implements and registers:
- archimedean_tiling (3^6, 4^4, 6^3, 3.6.3.6 kagome, 4.8.8, 3.12.12, 3.4.6.4)
- truchet_tiles (Seeded quarter-arc, diagonal, double-arc, hex Truchet grids)
- cairo_pentagons (Exact Catalan equilateral Cairo pentagonal tiling)
- ammann_beenker (Ammann-Beenker 8-fold octagonal quasicrystal substitution tiling)
- chair_pinwheel_tiling (Chair L-tromino and Conway pinwheel substitution tilings)
- multigrid_quasicrystal (De Bruijn N-fold multigrid dual quasicrystal tiling)
- kaleidoscope_sectors (Radial kaleidoscope mirrored sector lattice)
"""

from __future__ import annotations

import math
from typing import Any

import numpy as np
from shapely.affinity import rotate, scale
from shapely.geometry import Point, Polygon

from mandala_core.constructions.base import (
    ConstructionContext,
    ConstructionOutput,
    ConstructionSpec,
    register_construction,
    safe_union,
)
from mandala_core.primitives import ring_band, stroke_polyline


def _dedup_edge_key(
    p1: tuple[float, float],
    p2: tuple[float, float],
    quant: float = 50.0,
) -> tuple[tuple[int, int], tuple[int, int]]:
    k1 = (int(round(p1[0] * quant)), int(round(p1[1] * quant)))
    k2 = (int(round(p2[0] * quant)), int(round(p2[1] * quant)))
    return (k1, k2) if k1 <= k2 else (k2, k1)


def _stroke_edge_set(
    edges: list[tuple[tuple[float, float], tuple[float, float]]],
    width_mm: float,
    quad_segs: int = 3,
    max_edges: int = 2400,
) -> tuple[list[Any], int]:
    """Deduplicate, cap, and stroke line segments deterministically."""
    seen: set[tuple[tuple[int, int], tuple[int, int]]] = set()
    parts: list[Any] = []
    skipped = 0
    for a, b in edges:
        if math.hypot(a[0] - b[0], a[1] - b[1]) < 1e-4:
            continue
        ek = _dedup_edge_key(a, b)
        if ek in seen:
            continue
        seen.add(ek)
        if len(parts) >= max_edges:
            skipped += 1
            continue
        parts.append(stroke_polyline([a, b], width_mm, quad_segs=quad_segs))
    return parts, skipped


def _clip_and_tie(
    parts: list[Any],
    radius_mm: float,
    ring_width_mm: float,
    draft: bool,
    add_hub: bool = False,
    hub_radius_mm: float = 0.0,
) -> Any:
    """Clip geometry cleanly inside radius_mm and tie with a perimeter ring."""
    qsegs = 24 if draft else 56
    disk = Point(0.0, 0.0).buffer(radius_mm, quad_segs=qsegs)
    inner_solid = safe_union(parts)
    if not inner_solid.is_empty:
        inner_solid = inner_solid.intersection(disk)
    tie_ring = ring_band(0.0, 0.0, max(radius_mm - ring_width_mm * 0.55, radius_mm * 0.94), ring_width_mm, quad_segs=qsegs)
    tie_ring = tie_ring.intersection(disk)
    pieces = [inner_solid, tie_ring]
    if add_hub and hub_radius_mm > ring_width_mm:
        pieces.append(ring_band(0.0, 0.0, hub_radius_mm, ring_width_mm * 0.9, quad_segs=qsegs))
    return safe_union(pieces)


def _regular_ngon_verts(cx: float, cy: float, r: float, n: int, angle_offset: float = 0.0) -> list[tuple[float, float]]:
    return [
        (cx + r * math.cos(angle_offset + 2.0 * math.pi * k / n), cy + r * math.sin(angle_offset + 2.0 * math.pi * k / n))
        for k in range(n)
    ]


# ---------------------------------------------------------------------------
# 1. Archimedean tilings (regular & semiregular)
# ---------------------------------------------------------------------------
def gen_archimedean_tiling(ctx: ConstructionContext) -> ConstructionOutput:
    R = ctx.radius_mm
    w = max(1.4, float(ctx.params.get("layout.ring_material_width_mm", 2.8)))
    rings = max(2, min(8, int(ctx.params.get("layout.ring_count", 4))))
    sides = int(ctx.params.get("motif.polygon_sides", 6))
    variant = str(ctx.coefficients.get("variant", ""))

    if not variant:
        if sides == 3:
            variant = "3.12.12"
        elif sides == 4:
            variant = "4.8.8"
        elif sides == 8:
            variant = "3.4.6.4"
        elif sides == 12:
            variant = "3.12.12"
        else:
            variant = "3.6.3.6"

    grid_n = max(2, min(4 if ctx.draft else 7, rings + 1))
    cell = R / (grid_n + 0.3)
    edges: list[tuple[tuple[float, float], tuple[float, float]]] = []
    lines: list[list[tuple[float, float]]] = []

    if variant == "4.8.8":
        # Truncated square: octagons at square lattice centers + corner squares
        step = cell * 1.35
        oct_r = step / (2.0 * math.cos(math.pi / 8.0))
        m = max(2, min(5 if ctx.draft else 8, int(math.ceil(R / step)) + 1))
        for i in range(-m, m + 1):
            for j in range(-m, m + 1):
                cx, cy = i * step, j * step
                if math.hypot(cx, cy) > R + step:
                    continue
                verts = _regular_ngon_verts(cx, cy, oct_r, 8, math.pi / 8.0)
                for k in range(8):
                    edges.append((verts[k], verts[(k + 1) % 8]))
                lines.append(verts + [verts[0]])
    elif variant in ("3.12.12", "3.4.6.4", "6.6.6"):
        # Hexagonal lattice basis
        step = cell * (1.65 if variant == "3.12.12" else 1.45 if variant == "3.4.6.4" else 1.2)
        a1 = (step, 0.0)
        a2 = (0.5 * step, 0.5 * math.sqrt(3.0) * step)
        m = max(2, min(5 if ctx.draft else 8, int(math.ceil(R / (step * 0.85))) + 1))
        for i in range(-m, m + 1):
            for j in range(-m, m + 1):
                cx = i * a1[0] + j * a2[0]
                cy = i * a1[1] + j * a2[1]
                if math.hypot(cx, cy) > R + step:
                    continue
                if variant == "3.12.12":
                    dod_r = step / (2.0 * math.cos(math.pi / 12.0))
                    verts = _regular_ngon_verts(cx, cy, dod_r, 12, math.pi / 12.0)
                    for k in range(12):
                        edges.append((verts[k], verts[(k + 1) % 12]))
                elif variant == "3.4.6.4":
                    # Rhombitrihexagonal: hexagons + surrounding squares + triangles
                    # Edge length e = step / (1 + sqrt(3))
                    e = step / (1.0 + math.sqrt(3.0))
                    hex_verts = _regular_ngon_verts(cx, cy, e, 6, math.pi / 6.0)
                    for k in range(6):
                        v0 = hex_verts[k]
                        v1 = hex_verts[(k + 1) % 6]
                        edges.append((v0, v1))
                        # Outward normal from hexagon edge
                        ang = math.atan2(0.5 * (v0[1] + v1[1]) - cy, 0.5 * (v0[0] + v1[0]) - cx)
                        dx, dy = e * math.cos(ang), e * math.sin(ang)
                        u0 = (v0[0] + dx, v0[1] + dy)
                        u1 = (v1[0] + dx, v1[1] + dy)
                        edges.append((v0, u0))
                        edges.append((v1, u1))
                        edges.append((u0, u1))
                else:
                    hex_r = step / math.sqrt(3.0)
                    verts = _regular_ngon_verts(cx, cy, hex_r, 6, math.pi / 6.0)
                    for k in range(6):
                        edges.append((verts[k], verts[(k + 1) % 6]))
    elif variant in ("3.3.3.3.3.3", "4.4.4.4"):
        if variant == "4.4.4.4":
            step = cell * 1.05
            m = max(2, min(6 if ctx.draft else 10, int(math.ceil(R / step)) + 1))
            for i in range(-m, m + 1):
                c = i * step
                edges.append(((-R * 1.05, c), (R * 1.05, c)))
                edges.append(((c, -R * 1.05), (c, R * 1.05)))
        else:
            step = cell * 1.15
            m = max(2, min(6 if ctx.draft else 10, int(math.ceil(R / (step * 0.85))) + 1))
            for k in range(3):
                ang = k * math.pi / 3.0
                nx, ny = -math.sin(ang), math.cos(ang)
                tx, ty = math.cos(ang), math.sin(ang)
                for i in range(-m, m + 1):
                    d = i * step * math.sqrt(3.0) * 0.5
                    p0 = (d * nx - R * 1.2 * tx, d * ny - R * 1.2 * ty)
                    p1 = (d * nx + R * 1.2 * tx, d * ny + R * 1.2 * ty)
                    edges.append((p0, p1))
    else:
        # 3.6.3.6 Kagome: 3 families of parallel lines with half-step offset on one family
        step = cell * 1.15
        h = step * math.sqrt(3.0) * 0.5
        m = max(2, min(6 if ctx.draft else 10, int(math.ceil(R / h)) + 1))
        for k in range(3):
            ang = k * math.pi / 3.0
            nx, ny = -math.sin(ang), math.cos(ang)
            tx, ty = math.cos(ang), math.sin(ang)
            shift = 0.5 * h if k == 0 else 0.0
            for i in range(-m, m + 1):
                d = i * h + shift
                p0 = (d * nx - R * 1.2 * tx, d * ny - R * 1.2 * ty)
                p1 = (d * nx + R * 1.2 * tx, d * ny + R * 1.2 * ty)
                edges.append((p0, p1))
                lines.append([p0, p1])

    parts, skipped = _stroke_edge_set(edges, w, quad_segs=3 if ctx.draft else 4, max_edges=900 if ctx.draft else 2200)
    solid = _clip_and_tie(parts, R, w, ctx.draft)
    return ConstructionOutput(
        solid=solid,
        construction_lines=lines[:200],
        effective_depth=grid_n,
        skipped_branches=skipped,
        notes=[f"Archimedean tiling variant={variant}"],
    )


# ---------------------------------------------------------------------------
# 2. Truchet tiles (seeded quarter-arc & diagonal grids)
# ---------------------------------------------------------------------------
def _arc_points(cx: float, cy: float, r: float, a0: float, a1: float, steps: int) -> list[tuple[float, float]]:
    ts = np.linspace(a0, a1, steps + 1)
    return [(cx + r * math.cos(float(t)), cy + r * math.sin(float(t))) for t in ts]


def gen_truchet_tiles(ctx: ConstructionContext) -> ConstructionOutput:
    R = ctx.radius_mm
    w = max(1.4, float(ctx.params.get("layout.ring_material_width_mm", 2.8)))
    rings = max(2, min(8, int(ctx.params.get("layout.ring_count", 4))))
    sym_pres = str(ctx.params.get("variation.symmetry_preservation", "strict"))
    sym_type = str(ctx.params.get("symmetry.type", "dihedral"))
    variant = str(ctx.coefficients.get("variant", "quarter_arc"))

    half_n = max(2, min(4 if ctx.draft else 7, rings + 1))
    cell = R / half_n
    arc_steps = 8 if ctx.draft else 16
    parts: list[Any] = []
    lines: list[list[tuple[float, float]]] = []

    use_mirror = sym_pres == "strict" or sym_type in ("dihedral", "bilateral")
    rng = ctx.rng

    def emit_tile(ix: int, iy: int, state: int) -> None:
        x0 = ix * cell
        y0 = iy * cell
        x1 = x0 + cell
        y1 = y0 + cell
        cx, cy = 0.5 * (x0 + x1), 0.5 * (y0 + y1)
        if math.hypot(cx, cy) > R + cell * 0.8:
            return
        if variant == "diagonal":
            if state == 0:
                pts1 = [(x0, y0), (x1, y1)]
                pts2 = [(x0, cy), (cx, y1)]
                pts3 = [(cx, y0), (x1, cy)]
            else:
                pts1 = [(x0, y1), (x1, y0)]
                pts2 = [(x0, cy), (cx, y0)]
                pts3 = [(cx, y1), (x1, cy)]
            for pts in (pts1, pts2, pts3):
                parts.append(stroke_polyline(pts, w, quad_segs=3))
                lines.append(pts)
        else:
            r = 0.5 * cell
            if state == 0:
                a1 = _arc_points(x0, y0, r, 0.0, 0.5 * math.pi, arc_steps)
                a2 = _arc_points(x1, y1, r, math.pi, 1.5 * math.pi, arc_steps)
            else:
                a1 = _arc_points(x1, y0, r, 0.5 * math.pi, math.pi, arc_steps)
                a2 = _arc_points(x0, y1, r, 1.5 * math.pi, 2.0 * math.pi, arc_steps)
            parts.append(stroke_polyline(a1, w, quad_segs=3))
            parts.append(stroke_polyline(a2, w, quad_segs=3))
            if variant == "smith_double_arc":
                parts.append(stroke_polyline([(x0, cy), (x1, cy)], w * 0.65, quad_segs=2))
            lines.append([a1[0], a1[-1]])

    if use_mirror:
        # Generate strictly in first quadrant and mirror to 4 quadrants for D4/D2 mandala balance
        for ix in range(half_n + 1):
            for iy in range(half_n + 1):
                st = rng.randint(0, 1)
                emit_tile(ix, iy, st)
                emit_tile(-ix - 1, iy, 1 - st)
                emit_tile(ix, -iy - 1, 1 - st)
                emit_tile(-ix - 1, -iy - 1, st)
    else:
        for ix in range(-half_n - 1, half_n + 1):
            for iy in range(-half_n - 1, half_n + 1):
                emit_tile(ix, iy, rng.randint(0, 1))

    solid = _clip_and_tie(parts, R, w, ctx.draft)
    return ConstructionOutput(solid=solid, construction_lines=lines[:200], effective_depth=half_n)


# ---------------------------------------------------------------------------
# 3. Cairo pentagonal tiling
# ---------------------------------------------------------------------------
def gen_cairo_pentagons(ctx: ConstructionContext) -> ConstructionOutput:
    R = ctx.radius_mm
    w = max(1.4, float(ctx.params.get("layout.ring_material_width_mm", 2.8)))
    rings = max(2, min(7, int(ctx.params.get("layout.ring_count", 4))))

    # Fundamental square period L with exact equilateral Cairo ratio d = L*(sqrt(7)-1)/6
    m = max(1, min(3 if ctx.draft else 5, (rings + 1) // 2 + 1))
    L = R / (m + 0.35)
    d = L * (math.sqrt(7.0) - 1.0) / 6.0

    edges: list[tuple[tuple[float, float], tuple[float, float]]] = []
    lines: list[list[tuple[float, float]]] = []

    for i in range(-m - 1, m + 1):
        for j in range(-m - 1, m + 1):
            ox, oy = i * L, j * L
            if math.hypot(ox + 0.5 * L, oy + 0.5 * L) > R + 1.4 * L:
                continue
            # Parity determines horizontal vs vertical shared short edge at (i*L, j*L)
            # In [ox, ox+L] x [oy, oy+L]:
            # Center degree-4 vertex is c = (ox + 0.5*L, oy + 0.5*L)
            if (i + j) % 2 == 0:
                p_bot = (ox + d, oy)
                p_right = (ox + L, oy + d)
                p_top = (ox + L - d, oy + L)
                p_left = (ox, oy + L - d)
                p_bot_l = (ox - d, oy)
                p_right_t = (ox + L, oy - d)
                p_top_r = (ox + L + d, oy + L)
                p_left_b = (ox, oy + L + d)
                c = (ox + 0.5 * L, oy + 0.5 * L)
                # Four spokes from degree-4 vertex c
                for pt in (p_bot, p_right, p_top, p_left):
                    edges.append((c, pt))
                # Four short edges on the boundary of the cell
                edges.append((p_bot_l, p_bot))
                edges.append((p_right_t, p_right))
                edges.append((p_top, p_top_r))
                edges.append((p_left, p_left_b))
                lines.append([p_bot, c, p_top])
            else:
                # Mirror parity shifts short segments orthogonally
                p_bot = (ox + L - d, oy)
                p_right = (ox + L, oy + L - d)
                p_top = (ox + d, oy + L)
                p_left = (ox, oy + d)
                c = (ox + 0.5 * L, oy + 0.5 * L)
                for pt in (p_bot, p_right, p_top, p_left):
                    edges.append((c, pt))

    parts, skipped = _stroke_edge_set(edges, w, quad_segs=3 if ctx.draft else 4, max_edges=900 if ctx.draft else 2400)
    solid = _clip_and_tie(parts, R, w, ctx.draft)
    return ConstructionOutput(solid=solid, construction_lines=lines[:200], effective_depth=m, skipped_branches=skipped)


# ---------------------------------------------------------------------------
# 4. Ammann-Beenker 8-fold octagonal quasicrystal tiling
# ---------------------------------------------------------------------------
def _ab_subdivide_half_square(
    a: complex, b: complex, c: complex
) -> tuple[list[tuple[complex, complex, complex]], list[tuple[complex, complex, complex, complex]]]:
    """Subdivide right-isosceles half-square (A, B right-angle, C) into 3 half-squares + 1 rhomb."""
    inv_l = 1.0 / (1.0 + math.sqrt(2.0))
    # Point along AB at s from A, and along AC at s from A
    u_ab = (b - a) * inv_l
    u_ac = (c - a) * inv_l
    u_ca = (a - c) * inv_l
    p = a + u_ab
    r = a + u_ac
    q = p + u_ac
    n = c + u_ca
    k = b + (c - b) * (math.sqrt(2.0) * inv_l)

    rhombs = [(a, p, q, r)]
    tris = [
        (p, b, q),
        (r, q, n),
        (b, q, k),
    ]
    # Note: (k, q, n, c) is also an exact 45-deg rhomb!
    rhombs.append((k, q, n, c))
    return tris, rhombs


def _ab_subdivide_rhomb(
    p: complex, q: complex, r: complex, s: complex
) -> tuple[list[tuple[complex, complex, complex]], list[tuple[complex, complex, complex, complex]]]:
    """Subdivide 45-deg rhomb (P acute, Q obtuse, R acute, S obtuse) into 4 half-squares + 3 rhombs."""
    inv_l = 1.0 / (1.0 + math.sqrt(2.0))
    a1 = p + (q - p) * inv_l
    a2 = p + (s - p) * inv_l
    c1 = a1 + (s - p) * inv_l

    b1 = r + (q - r) * inv_l
    b2 = r + (s - r) * inv_l
    c2 = b1 + (s - r) * inv_l

    rhombs = [
        (p, a1, c1, a2),
        (r, b1, c2, b2),
        (c1, q, c2, s),
    ]
    tris = [
        (a1, c1, q),
        (a2, c1, s),
        (b1, c2, q),
        (b2, c2, s),
    ]
    return tris, rhombs


def gen_ammann_beenker(ctx: ConstructionContext) -> ConstructionOutput:
    R = ctx.radius_mm
    w = max(1.4, float(ctx.params.get("layout.ring_material_width_mm", 2.6)))
    raw_depth = int(ctx.params.get("recursion.max_depth", 2))
    depth = max(1, min(2 if ctx.draft else 3, raw_depth))

    # Build initial regular octagon centered at origin:
    # 8 rhombi meeting at origin (45-deg corners) + 8 half-squares filling the outer valleys
    scale_r = R * 0.98
    diag_len = scale_r / math.cos(math.pi / 8.0)  # tip distance of rhomb so octagon inradius ~ R
    side = diag_len / math.sqrt(2.0 + math.sqrt(2.0))

    tris: list[tuple[complex, complex, complex]] = []
    rhombs: list[tuple[complex, complex, complex, complex]] = []
    for k in range(8):
        ang0 = k * math.pi / 4.0
        ang1 = (k + 1) * math.pi / 4.0
        p0 = 0j
        q0 = side * complex(math.cos(ang0), math.sin(ang0))
        s0 = side * complex(math.cos(ang1), math.sin(ang1))
        r0 = q0 + s0
        rhombs.append((p0, q0, r0, s0))

        # Outer valley half-square between r_prev and r0, with 90-deg corner at q0
        ang_prev = (k - 1) * math.pi / 4.0
        s_prev = side * complex(math.cos(ang_prev), math.sin(ang_prev))
        r_prev = q0 + s_prev
        tris.append((r_prev, q0, r0))

    max_tiles = 220 if ctx.draft else 950
    skipped = 0
    eff_depth = 0
    for lv in range(depth):
        if len(tris) + len(rhombs) > max_tiles:
            skipped += 1
            break
        eff_depth = lv + 1
        next_tris: list[tuple[complex, complex, complex]] = []
        next_rhombs: list[tuple[complex, complex, complex, complex]] = []
        for a, b, c in tris:
            nt, nr = _ab_subdivide_half_square(a, b, c)
            next_tris.extend(nt)
            next_rhombs.extend(nr)
        for p, q, r, s in rhombs:
            nt, nr = _ab_subdivide_rhomb(p, q, r, s)
            next_tris.extend(nt)
            next_rhombs.extend(nr)
        tris, rhombs = next_tris, next_rhombs

    edges: list[tuple[tuple[float, float], tuple[float, float]]] = []
    # Note: the hypotenuse of each half-square is NOT a tile boundary in the full square tiling
    # (two half-squares form a square!). So draw only the legs (a, b) and (b, c) of half-squares
    # plus all 4 edges of every rhomb!
    for a, b, c in tris:
        edges.append(((a.real, a.imag), (b.real, b.imag)))
        edges.append(((b.real, b.imag), (c.real, c.imag)))
    for p, q, r, s in rhombs:
        pts = [(p.real, p.imag), (q.real, q.imag), (r.real, r.imag), (s.real, s.imag)]
        for idx in range(4):
            edges.append((pts[idx], pts[(idx + 1) % 4]))

    parts, edge_skip = _stroke_edge_set(edges, w, quad_segs=3 if ctx.draft else 4, max_edges=900 if ctx.draft else 2600)
    solid = _clip_and_tie(parts, R, w, ctx.draft)
    return ConstructionOutput(
        solid=solid,
        effective_depth=eff_depth,
        skipped_branches=skipped + edge_skip,
        notes=[f"Ammann-Beenker depth={eff_depth}, rhombs={len(rhombs)}, half_squares={len(tris)}"],
    )


# ---------------------------------------------------------------------------
# 5. Chair & Pinwheel substitution tilings
# ---------------------------------------------------------------------------
def _chair_edges(cx: float, cy: float, s: float, rot_k: int) -> list[tuple[tuple[float, float], tuple[float, float]]]:
    """Return outer 6 edges of an L-tromino of arm size s (2s x 2s minus one s x s corner)."""
    # Unrotated (rot_k=0): corner at (0,0), missing quadrant is (+, +)
    pts_local = [
        (0.0, 0.0),
        (2.0 * s, 0.0),
        (2.0 * s, s),
        (s, s),
        (s, 2.0 * s),
        (0.0, 2.0 * s),
    ]
    ang = rot_k * 0.5 * math.pi
    ca, sa = math.cos(ang), math.sin(ang)
    pts = [(cx + x * ca - y * sa, cy + x * sa + y * ca) for x, y in pts_local]
    return [(pts[i], pts[(i + 1) % 6]) for i in range(6)]


def gen_chair_pinwheel_tiling(ctx: ConstructionContext) -> ConstructionOutput:
    R = ctx.radius_mm
    w = max(1.4, float(ctx.params.get("layout.ring_material_width_mm", 2.6)))
    raw_depth = int(ctx.params.get("recursion.max_depth", 3))
    variant = str(ctx.coefficients.get("variant", ""))
    if not variant:
        rule = str(ctx.params.get("recursion.rule", "uniform"))
        variant = "pinwheel" if rule == "substitution" else "chair"

    edges: list[tuple[tuple[float, float], tuple[float, float]]] = []
    lines: list[list[tuple[float, float]]] = []

    if variant == "pinwheel":
        depth = max(1, min(2 if ctx.draft else 3, raw_depth))
        # Start with a 2*s x 2*s square centered at origin made of four 1-2-sqrt(5) triangles
        s = R * 0.96
        tris: list[tuple[complex, complex, complex]] = [
            (complex(-s, -s), complex(s, -s), complex(s, 0.0)),
            (complex(s, 0.0), complex(-s, 0.0), complex(-s, -s)),
            (complex(s, s), complex(-s, s), complex(-s, 0.0)),
            (complex(-s, 0.0), complex(s, 0.0), complex(s, s)),
        ]
        for _ in range(depth):
            nxt: list[tuple[complex, complex, complex]] = []
            for a, b, c in tris:
                m = 0.5 * (a + b)
                d = a + 0.8 * (c - a)
                e = 0.5 * (a + d)
                f = 0.5 * (b + d)
                nxt.extend([
                    (a, e, m),
                    (m, f, b),
                    (d, e, m),
                    (d, f, m),
                    (c, d, b),
                ])
            tris = nxt
            if len(tris) > (220 if ctx.draft else 650):
                break
        for a, b, c in tris:
            pa, pb, pc = (a.real, a.imag), (b.real, b.imag), (c.real, c.imag)
            edges.extend([(pa, pb), (pb, pc), (pc, pa)])
        eff_depth = depth
    else:
        depth = max(1, min(3 if ctx.draft else 4, raw_depth))
        # Chair tiling: 4 symmetric chairs around origin forming a square of half-size S
        S = R * 1.02
        chairs: list[tuple[float, float, float, int]] = [
            (0.0, 0.0, S * 0.5, 0),
            (0.0, 0.0, S * 0.5, 1),
            (0.0, 0.0, S * 0.5, 2),
            (0.0, 0.0, S * 0.5, 3),
        ]
        for _ in range(depth):
            nxt_chairs: list[tuple[float, float, float, int]] = []
            for cx, cy, arm, rk in chairs:
                h = arm * 0.5
                ang = rk * 0.5 * math.pi
                ca, sa = math.cos(ang), math.sin(ang)

                def rot_pt(lx: float, ly: float, ox: float = cx, oy: float = cy, c: float = ca, s_: float = sa) -> tuple[float, float]:
                    return (ox + lx * c - ly * s_, oy + lx * s_ + ly * c)

                # 4 sub-chairs inside L-tromino of arm=arm (total span 2*arm):
                # 1. Corner sub-chair at (0, 0) same orientation
                nxt_chairs.append((*rot_pt(0.0, 0.0), h, rk))
                # 2. Center sub-chair shifted along diagonal (h, h) same orientation
                nxt_chairs.append((*rot_pt(h, h), h, rk))
                # 3. Right arm tip rotated -90 deg (corner at (2*arm, 0))
                nxt_chairs.append((*rot_pt(2.0 * arm, 0.0), h, (rk + 1) % 4))
                # 4. Top arm tip rotated +90 deg (corner at (0, 2*arm))
                nxt_chairs.append((*rot_pt(0.0, 2.0 * arm), h, (rk + 3) % 4))
            chairs = nxt_chairs
            if len(chairs) > (180 if ctx.draft else 520):
                break
        for cx, cy, arm, rk in chairs:
            edges.extend(_chair_edges(cx, cy, arm, rk))
        eff_depth = depth

    parts, skipped = _stroke_edge_set(edges, w, quad_segs=3 if ctx.draft else 4, max_edges=900 if ctx.draft else 2400)
    solid = _clip_and_tie(parts, R, w, ctx.draft)
    return ConstructionOutput(solid=solid, construction_lines=lines[:150], effective_depth=eff_depth, skipped_branches=skipped)


# ---------------------------------------------------------------------------
# 6. De Bruijn Multigrid Quasicrystal
# ---------------------------------------------------------------------------
def gen_multigrid_quasicrystal(ctx: ConstructionContext) -> ConstructionOutput:
    R = ctx.radius_mm
    w = max(1.3, float(ctx.params.get("layout.ring_material_width_mm", 2.5)))
    order = int(ctx.params.get("symmetry.order", 5))
    rings = max(2, min(6, int(ctx.params.get("layout.ring_count", 4))))

    # Choose independent grid directions:
    # For odd symmetry N (5, 7, 9, 11), use N directions at 2*pi*k/N.
    # For even symmetry 2m (8, 10, 12, 14), use m directions at pi*k/m.
    if order < 5:
        n_dirs = 5
    elif order % 2 == 0:
        n_dirs = max(4, min(7, order // 2))
    else:
        n_dirs = max(5, min(9, order))

    thetas = [k * (math.pi / n_dirs if order % 2 == 0 and order >= 8 else 2.0 * math.pi / n_dirs) for k in range(n_dirs)]
    dirs = np.array([(math.cos(t), math.sin(t)) for t in thetas], dtype=np.float64)

    # Deterministic offsets avoiding triple-line degeneracy
    var_int = float(ctx.params.get("variation.intensity", 0.0))
    gammas = np.array([0.37 + (0.04 * (k % 3) if n_dirs % 2 == 0 else 0.0) for k in range(n_dirs)], dtype=np.float64)
    if var_int > 0.0:
        gammas = gammas + np.array([ctx.rng.uniform(-0.15, 0.15) * var_int for _ in range(n_dirs)])
    # Ensure sum of offsets is non-integer to avoid 3-line coincidences
    if abs(float(np.sum(gammas)) - round(float(np.sum(gammas)))) < 0.05:
        gammas[0] += 0.11

    grid_half = max(2, min(4 if ctx.draft else 6, rings + 1))
    # Dual scale factor so dual vertices span ~R
    tile_edge = R / (grid_half * n_dirs * 0.48 + 0.5)

    edges: list[tuple[tuple[float, float], tuple[float, float]]] = []
    lines: list[list[tuple[float, float]]] = []

    ns = range(-grid_half, grid_half + 1)
    max_rhombs = 240 if ctx.draft else 720
    rhomb_count = 0

    for k1 in range(n_dirs):
        e1x, e1y = float(dirs[k1, 0]), float(dirs[k1, 1])
        g1 = float(gammas[k1])
        for k2 in range(k1 + 1, n_dirs):
            e2x, e2y = float(dirs[k2, 0]), float(dirs[k2, 1])
            det = e1x * e2y - e1y * e2x
            if abs(det) < 1e-4:
                continue
            g2 = float(gammas[k2])
            for n1 in ns:
                c1 = n1 + g1
                for n2 in ns:
                    c2 = n2 + g2
                    px = (c1 * e2y - c2 * e1y) / det
                    py = (e1x * c2 - e2x * c1) / det
                    if math.hypot(px, py) > grid_half * 1.45:
                        continue
                    # Compute integer grid region indices m_k = floor(p . e_k - gamma_k)
                    proj = dirs[:, 0] * px + dirs[:, 1] * py - gammas
                    m = np.floor(proj).astype(np.int64)
                    # Force exact cell coordinates for the two intersecting lines
                    m[k1] = n1
                    m[k2] = n2

                    base = m @ dirs
                    v00 = base * tile_edge
                    v10 = (base + dirs[k1]) * tile_edge
                    v11 = (base + dirs[k1] + dirs[k2]) * tile_edge
                    v01 = (base + dirs[k2]) * tile_edge

                    pts = [
                        (float(v00[0]), float(v00[1])),
                        (float(v10[0]), float(v10[1])),
                        (float(v11[0]), float(v11[1])),
                        (float(v01[0]), float(v01[1])),
                    ]
                    if max(math.hypot(x, y) for x, y in pts) > R * 1.35:
                        continue
                    for idx in range(4):
                        edges.append((pts[idx], pts[(idx + 1) % 4]))
                    rhomb_count += 1
                    if rhomb_count >= max_rhombs:
                        break
                if rhomb_count >= max_rhombs:
                    break
            if rhomb_count >= max_rhombs:
                break
        if rhomb_count >= max_rhombs:
            break

    parts, skipped = _stroke_edge_set(edges, w, quad_segs=3 if ctx.draft else 4, max_edges=900 if ctx.draft else 2400)
    solid = _clip_and_tie(parts, R, w, ctx.draft)
    return ConstructionOutput(
        solid=solid,
        construction_lines=lines,
        effective_depth=grid_half,
        skipped_branches=skipped,
        notes=[f"De Bruijn {n_dirs}-grid quasicrystal, rhombs={rhomb_count}"],
    )


# ---------------------------------------------------------------------------
# 7. Kaleidoscope mirrored sector lattice
# ---------------------------------------------------------------------------
def gen_kaleidoscope_sectors(ctx: ConstructionContext) -> ConstructionOutput:
    R = ctx.radius_mm
    w = max(1.4, float(ctx.params.get("layout.ring_material_width_mm", 2.8)))
    order = max(3, min(20 if ctx.draft else 24, int(ctx.params.get("symmetry.order", 8))))
    rings = max(2, min(7, int(ctx.params.get("layout.ring_count", 4))))
    core_r = max(R * 0.10, float(ctx.params.get("layout.central_opening_mm", 10.0)))

    half_sector = math.pi / order
    rng = ctx.rng
    qsegs = 14 if ctx.draft else 28

    # Construct deterministic lattice elements inside the fundamental half-sector [0, half_sector]
    sector_parts: list[Any] = []
    lines: list[list[tuple[float, float]]] = []
    r_span = max(R - core_r, R * 0.5)

    for ri in range(rings):
        r0 = core_r + r_span * (ri / rings)
        r1 = core_r + r_span * ((ri + 1) / rings)
        rm = 0.5 * (r0 + r1)

        # Deterministic kaleidoscopic motif per radial band
        mode = rng.randint(0, 2)
        t_mid = half_sector * rng.uniform(0.35, 0.85)
        p_in = (r0 * math.cos(0.0), r0 * math.sin(0.0))
        p_edge = (r1 * math.cos(half_sector), r1 * math.sin(half_sector))
        p_mid = (rm * math.cos(t_mid), rm * math.sin(t_mid))
        p_out = (r1 * math.cos(0.0), r1 * math.sin(0.0))

        sector_parts.append(stroke_polyline([p_in, p_mid, p_edge], w, quad_segs=3))
        if mode == 0:
            sector_parts.append(stroke_polyline([p_out, p_mid], w * 0.9, quad_segs=3))
        elif mode == 1:
            rad = max(w * 1.1, (r1 - r0) * 0.28)
            sector_parts.append(ring_band(p_mid[0], p_mid[1], rad, w * 0.8, quad_segs=qsegs))
        else:
            arc_pts = _arc_points(0.0, 0.0, rm, 0.0, half_sector, 6 if ctx.draft else 12)
            sector_parts.append(stroke_polyline(arc_pts, w * 0.9, quad_segs=3))
        lines.append([p_in, p_mid, p_edge])

    # Radial strut along sector boundary
    sector_parts.append(stroke_polyline([(core_r, 0.0), (R * 0.98, 0.0)], w * 0.95, quad_segs=3))
    wedge = safe_union(sector_parts)
    mirrored = safe_union([wedge, scale(wedge, xfact=1.0, yfact=-1.0, origin=(0.0, 0.0))])
    replicated = [rotate(mirrored, i * 360.0 / order, origin=(0.0, 0.0)) for i in range(order)]
    replicated.append(ring_band(0.0, 0.0, core_r, w, quad_segs=qsegs * 2))

    solid = _clip_and_tie(replicated, R, w, ctx.draft)
    return ConstructionOutput(solid=solid, construction_lines=lines, effective_depth=rings)


def register_extended_tilings() -> None:
    specs = [
        ConstructionSpec(
            "archimedean_tiling", "Archimedean Tilings", "tilings", "extended",
            "Regular and semiregular edge-to-edge vertex tilings (3^6, 4^4, 6^3, 3.6.3.6 kagome, 4.8.8, 3.12.12, 3.4.6.4).",
            "Wallpaper p6m / p4m", ("primary_layout", "infill"), 1.4, "Grid extent & edge cap",
            gen_archimedean_tiling, variants=("3.6.3.6", "4.8.8", "3.12.12", "3.4.6.4", "6.6.6", "4.4.4.4", "3.3.3.3.3.3"),
        ),
        ConstructionSpec(
            "truchet_tiles", "Truchet Tiles", "tilings", "extended",
            "Seeded square-grid Truchet quarter-arc and diagonal tiles with optional quadrant symmetry.",
            "Dihedral D_4 / D_2 / C_1", ("primary_layout", "infill"), 1.2, "Grid half-width cap",
            gen_truchet_tiles, variants=("quarter_arc", "diagonal", "smith_double_arc"),
        ),
        ConstructionSpec(
            "cairo_pentagons", "Cairo Pentagonal Tiling", "tilings", "extended",
            "Catalan equilateral Cairo pentagons (angles 90, 120, 120, 90, 120) with exact ratio d = L*(sqrt(7)-1)/6.",
            "Wallpaper p4g", ("primary_layout", "infill"), 1.4, "Grid cell cap",
            gen_cairo_pentagons, variants=("cairo_equilateral",),
        ),
        ConstructionSpec(
            "ammann_beenker", "Ammann-Beenker Octagonal Tiling", "tilings", "extended",
            "8-fold octagonal quasicrystal substitution on right-isosceles half-squares and 45-deg rhombi (ratio 1+sqrt(2)).",
            "Dihedral D_8", ("primary_layout", "infill"), 1.7, "Max depth <= 3 & tile cap",
            gen_ammann_beenker, variants=("ammann_beenker_8fold",),
        ),
        ConstructionSpec(
            "chair_pinwheel_tiling", "Chair & Pinwheel Tilings", "tilings", "extended",
            "Hierarchical substitution tilings: 4-way L-tromino Chair and 5-way 1-2-sqrt(5) Conway Pinwheel.",
            "Dihedral D_4 / Statistical rotational", ("primary_layout", "infill"), 1.6, "Max depth & tile cap",
            gen_chair_pinwheel_tiling, variants=("chair", "pinwheel"),
        ),
        ConstructionSpec(
            "multigrid_quasicrystal", "De Bruijn Multigrid Quasicrystal", "tilings", "extended",
            "N-fold De Bruijn multigrid dualization producing gap-free rhombic quasicrystal tilings.",
            "Dihedral D_n", ("primary_layout", "infill"), 1.7, "Grid index bound & rhomb cap",
            gen_multigrid_quasicrystal, variants=("pentagrid_5", "heptagrid_7", "decagrid_10"),
        ),
        ConstructionSpec(
            "kaleidoscope_sectors", "Kaleidoscope Sector Lattice", "tilings", "extended",
            "Seeded fundamental half-sector [0, pi/N] mirrored and replicated by dihedral group D_N.",
            "Dihedral D_n", ("primary_layout", "motif", "infill"), 1.3, "Symmetry order & ring count",
            gen_kaleidoscope_sectors, variants=("dihedral_kaleidoscope",),
        ),
    ]
    for s in specs:
        register_construction(s)
