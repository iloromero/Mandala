"""All 18 Foundation mathematical construction families for Mandala Studio.

Includes exact parametric implementations inspired by the reference benchmarks:
- Stella (islamic_star_strapwork + recursive right-isosceles corner subdivision)
- Luna (tangent_ring_packing with exact r = R sin(pi/N)/(1 + sin(pi/N)) and spiral flowers)
- Felce (lsystem_botanical with x = +-W sin(pi*t)^p, y = H*t and recursive veins)
- Compass 12 (compass_rosette with overlapping circles replicated radially)
"""

from __future__ import annotations

import cmath
import math
from typing import Any

import numpy as np
import shapely
from scipy.spatial import Delaunay, Voronoi
from shapely.affinity import rotate, scale, translate
from shapely.geometry import LineString, Point, Polygon, box

from mandala_core.constructions.base import (
    ConstructionContext,
    ConstructionOutput,
    ConstructionSpec,
    register_construction,
    safe_union,
)
from mandala_core.primitives import adaptive_sample_parametric, ring_band, stroke_polyline


def _xy(z: complex) -> tuple[float, float]:
    return (z.real, z.imag)


def _radial_replicate(geom: Any, n: int, offset_deg: float = 0.0) -> Any:
    if n <= 1 or geom.is_empty:
        return geom
    return safe_union([rotate(geom, offset_deg + i * 360.0 / n, origin=(0.0, 0.0)) for i in range(n)])


def _apply_symmetry(geom: Any, ctx: ConstructionContext, already_radial: bool = False) -> Any:
    if geom.is_empty or already_radial:
        return geom
    sym_type = ctx.params.get("symmetry.type", "dihedral")
    order = max(1, int(ctx.params.get("symmetry.order", 8)))
    start = float(ctx.params.get("symmetry.start_angle_deg", 0.0))
    refl = ctx.params.get("symmetry.reflection", "off")
    if refl in ("local_motif", "whole_sector") or sym_type == "dihedral":
        geom = safe_union([geom, scale(geom, xfact=1.0, yfact=-1.0, origin=(0.0, 0.0))])
    if sym_type == "none":
        return rotate(geom, start, origin=(0.0, 0.0)) if start else geom
    if sym_type == "bilateral":
        return safe_union([geom, scale(geom, xfact=-1.0, yfact=1.0, origin=(0.0, 0.0))])
    if sym_type == "alternating_radial":
        alt_rot = float(ctx.params.get("symmetry.alternating_rotation_deg", 0.0))
        parts = []
        for i in range(order):
            ang = start + i * (360.0 / order)
            g = rotate(geom, alt_rot if (i % 2 == 1) else 0.0, origin=(0.0, 0.0))
            parts.append(rotate(g, ang, origin=(0.0, 0.0)))
        return safe_union(parts)
    return _radial_replicate(geom, order, start)


# ---------------------------------------------------------------------------
# 1. Compass rosettes, vesica piscis, Seed of Life & Flower of Life
# ---------------------------------------------------------------------------
def gen_compass_rosette(ctx: ConstructionContext) -> ConstructionOutput:
    R = ctx.radius_mm
    w = float(ctx.params.get("layout.ring_material_width_mm", 3.2))
    order = max(3, min(36, int(ctx.params.get("symmetry.order", 12))))
    rings = max(1, min(6, int(ctx.params.get("layout.ring_count", 2))))
    variant = ctx.coefficients.get("variant", "compass_12")
    qsegs = 24 if ctx.draft else 64

    parts: list[Any] = []
    lines: list[list[tuple[float, float]]] = []

    if variant == "flower_of_life":
        step_r = R / (rings + 0.8)
        centers = [(0.0, 0.0)]
        for k in range(1, rings + 1):
            for i in range(6 * k):
                ang = 2.0 * math.pi * i / (6 * k)
                centers.append((k * step_r * math.cos(ang), k * step_r * math.sin(ang)))
        for cx, cy in centers:
            if math.hypot(cx, cy) <= R * 1.15:
                parts.append(ring_band(cx, cy, step_r, w, quad_segs=qsegs))
        parts.append(ring_band(0.0, 0.0, R * 0.96, w * 1.1, quad_segs=qsegs))
    elif variant == "flower_of_life_lattice":
        # Classical compass construction: one petal on every edge of a triangular lattice, so the outermost
        # petal tips touch the border. Each petal is two 60 degree arcs whose radius is the lattice spacing.
        step = R / rings
        nodes = {
            (a, b): complex(step * (a + b / 2.0), step * b * math.sqrt(3.0) / 2.0)
            for a in range(-rings, rings + 1)
            for b in range(-rings, rings + 1)
            if abs(a + b) <= rings
        }
        arc = [cmath.rect(step, math.radians(60.0 * k / (qsegs // 4))) for k in range(qsegs // 4 + 1)]
        for (a, b), z in nodes.items():
            for k, (da, db) in enumerate(((1, 0), (0, 1), (-1, 1))):
                end = nodes.get((a + da, b + db))
                if end is None:
                    continue
                turn = cmath.rect(1.0, math.radians(60.0 * k))
                for side in (1, -1):
                    # Arc centre: the third corner of the triangle on either side of this edge
                    centre = z + step * turn * cmath.rect(1.0, side * math.radians(60.0))
                    first = cmath.phase(z - centre)
                    pts = [_xy(centre + q * cmath.rect(1.0, first)) for q in (arc if side > 0 else [v.conjugate() for v in arc])]
                    parts.append(stroke_polyline(pts, w, quad_segs=6))
                lines.append([_xy(z), _xy(end)])
    else:
        # Compass 12 style: master circle offset from origin, replicated radially with center closure
        circle_r = R * 0.48
        offset_r = R * 0.505
        band_w = max(w, R * 0.042)
        for i in range(order):
            ang = 2.0 * math.pi * i / order
            cx, cy = offset_r * math.cos(ang), offset_r * math.sin(ang)
            parts.append(ring_band(cx, cy, circle_r, band_w, quad_segs=qsegs))
            lines.append([(0.0, 0.0), (cx, cy)])
        # Center closure ring
        core_r = max(float(ctx.params.get("layout.central_opening_mm", 10.0)), R * 0.08)
        parts.append(ring_band(0.0, 0.0, core_r, band_w, quad_segs=qsegs))
        if rings > 1:
            parts.append(ring_band(0.0, 0.0, R * 0.94, band_w * 0.9, quad_segs=qsegs))

    return ConstructionOutput(solid=safe_union(parts), construction_lines=lines, effective_depth=rings)


# ---------------------------------------------------------------------------
# 2. Tangent ring packing & nested circle coronas (Luna benchmark)
# ---------------------------------------------------------------------------
def gen_tangent_ring_packing(ctx: ConstructionContext) -> ConstructionOutput:
    R = ctx.radius_mm * 0.98
    w = float(ctx.params.get("layout.ring_material_width_mm", 3.0))
    order = max(3, min(16, int(ctx.params.get("symmetry.order", 8))))
    max_depth = min(2, max(0, int(ctx.params.get("recursion.max_depth", 1))))
    petals = max(3, min(32, int(ctx.params.get("motif.petal_count", 6))))
    spiral_turns = float(ctx.params.get("curvature.spiral_turns", 0.19))
    min_ext = float(ctx.params.get("recursion.min_child_extent_mm", 8.0))
    qsegs = 20 if ctx.draft else 56
    curve_steps = 16 if ctx.draft else 44

    items: list[Any] = []
    lines: list[list[tuple[float, float]]] = []
    eff_depth = 0
    skipped = 0

    def add_ring(c: complex, rad: float, rw: float) -> None:
        items.append(ring_band(c.real, c.imag, rad, rw, quad_segs=qsegs))

    def add_flower(c: complex, rad: float, n: int, turn: float = 1.0) -> None:
        add_ring(c, rad, max(w * 0.72, 1.8))
        core = (0.45 if rad > R * 0.34 else 0.23) * rad
        add_ring(c, core, max(w * 0.7, 1.8))
        twist = max(0.3, abs(spiral_turns) * 6.0) * turn
        for j in range(n):
            pts = []
            for k in range(curve_steps + 1):
                t = k / curve_steps
                ang = 2.0 * math.pi * j / n + twist * (1.17 * t + 0.18 * math.sin(math.pi * t))
                pts.append(_xy(c + cmath.rect(core + t * (rad - core), ang)))
            items.append(stroke_polyline(pts, max(w * 0.65, 1.6), quad_segs=4))

    def pack(c: complex, rad: float, n: int, depth: int, angle: float = 0.0) -> None:
        nonlocal eff_depth, skipped
        eff_depth = max(eff_depth, max_depth - depth)
        add_ring(c, rad, max(w, 2.2))
        a = math.pi / n
        r = rad * math.sin(a) / (1.0 + math.sin(a))
        d = rad - r
        for j in range(n):
            phi = angle + 2.0 * a * j
            b = c + cmath.rect(d, phi)
            lines.append([_xy(c), _xy(b)])
            if depth > 0 and 2.0 * r >= min_ext:
                pack(b, r, min(6, max(4, petals)), depth - 1, phi)
            elif 2.0 * r >= min_ext * 0.5:
                add_flower(b, r, min(8, max(4, petals)), -1.0)
            else:
                skipped += 1
            # Interstice tangent circle
            denom = 2.0 * (rad + r - d * math.cos(a))
            if denom > 1e-6:
                g = (rad * rad + d * d - 2.0 * rad * d * math.cos(a) - r * r) / denom
                if g > max(min_ext * 0.55, 5.0):
                    add_flower(c + cmath.rect(rad - g, phi + a), g, 5, 1.0)
        inner_r = rad - 2.0 * r
        if inner_r > max(min_ext * 0.6, 6.0):
            if depth > 0:
                add_flower(c, inner_r, min(24, order * 3), 1.0)
                add_flower(c, 0.45 * inner_r, min(12, max(6, order)), -1.0)
            else:
                add_flower(c, inner_r, min(8, max(4, petals)), 1.0)

    pack(0j, R, order, max_depth, 0.0)
    return ConstructionOutput(
        solid=safe_union(items),
        construction_lines=lines,
        effective_depth=eff_depth + 1,
        skipped_branches=skipped,
    )


# ---------------------------------------------------------------------------
# 3. Apollonian gasket via signed curvature & Descartes' theorem
# ---------------------------------------------------------------------------
def gen_apollonian_gasket(ctx: ConstructionContext) -> ConstructionOutput:
    R = ctx.radius_mm * 0.96
    w = float(ctx.params.get("layout.ring_material_width_mm", 2.8))
    max_depth = min(5, max(1, int(ctx.params.get("recursion.max_depth", 3))))
    min_r = max(float(ctx.params.get("recursion.min_child_extent_mm", 8.0)) * 0.5, 4.0)
    qsegs = 16 if ctx.draft else 48

    # Initial mutually tangent configuration: outer enclosing circle (-1/R) + 2 inner circles of radius R/2
    k0 = -1.0 / R
    r1 = R * 0.5
    k1 = 1.0 / r1
    circles: list[tuple[float, complex]] = [
        (k0, 0j),
        (k1, complex(-r1, 0.0)),
        (k1, complex(r1, 0.0)),
    ]
    # Top and bottom mutually tangent circles via Descartes: k3 = k0 + k1 + k1 + 2*sqrt(k0*k1 + k0*k1 + k1*k1)
    k_top = k0 + 2.0 * k1 + 2.0 * math.sqrt(max(0.0, 2.0 * k0 * k1 + k1 * k1))
    r_top = 1.0 / k_top
    y_top = math.sqrt(max(0.0, (r1 + r_top) ** 2 - r1 * r1))
    c_top = (k_top, complex(0.0, y_top))
    c_bot = (k_top, complex(0.0, -y_top))
    circles.extend([c_top, c_bot])

    visited_centers: set[tuple[int, int]] = set()
    for _, c in circles:
        visited_centers.add((round(c.real * 10), round(c.imag * 10)))

    queue: list[tuple[tuple[float, complex], tuple[float, complex], tuple[float, complex], tuple[float, complex], int]] = [
        (circles[0], circles[1], circles[2], c_top, 1),
        (circles[0], circles[1], circles[2], c_bot, 1),
    ]
    eff_depth = 1
    skipped = 0

    while queue and len(circles) < (80 if ctx.draft else 240):
        a, b, c, d, depth = queue.pop(0)
        if depth >= max_depth:
            continue
        for c1, c2, c3, old in ((a, b, d, c), (a, c, d, b), (b, c, d, a)):
            k_new = 2.0 * (c1[0] + c2[0] + c3[0]) - old[0]
            if k_new <= 1e-6:
                continue
            r_new = 1.0 / k_new
            if r_new < min_r:
                skipped += 1
                continue
            z_new = (2.0 * (c1[0] * c1[1] + c2[0] * c2[1] + c3[0] * c3[1]) - old[0] * old[1]) / k_new
            key = (round(z_new.real * 10), round(z_new.imag * 10))
            if key in visited_centers:
                continue
            if abs(z_new) + r_new > R * 1.02:
                continue
            visited_centers.add(key)
            new_c = (k_new, z_new)
            circles.append(new_c)
            eff_depth = max(eff_depth, depth + 1)
            queue.append((c1, c2, c3, new_c, depth + 1))

    parts = [ring_band(c.real, c.imag, abs(1.0 / k), max(w * 0.85, 1.8), quad_segs=qsegs) for k, c in circles]
    return ConstructionOutput(solid=safe_union(parts), effective_depth=eff_depth, skipped_branches=skipped)


# ---------------------------------------------------------------------------
# 4. Sierpinski triangle
# ---------------------------------------------------------------------------
def gen_sierpinski_triangle(ctx: ConstructionContext) -> ConstructionOutput:
    R = ctx.radius_mm * 0.94
    w = float(ctx.params.get("layout.ring_material_width_mm", 2.8))
    max_depth = min(5, max(0, int(ctx.params.get("recursion.max_depth", 3))))
    min_ext = float(ctx.params.get("recursion.min_child_extent_mm", 8.0))
    order = max(1, min(12, int(ctx.params.get("symmetry.order", 6))))

    parts: list[Any] = []
    skipped = 0
    eff_depth = 0

    def sub_tri(p1: tuple[float, float], p2: tuple[float, float], p3: tuple[float, float], depth: int) -> None:
        nonlocal skipped, eff_depth
        edge = math.hypot(p2[0] - p1[0], p2[1] - p1[1])
        parts.append(stroke_polyline([p1, p2, p3], w, closed=True, quad_segs=4))
        eff_depth = max(eff_depth, max_depth - depth)
        if depth <= 0 or edge * 0.5 < min_ext:
            if depth > 0:
                skipped += 3
            return
        m12 = (0.5 * (p1[0] + p2[0]), 0.5 * (p1[1] + p2[1]))
        m23 = (0.5 * (p2[0] + p3[0]), 0.5 * (p2[1] + p3[1]))
        m31 = (0.5 * (p3[0] + p1[0]), 0.5 * (p3[1] + p1[1]))
        sub_tri(p1, m12, m31, depth - 1)
        sub_tri(m12, p2, m23, depth - 1)
        sub_tri(m31, m23, p3, depth - 1)

    if order in (3, 6):
        # Radial sectors forming a hexagonal Sierpinski mandala
        ang_step = 2.0 * math.pi / 6.0
        for i in range(6):
            a0 = i * ang_step
            a1 = (i + 1) * ang_step
            sub_tri((0.0, 0.0), (R * math.cos(a0), R * math.sin(a0)), (R * math.cos(a1), R * math.sin(a1)), max_depth)
    else:
        pts = [(R * math.cos(math.pi / 2 + 2 * math.pi * i / 3), R * math.sin(math.pi / 2 + 2 * math.pi * i / 3)) for i in range(3)]
        sub_tri(pts[0], pts[1], pts[2], max_depth)

    return ConstructionOutput(solid=safe_union(parts), effective_depth=eff_depth, skipped_branches=skipped)


# ---------------------------------------------------------------------------
# 5. Sierpinski carpet & recursive rectangular partitions
# ---------------------------------------------------------------------------
def gen_sierpinski_carpet(ctx: ConstructionContext) -> ConstructionOutput:
    minx, miny, maxx, maxy = ctx.inner_bounds
    w = float(ctx.params.get("layout.ring_material_width_mm", 3.0))
    max_depth = min(3, max(0, int(ctx.params.get("recursion.max_depth", 2))))
    min_ext = float(ctx.params.get("recursion.min_child_extent_mm", 8.0))

    parts: list[Any] = []
    skipped = 0
    eff_depth = 0

    def sub_rect(x0: float, y0: float, x1: float, y1: float, depth: int) -> None:
        nonlocal skipped, eff_depth
        dx, dy = (x1 - x0) / 3.0, (y1 - y0) / 3.0
        eff_depth = max(eff_depth, max_depth - depth)
        # Central square frame
        cx0, cy0, cx1, cy1 = x0 + dx, y0 + dy, x0 + 2 * dx, y0 + 2 * dy
        parts.append(stroke_polyline([(cx0, cy0), (cx1, cy0), (cx1, cy1), (cx0, cy1)], w, closed=True, quad_segs=4))
        # Structural cross ties
        parts.append(stroke_polyline([(x0, (y0 + y1) * 0.5), (cx0, (y0 + y1) * 0.5)], w * 0.85, quad_segs=4))
        parts.append(stroke_polyline([(cx1, (y0 + y1) * 0.5), (x1, (y0 + y1) * 0.5)], w * 0.85, quad_segs=4))
        parts.append(stroke_polyline([((x0 + x1) * 0.5, y0), ((x0 + x1) * 0.5, cy0)], w * 0.85, quad_segs=4))
        parts.append(stroke_polyline([((x0 + x1) * 0.5, cy1), ((x0 + x1) * 0.5, y1)], w * 0.85, quad_segs=4))

        if depth <= 0 or min(dx, dy) < min_ext:
            if depth > 0:
                skipped += 8
            return
        for ix in range(3):
            for iy in range(3):
                if ix == 1 and iy == 1:
                    continue
                sub_rect(x0 + ix * dx, y0 + iy * dy, x0 + (ix + 1) * dx, y0 + (iy + 1) * dy, depth - 1)

    sub_rect(minx, miny, maxx, maxy, max_depth)
    return ConstructionOutput(solid=safe_union(parts), effective_depth=eff_depth, skipped_branches=skipped)


# ---------------------------------------------------------------------------
# 6. Koch curves & snowflakes
# ---------------------------------------------------------------------------
def _koch_segment(p0: complex, p1: complex, depth: int) -> list[complex]:
    if depth <= 0:
        return [p0]
    v = (p1 - p0) / 3.0
    a = p0 + v
    b = p0 + 2.0 * v
    peak = a + v * cmath.exp(1j * math.pi / 3.0)
    return (
        _koch_segment(p0, a, depth - 1)
        + _koch_segment(a, peak, depth - 1)
        + _koch_segment(peak, b, depth - 1)
        + _koch_segment(b, p1, depth - 1)
    )


def gen_koch_snowflake(ctx: ConstructionContext) -> ConstructionOutput:
    R = ctx.radius_mm * 0.92
    w = float(ctx.params.get("layout.ring_material_width_mm", 3.0))
    depth = min(4, max(0, int(ctx.params.get("recursion.max_depth", 2))))
    rings = max(1, min(5, int(ctx.params.get("layout.ring_count", 3))))
    sides = max(3, min(12, int(ctx.params.get("motif.polygon_sides", 6))))
    if ctx.draft:
        depth = min(depth, 2)

    parts: list[Any] = []
    for r_idx in range(rings):
        rad = R * (1.0 - 0.22 * r_idx)
        if rad < 15.0:
            break
        verts = [cmath.rect(rad, 2.0 * math.pi * i / sides) for i in range(sides)]
        pts: list[complex] = []
        for i in range(sides):
            pts.extend(_koch_segment(verts[i], verts[(i + 1) % sides], max(0, depth - (r_idx // 2))))
        parts.append(stroke_polyline([_xy(z) for z in pts], w, closed=True, quad_segs=4))

    # Connect nested snowflakes with radial spokes
    for i in range(sides):
        ang = 2.0 * math.pi * i / sides
        parts.append(stroke_polyline([(0.0, 0.0), (R * 1.05 * math.cos(ang), R * 1.05 * math.sin(ang))], w * 0.9, quad_segs=4))

    return ConstructionOutput(solid=safe_union(parts), effective_depth=depth)


# ---------------------------------------------------------------------------
# 7. Fibonacci & Vogel phyllotaxis
# ---------------------------------------------------------------------------
def gen_vogel_phyllotaxis(ctx: ConstructionContext) -> ConstructionOutput:
    R = ctx.radius_mm * 0.94
    w = float(ctx.params.get("layout.ring_material_width_mm", 2.8))
    count = max(12, min(180 if not ctx.draft else 60, int(ctx.params.get("layout.motifs_per_ring", 8)) * int(ctx.params.get("layout.ring_count", 4)) * 2))
    golden_angle = math.pi * (3.0 - math.sqrt(5.0))  # ~137.507764 deg
    c_scale = R / math.sqrt(count)

    parts: list[Any] = []
    pts: list[tuple[float, float]] = []
    for n in range(1, count + 1):
        rad = c_scale * math.sqrt(n)
        theta = n * golden_angle
        x, y = rad * math.cos(theta), rad * math.sin(theta)
        pts.append((x, y))
        cell_r = max(w * 1.2, c_scale * 0.56)
        parts.append(ring_band(x, y, cell_r, w * 0.85, quad_segs=14 if ctx.draft else 24))

    # Parastichy spiral ribs (Fibonacci 8 and 13) for structural continuity
    for fib in (8, 13):
        if count > fib * 2:
            for start in range(fib):
                chain = [pts[i] for i in range(start, len(pts), fib)]
                if len(chain) >= 2:
                    parts.append(stroke_polyline(chain, w * 0.85, quad_segs=4))

    return ConstructionOutput(solid=safe_union(parts), effective_depth=1)


# ---------------------------------------------------------------------------
# 8. Golden-ratio subdivision & recursive pentagons
# ---------------------------------------------------------------------------
def gen_golden_pentagons(ctx: ConstructionContext) -> ConstructionOutput:
    R = ctx.radius_mm * 0.94
    w = float(ctx.params.get("layout.ring_material_width_mm", 3.0))
    depth = min(4, max(1, int(ctx.params.get("recursion.max_depth", 3))))
    phi = (1.0 + math.sqrt(5.0)) / 2.0
    scale_ratio = 1.0 / (phi * phi)  # ~0.381966

    parts: list[Any] = []

    def draw_pent(center: complex, rad: float, angle: float, d: int) -> None:
        verts = [center + cmath.rect(rad, angle + 2.0 * math.pi * i / 5.0) for i in range(5)]
        parts.append(stroke_polyline([_xy(v) for v in verts], w, closed=True, quad_segs=4))
        # Pentagram star inside
        star = [verts[(2 * i) % 5] for i in range(5)]
        parts.append(stroke_polyline([_xy(v) for v in star], w * 0.8, closed=True, quad_segs=4))
        if d <= 0 or rad * scale_ratio < 8.0:
            return
        # Center inverted pentagon + 5 vertex pentagons
        draw_pent(center, rad * scale_ratio, angle + math.pi / 5.0, d - 1)
        for i in range(5):
            child_c = center + cmath.rect(rad * (1.0 - scale_ratio), angle + 2.0 * math.pi * i / 5.0)
            draw_pent(child_c, rad * scale_ratio, angle, d - 1)

    draw_pent(0j, R, math.pi / 2.0, depth if not ctx.draft else min(depth, 2))
    return ConstructionOutput(solid=safe_union(parts), effective_depth=depth)


# ---------------------------------------------------------------------------
# 9. Voronoi cells (clipped & centroidally relaxed / Lloyd iterations)
# ---------------------------------------------------------------------------
def _generate_symmetric_sites(ctx: ConstructionContext) -> np.ndarray:
    R = ctx.radius_mm * 0.92
    order = max(3, min(24, int(ctx.params.get("symmetry.order", 8))))
    rings = max(2, min(6, int(ctx.params.get("layout.ring_count", 3))))
    jitter = float(ctx.params.get("variation.intensity", 0.0))

    sites = [(0.0, 0.0)]
    for r_i in range(1, rings + 1):
        rad = R * (r_i / (rings + 0.3))
        n_pts = order * (1 if r_i == 1 else 2)
        for j in range(n_pts):
            ang = 2.0 * math.pi * j / n_pts + (math.pi / n_pts if r_i % 2 else 0.0)
            dr = 1.0 + (ctx.rng.uniform(-0.12, 0.12) * jitter)
            sites.append((rad * dr * math.cos(ang), rad * dr * math.sin(ang)))
    # Add outer mirror ring for bounded Voronoi cells
    for j in range(order * 2):
        ang = 2.0 * math.pi * j / (order * 2)
        sites.append((R * 1.45 * math.cos(ang), R * 1.45 * math.sin(ang)))
    return np.array(sites, dtype=np.float64)


def gen_voronoi_cells(ctx: ConstructionContext) -> ConstructionOutput:
    w = float(ctx.params.get("layout.ring_material_width_mm", 3.0))
    relax_iters = min(3, max(0, int(ctx.params.get("motif.internal_subdivisions", 1))))
    if ctx.draft:
        relax_iters = 0
    pts = _generate_symmetric_sites(ctx)
    clip_box = ctx.inner_polygon.buffer(w * 2.0)

    # Lloyd centroidal relaxation
    for _ in range(relax_iters):
        vor = Voronoi(pts)
        new_pts = []
        for i, region_idx in enumerate(vor.point_region):
            verts = vor.regions[region_idx]
            if not verts or -1 in verts:
                new_pts.append(pts[i])
                continue
            poly = Polygon([vor.vertices[v] for v in verts]).intersection(clip_box)
            if not poly.is_empty and poly.area > 1.0:
                c = poly.centroid
                new_pts.append([c.x, c.y])
            else:
                new_pts.append(pts[i])
        pts = np.array(new_pts, dtype=np.float64)

    vor = Voronoi(pts)
    parts: list[Any] = []
    for ridge in vor.ridge_vertices:
        if -1 in ridge:
            continue
        p0 = tuple(vor.vertices[ridge[0]])
        p1 = tuple(vor.vertices[ridge[1]])
        if math.hypot(p0[0], p0[1]) < ctx.radius_mm * 1.5 or math.hypot(p1[0], p1[1]) < ctx.radius_mm * 1.5:
            parts.append(stroke_polyline([p0, p1], w, quad_segs=4))

    return ConstructionOutput(solid=safe_union(parts), effective_depth=relax_iters + 1)


# ---------------------------------------------------------------------------
# 10. Delaunay triangulations with canonical rules for cocircular points
# ---------------------------------------------------------------------------
def gen_delaunay_mesh(ctx: ConstructionContext) -> ConstructionOutput:
    w = float(ctx.params.get("layout.ring_material_width_mm", 2.8))
    pts = _generate_symmetric_sites(ctx)
    # Canonical deterministic tie-breaking perturbation (1e-7 mm) for cocircular points
    idx = np.arange(len(pts), dtype=np.float64)
    pts_canon = pts.copy()
    pts_canon[:, 0] += 1e-7 * np.cos(idx * 1.6180339887)
    pts_canon[:, 1] += 1e-7 * np.sin(idx * 1.6180339887)

    tri = Delaunay(pts_canon)
    edges: set[tuple[int, int]] = set()
    for simplex in tri.simplices:
        for a, b in ((simplex[0], simplex[1]), (simplex[1], simplex[2]), (simplex[2], simplex[0])):
            edges.add((min(int(a), int(b)), max(int(a), int(b))))

    parts = [stroke_polyline([tuple(pts[a]), tuple(pts[b])], w, quad_segs=4) for a, b in sorted(edges)]
    return ConstructionOutput(solid=safe_union(parts), effective_depth=1)


# ---------------------------------------------------------------------------
# 11. L-systems, fern venation (Felce benchmark), binary/ternary trees
# ---------------------------------------------------------------------------
def gen_lsystem_botanical(ctx: ConstructionContext) -> ConstructionOutput:
    R = ctx.radius_mm * 0.96
    w = float(ctx.params.get("layout.ring_material_width_mm", 3.0))
    order = max(3, min(16, int(ctx.params.get("symmetry.order", 8))))
    p_exp = max(0.3, min(2.0, float(ctx.params.get("motif.tip_sharpness", 0.84))))
    vein_count = max(3, min(10, int(ctx.params.get("motif.internal_subdivisions", 6))))
    depth_flag = 1 if int(ctx.params.get("recursion.max_depth", 2)) >= 1 else 0
    scale_f = R / 297.0

    def build_leaf(y_start: float, h: float, half_w: float, deep: int) -> tuple[Any, Polygon]:
        n_edge = 36 if ctx.draft else 96

        def pt(t: float, s: float) -> tuple[float, float]:
            return (s * half_w * (max(0.0, math.sin(math.pi * t)) ** p_exp), y_start + h * t)

        edge = [pt(t, 1.0) for t in np.linspace(0.0, 1.0, n_edge)]
        outline = Polygon(edge + [(-x, z) for x, z in edge[::-1]]).buffer(0)
        parts = [
            outline.boundary.buffer(max(w * 0.72, 1.6), quad_segs=6),
            stroke_polyline([(0.0, y_start), (0.0, y_start + h)], max(w * 1.1, 2.2), quad_segs=4),
        ]

        def fork(f: Any, g: Any, t0: float, u0: float, d: int) -> None:
            def vein(v: float) -> tuple[float, float]:
                k = t0 + (u0 - t0) * v
                p_f = f(k)
                p_g = g(k)
                return ((1.0 - v) * p_f[0] + v * p_g[0], (1.0 - v) * p_f[1] + v * p_g[1])

            parts.append(stroke_polyline([vein(float(v)) for v in np.linspace(0.0, 1.0, 14)], max(w * 0.82, 1.8), quad_segs=4))
            if d and not ctx.draft:
                fork(vein, g, 0.18, 0.99, 0)

        for s in (-1.0, 1.0):
            def make_branch(t_val: float):
                p0 = np.array(pt(max(0.0, t_val - 0.185), 0.0))
                diff = np.array(pt(t_val, s)) - p0
                norm = np.array([-diff[1], diff[0]]) * s
                return lambda v: tuple((p0 + v * diff - 0.105 * norm * math.sin(math.pi * v)).tolist())

            ts = np.linspace(0.24, 0.94, vein_count if deep else max(3, vein_count - 1))
            for i, tv in enumerate(ts):
                f = make_branch(float(tv))
                parts.append(stroke_polyline([f(float(v)) for v in np.linspace(0.0, 1.0, 18)], max(w * 0.9, 1.9), quad_segs=4))
                if i > 0 and i < len(ts) - 1:
                    fork(make_branch(float(ts[i - 1])), f, 0.17, 0.51, int(deep and i in (2, 3, 4)))

        leaf_solid = safe_union(parts).intersection(outline.buffer(max(w * 0.72, 1.6)))
        return leaf_solid, outline

    m_leaf, m_outline = build_leaf(87.0 * scale_f, 206.0 * scale_f, 60.0 * scale_f, depth_flag)
    main_leaves = _radial_replicate(m_leaf, order, 0.0)
    main_mask = _radial_replicate(m_outline, order, 0.0)

    s_leaf, _ = build_leaf(90.0 * scale_f, 172.0 * scale_f, 38.0 * scale_f, 0)
    second_leaves = _radial_replicate(s_leaf, order, 180.0 / order).difference(main_mask)

    # Central floral medallion
    core_r = 92.0 * scale_f
    core = Point(0.0, 0.0).buffer(core_r, quad_segs=32 if ctx.draft else 72)
    for i in range(order * 2):
        u = cmath.exp(1j * math.pi * i / order)
        r_pet = (84.0 if i % 2 == 0 else 66.0) * scale_f
        pw = (12.0 if i % 2 == 0 else 5.4) * scale_f
        t_arr = np.linspace(0.0, 1.0, 24 if ctx.draft else 48)
        z = [u * (20.0 * scale_f + (r_pet - 20.0 * scale_f) * float(t) + 1j * s * pw * (math.sin(math.pi * float(t)) ** 0.89)) for s in (1, -1) for t in t_arr[::s]]
        core = core.difference(Polygon([_xy(a) for a in z]).buffer(0))
    open_r = max(float(ctx.params.get("layout.central_opening_mm", 8.0)) * 0.7, 4.0)
    core = core.difference(Point(0.0, 0.0).buffer(open_r, quad_segs=24))

    # Connect leaves cleanly to the outer frame via radial tip bridges
    tip_bridges = []
    for i in range(order):
        ang = math.radians(i * 360.0 / order + 90.0)
        tip_bridges.append(
            stroke_polyline(
                [(R * 0.92 * math.cos(ang), R * 0.92 * math.sin(ang)), (R * 1.45 * math.cos(ang), R * 1.45 * math.sin(ang))],
                max(w, 2.8),
                quad_segs=4,
            )
        )

    solid = safe_union([core, main_leaves, second_leaves, *tip_bridges])
    return ConstructionOutput(solid=solid, effective_depth=depth_flag + 1)


# ---------------------------------------------------------------------------
# 12. Hypotrochoids & hypocycloids
# ---------------------------------------------------------------------------
def gen_hypotrochoid(ctx: ConstructionContext) -> ConstructionOutput:
    R = ctx.radius_mm * 0.92
    w = float(ctx.params.get("layout.ring_material_width_mm", 3.0))
    p = max(3, min(24, int(ctx.params.get("motif.petal_count", 7))))
    q = max(1, min(p - 1, int(ctx.params.get("motif.internal_subdivisions", 2)) or 2))
    g = math.gcd(p, q)
    p, q = p // g, q // g
    d_ratio = float(ctx.params.get("motif.length_ratio", 0.75))

    big_r = R * 0.75
    small_r = big_r * (q / p)
    d = small_r * (0.4 + d_ratio)
    scale_norm = R / max(big_r - small_r + d, 1e-3)

    def fn(t: float) -> tuple[float, float]:
        x = (big_r - small_r) * math.cos(t) + d * math.cos(((big_r - small_r) / small_r) * t)
        y = (big_r - small_r) * math.sin(t) - d * math.sin(((big_r - small_r) / small_r) * t)
        return (x * scale_norm, y * scale_norm)

    period = 2.0 * math.pi * q
    pts = adaptive_sample_parametric(fn, 0.0, period, chord_error_mm=ctx.chord_error_mm * 2.0, min_segments=min(480, 48 * q))
    parts = [stroke_polyline(pts, w, closed=True, quad_segs=4), ring_band(0.0, 0.0, R * 0.96, w, quad_segs=48)]
    return ConstructionOutput(solid=safe_union(parts), effective_depth=1)


# ---------------------------------------------------------------------------
# 13. Epitrochoids & epicycloids
# ---------------------------------------------------------------------------
def gen_epitrochoid(ctx: ConstructionContext) -> ConstructionOutput:
    R = ctx.radius_mm * 0.92
    w = float(ctx.params.get("layout.ring_material_width_mm", 3.0))
    p = max(3, min(24, int(ctx.params.get("motif.petal_count", 8))))
    q = max(1, min(7, int(ctx.params.get("motif.internal_subdivisions", 3)) or 1))
    g = math.gcd(p, q)
    p, q = p // g, q // g
    d_ratio = float(ctx.params.get("motif.width_ratio", 0.55))

    big_r = R * 0.55
    small_r = big_r * (q / p)
    d = small_r * (0.5 + d_ratio)
    scale_norm = R / max(big_r + small_r + d, 1e-3)

    def fn(t: float) -> tuple[float, float]:
        x = (big_r + small_r) * math.cos(t) - d * math.cos(((big_r + small_r) / small_r) * t)
        y = (big_r + small_r) * math.sin(t) - d * math.sin(((big_r + small_r) / small_r) * t)
        return (x * scale_norm, y * scale_norm)

    period = 2.0 * math.pi * q
    pts = adaptive_sample_parametric(fn, 0.0, period, chord_error_mm=ctx.chord_error_mm * 2.0, min_segments=min(480, 48 * q))
    parts = [stroke_polyline(pts, w, closed=True, quad_segs=4), ring_band(0.0, 0.0, R * 0.45, w, quad_segs=48)]
    return ConstructionOutput(solid=safe_union(parts), effective_depth=1)


# ---------------------------------------------------------------------------
# 14. Polar roses & multi-frequency rhodonea
# ---------------------------------------------------------------------------
def gen_polar_rose(ctx: ConstructionContext) -> ConstructionOutput:
    R = ctx.radius_mm * 0.95
    w = float(ctx.params.get("layout.ring_material_width_mm", 3.0))
    k = max(2, min(24, int(ctx.params.get("motif.petal_count", 8))))
    rings = max(1, min(6, int(ctx.params.get("layout.ring_count", 3))))
    amp = float(ctx.params.get("curvature.wave_amplitude_mm", 6.0))
    freq2 = float(ctx.params.get("curvature.wave_frequency", 16.0))

    parts: list[Any] = []
    for r_i in range(rings):
        scale_r = R * (0.35 + 0.62 * (r_i + 1) / rings)
        phase = r_i * math.pi / k

        def fn(t: float, sr: float = scale_r, ph: float = phase) -> tuple[float, float]:
            rad = sr * (0.62 + 0.35 * math.cos(k * t + ph)) + min(amp, sr * 0.15) * math.cos(freq2 * t)
            return (rad * math.cos(t), rad * math.sin(t))

        pts = adaptive_sample_parametric(fn, 0.0, 2.0 * math.pi, chord_error_mm=ctx.chord_error_mm * 2.0, min_segments=120)
        parts.append(stroke_polyline(pts, w, closed=True, quad_segs=4))

    for i in range(k):
        ang = 2.0 * math.pi * i / k
        parts.append(stroke_polyline([(0.0, 0.0), (R * 1.08 * math.cos(ang), R * 1.08 * math.sin(ang))], w * 0.85, quad_segs=4))
    return ConstructionOutput(solid=safe_union(parts), effective_depth=rings)


# ---------------------------------------------------------------------------
# 15. Gielis superformula & superellipses
# ---------------------------------------------------------------------------
def gen_gielis_superformula(ctx: ConstructionContext) -> ConstructionOutput:
    R = ctx.radius_mm * 0.94
    w = float(ctx.params.get("layout.ring_material_width_mm", 3.0))
    m = max(2, min(24, int(ctx.params.get("motif.petal_count", 8))))
    n1 = max(0.3, float(ctx.params.get("curvature.exponent", 1.2)))
    n2 = max(0.3, float(ctx.params.get("motif.tip_sharpness", 0.9)) * 2.0)
    n3 = n2
    rings = max(1, min(6, int(ctx.params.get("layout.ring_count", 4))))

    parts: list[Any] = []
    for r_i in range(rings):
        sr = R * (0.28 + 0.72 * (r_i + 1) / rings)
        phase = r_i * math.pi / m

        def fn(t: float, rad_s: float = sr, ph: float = phase) -> tuple[float, float]:
            ang = t + ph
            c_part = abs(math.cos(m * ang / 4.0)) ** n2
            s_part = abs(math.sin(m * ang / 4.0)) ** n3
            denom = (c_part + s_part) ** (1.0 / n1)
            r = rad_s / max(denom, 0.25)
            r = min(r, rad_s * 1.1)
            return (r * math.cos(t), r * math.sin(t))

        pts = adaptive_sample_parametric(fn, 0.0, 2.0 * math.pi, chord_error_mm=ctx.chord_error_mm * 2.0, min_segments=120)
        parts.append(stroke_polyline(pts, w, closed=True, quad_segs=4))

    for i in range(m):
        ang = 2.0 * math.pi * i / m
        parts.append(stroke_polyline([(0.0, 0.0), (R * 1.1 * math.cos(ang), R * 1.1 * math.sin(ang))], w * 0.85, quad_segs=4))
    return ConstructionOutput(solid=safe_union(parts), effective_depth=rings)


# ---------------------------------------------------------------------------
# 16. Islamic star polygons, strapwork & Stella geometric rosettes
# ---------------------------------------------------------------------------
def _stella_tile(tile_r: float, w_base: float, petal_n: int, sharpness: float, draft: bool) -> Any:
    w = w_base + tile_r * 0.012
    parts: list[Any] = []
    n_t = 16 if draft else 36
    tlist = [i / n_t for i in range(n_t + 1)]

    def loop(zs: list[complex], b: float = w) -> None:
        pts = [_xy(z) for z in zs]
        parts.append(stroke_polyline(pts, b, closed=True, quad_segs=4))

    loop([complex(x, y) * tile_r for x, y in [(1, 1), (-1, 1), (-1, -1), (1, -1)]])
    if tile_r < 12.5:
        loop([cmath.rect(tile_r, j * math.pi / 2.0) for j in range(4)])
        return safe_union(parts)

    n_pet = max(4, min(16, petal_n))
    for j in range(n_pet):
        u = cmath.rect(1.0, j * 2.0 * math.pi / n_pet)
        h = math.sqrt(2.0) if (n_pet == 8 and j % 2 == 1) else 1.0

        def petal(a: float, b: float, d: float, width: float) -> None:
            zs = [
                u * tile_r * (a + (b - a) * t + 1j * s * d * (math.sin(math.pi * t) ** sharpness))
                for s in (1, -1)
                for t in tlist[::s]
            ]
            loop(zs, width)

        petal(0.12, h, 0.239 if (j % 2 == 1) else 0.222, w)
        if tile_r > 30.0:
            petal(0.365, max(0.45, h - 0.145), 0.105, w * 0.8)
        if tile_r > 60.0:
            if j % 2 == 1:
                petal(0.365, max(0.45, h - 0.30), 0.051, max(w * 0.82, 2.0))
            v = u * cmath.rect(1.0, math.pi / n_pet)
            zs2 = [v * tile_r * (0.655 + 0.424 * t + 1j * s * 0.085 * math.sin(math.pi * t)) for s in (1, -1) for t in tlist[::s]]
            loop(zs2, max(w * 0.82, 2.0))

    if tile_r > 30.0:
        loop([cmath.rect(tile_r * (0.39 if i % 2 == 0 else 0.215), i * math.pi / n_pet) for i in range(n_pet * 2)], w * 0.86)
    if tile_r > 60.0:
        loop([cmath.rect(tile_r * (0.91 if i % 2 else 0.937), i * math.pi / n_pet) for i in range(n_pet * 2)], max(w * 0.82, 2.0))
    return safe_union(parts)


def gen_islamic_star_strapwork(ctx: ConstructionContext) -> ConstructionOutput:
    minx, miny, maxx, maxy = ctx.inner_bounds
    hw = 0.5 * (maxx - minx)
    hh = 0.5 * (maxy - miny)
    half = min(hw, hh)
    w = max(float(ctx.params.get("layout.ring_material_width_mm", 3.0)) * 0.65, 1.8)
    petal_n = int(ctx.params.get("motif.petal_count", 8))
    sharpness = float(ctx.params.get("motif.tip_sharpness", 0.9))
    max_depth = min(4, max(0, int(ctx.params.get("recursion.max_depth", 3))))
    shape = ctx.params.get("global.base_shape", "square")

    # Central diamond tile (Stella benchmark)
    center_tile = rotate(_stella_tile(half / math.sqrt(2.0), w, petal_n, sharpness, ctx.draft), 45.0, origin=(0.0, 0.0))
    parts: list[Any] = [center_tile]
    eff_depth = 1
    skipped = 0

    if shape in ("square", "rectangle"):
        # For a right isosceles corner of leg L = half, inscribe a square of side L/2 (half-size r = L/4)
        # and recurse on the two remaining similar right-isosceles triangles!
        r0 = half / 4.0
        tile_cache: dict[float, Any] = {}

        def get_tile(rad: float) -> Any:
            key = round(rad, 3)
            if key not in tile_cache:
                tile_cache[key] = _stella_tile(rad, w, petal_n, sharpness, ctx.draft)
            return tile_cache[key]

        corner_parts: list[Any] = []

        def corner_recurse(x: float, y: float, r: float, depth: int) -> None:
            nonlocal eff_depth, skipped
            if depth <= 0 or r < max(float(ctx.params.get("recursion.min_child_extent_mm", 8.0)) * 0.5, 6.0):
                skipped += 1
                return
            eff_depth = max(eff_depth, max_depth - depth + 1)
            corner_parts.append(translate(get_tile(r), x - r, y - r))
            if depth > 1:
                corner_recurse(x - 2.0 * r, y, r / 2.0, depth - 1)
                corner_recurse(x, y - 2.0 * r, r / 2.0, depth - 1)

        corner_recurse(half, half, r0, max_depth)
        if corner_parts:
            q1 = safe_union(corner_parts)
            for rot in (0.0, 90.0, 180.0, 270.0):
                parts.append(rotate(q1, rot, origin=(0.0, 0.0)))

        # Populate long sides for non-square rectangles (2:1, 3:1 screens)
        if shape == "rectangle" and abs(hw - hh) > 10.0:
            if hw > hh:
                # Tile extra rosette panels along left and right extensions
                side_r = hh * 0.48
                side_tile = _stella_tile(side_r, w, petal_n, sharpness, ctx.draft)
                x_cursor = half + side_r
                while x_cursor - side_r < hw:
                    parts.append(translate(side_tile, x_cursor, 0.0))
                    parts.append(translate(side_tile, -x_cursor, 0.0))
                    # Corner triangles in extension
                    if max_depth >= 2:
                        mini = get_tile(side_r * 0.5)
                        for sy in (-1.0, 1.0):
                            parts.append(translate(mini, x_cursor, sy * (hh - side_r * 0.5)))
                            parts.append(translate(mini, -x_cursor, sy * (hh - side_r * 0.5)))
                    x_cursor += 2.0 * side_r
            else:
                side_r = hw * 0.48
                side_tile = _stella_tile(side_r, w, petal_n, sharpness, ctx.draft)
                y_cursor = half + side_r
                while y_cursor - side_r < hh:
                    parts.append(translate(side_tile, 0.0, y_cursor))
                    parts.append(translate(side_tile, 0.0, -y_cursor))
                    y_cursor += 2.0 * side_r
    else:
        # For circle, hexagon, octagon: add outer Islamic star polygon ring
        star_n = max(6, int(ctx.params.get("motif.star_points", 8)))
        inner_rat = float(ctx.params.get("motif.star_inner_ratio", 0.55))
        pts = [
            _xy(cmath.rect(ctx.radius_mm * (0.98 if i % 2 == 0 else inner_rat), i * math.pi / star_n))
            for i in range(star_n * 2)
        ]
        parts.append(stroke_polyline(pts, w * 1.2, closed=True, quad_segs=4))

    return ConstructionOutput(solid=safe_union(parts), effective_depth=eff_depth, skipped_branches=skipped)


# ---------------------------------------------------------------------------
# 17. Penrose P2 (kite/dart) & P3 (rhomb) Robinson triangle subdivision
# ---------------------------------------------------------------------------
def gen_penrose_tiling(ctx: ConstructionContext) -> ConstructionOutput:
    R = ctx.radius_mm * 1.05
    w = float(ctx.params.get("layout.ring_material_width_mm", 2.6))
    depth = min(4 if not ctx.draft else 3, max(1, int(ctx.params.get("recursion.max_depth", 3))))
    phi = (1.0 + math.sqrt(5.0)) / 2.0

    # Initialize 10 Robinson triangles in a wheel (P3 rhomb subdivision)
    triangles: list[tuple[int, complex, complex, complex]] = []
    for i in range(10):
        b = cmath.rect(R, (2 * i - 1) * math.pi / 10.0)
        c = cmath.rect(R, (2 * i + 1) * math.pi / 10.0)
        if i % 2 == 0:
            b, c = c, b
        triangles.append((0, 0j, b, c))

    for _ in range(depth):
        nxt: list[tuple[int, complex, complex, complex]] = []
        for color, a, b, c in triangles:
            if color == 0:
                p = a + (b - a) / phi
                nxt.append((0, c, p, b))
                nxt.append((1, p, c, a))
            else:
                q = b + (a - b) / phi
                r = b + (c - b) / phi
                nxt.append((1, r, c, a))
                nxt.append((1, q, r, b))
                nxt.append((0, r, q, a))
        triangles = nxt

    edge_set: set[tuple[tuple[int, int], tuple[int, int]]] = set()
    parts: list[Any] = []
    for _, a, b, c in triangles:
        for u, v in ((a, b), (b, c)):
            k1 = (round(u.real * 20), round(u.imag * 20))
            k2 = (round(v.real * 20), round(v.imag * 20))
            ek = (k1, k2) if k1 < k2 else (k2, k1)
            if ek not in edge_set:
                edge_set.add(ek)
                parts.append(stroke_polyline([_xy(u), _xy(v)], w, quad_segs=3))

    return ConstructionOutput(solid=safe_union(parts), effective_depth=depth)


# ---------------------------------------------------------------------------
# 18. Guilloche & nested harmonic curve envelopes
# ---------------------------------------------------------------------------
def gen_guilloche_envelope(ctx: ConstructionContext) -> ConstructionOutput:
    R = ctx.radius_mm * 0.94
    w = float(ctx.params.get("layout.ring_material_width_mm", 2.6))
    rings = max(2, min(8, int(ctx.params.get("layout.ring_count", 4))))
    freq = max(3.0, float(ctx.params.get("curvature.wave_frequency", 12.0)))
    amp = min(R * 0.14, max(3.0, float(ctx.params.get("curvature.wave_amplitude_mm", 8.0))))

    parts: list[Any] = []
    for r_i in range(rings):
        base_r = R * (0.30 + 0.65 * (r_i + 1) / rings)
        phase = r_i * math.pi / 3.0
        n_pts = 96 if ctx.draft else 220
        ts = np.linspace(0.0, 2.0 * math.pi, n_pts, endpoint=False)
        pts = [
            (
                (base_r + amp * math.sin(freq * t + phase) * math.cos(2.0 * t)) * math.cos(t),
                (base_r + amp * math.sin(freq * t + phase) * math.cos(2.0 * t)) * math.sin(t),
            )
            for t in ts
        ]
        parts.append(stroke_polyline(pts, w, closed=True, quad_segs=4))

    parts.append(ring_band(0.0, 0.0, R * 0.25, w, quad_segs=32))
    for i in range(int(max(4, min(16, freq)))):
        ang = 2.0 * math.pi * i / int(max(4, min(16, freq)))
        parts.append(stroke_polyline([(R * 0.25 * math.cos(ang), R * 0.25 * math.sin(ang)), (R * 1.05 * math.cos(ang), R * 1.05 * math.sin(ang))], w * 0.85, quad_segs=4))
    return ConstructionOutput(solid=safe_union(parts), effective_depth=rings)


def register_foundation_constructions() -> None:
    specs = [
        ConstructionSpec(
            "compass_rosette", "Compass Rosette & Flower of Life", "foundation", "foundation",
            "Overlapping equal circles r_c centered at d*exp(i*2*pi*k/N); vesica piscis & Seed/Flower of Life.",
            "Dihedral D_n", ("primary_layout", "motif", "infill"), 1.0, "Ring count & symmetry order",
            gen_compass_rosette, variants=("compass_12", "seed_of_life", "flower_of_life", "flower_of_life_lattice", "vesica_piscis"),
        ),
        ConstructionSpec(
            "tangent_ring_packing", "Tangent Ring Packing (Luna)", "foundation", "foundation",
            "r = R*sin(pi/N)/(1 + sin(pi/N)), d = R - r, central radius R - 2r, counter-rotating spiral flowers.",
            "Cyclic C_n / Dihedral D_n", ("primary_layout", "motif"), 1.6, "Max depth & min child extent",
            gen_tangent_ring_packing, variants=("luna_8_6", "corona_12", "nested_spiral_disks"),
        ),
        ConstructionSpec(
            "apollonian_gasket", "Apollonian Gasket", "foundation", "foundation",
            "Descartes' Circle Theorem: k4 = k1 + k2 + k3 +- 2*sqrt(k1*k2 + k2*k3 + k3*k1).",
            "Dihedral D_2", ("primary_layout", "infill"), 1.8, "Max depth, min radius, circle cap",
            gen_apollonian_gasket, variants=("symmetric_strip", "triple_tangent"),
        ),
        ConstructionSpec(
            "sierpinski_triangle", "Sierpinski Triangle", "foundation", "foundation",
            "Recursive midpoint triangle subdivision with scale 1/2 across 3 or 6 sectors.",
            "Dihedral D_3 / D_6", ("primary_layout", "infill", "recursive_child"), 1.2, "Max depth & min edge length",
            gen_sierpinski_triangle, variants=("hex_sierpinski", "tri_sierpinski"),
        ),
        ConstructionSpec(
            "sierpinski_carpet", "Sierpinski Carpet", "foundation", "foundation",
            "Recursive 3x3 rectangular partition omitting central cell with structural tie bars.",
            "Dihedral D_4 / D_2", ("primary_layout", "infill"), 1.4, "Max depth & min cell extent",
            gen_sierpinski_carpet, variants=("carpet_classic", "rect_partition"),
        ),
        ConstructionSpec(
            "koch_snowflake", "Koch Snowflake & Border", "foundation", "foundation",
            "Recursive trisection with equilateral peak exp(i*pi/3) on polygon edges.",
            "Dihedral D_n", ("primary_layout", "border", "motif"), 1.3, "Max depth <= 4",
            gen_koch_snowflake, variants=("snowflake_6", "antisnowflake", "internal_border"),
        ),
        ConstructionSpec(
            "vogel_phyllotaxis", "Fibonacci & Vogel Phyllotaxis", "foundation", "foundation",
            "r_n = c*sqrt(n), theta_n = n * pi*(3 - sqrt(5)) (golden angle 137.508 deg).",
            "Spiral parastichy", ("primary_layout", "infill"), 1.5, "Seed count cap & min cell radius",
            gen_vogel_phyllotaxis, variants=("sunflower_8_13", "golden_cells"),
        ),
        ConstructionSpec(
            "golden_pentagons", "Golden-Ratio Pentagons", "foundation", "foundation",
            "Recursive pentagonal subdivision scaled by 1/phi^2 = (3 - sqrt(5))/2.",
            "Dihedral D_5", ("primary_layout", "motif", "recursive_child"), 1.4, "Max depth & min radius",
            gen_golden_pentagons, variants=("pentagram_nest", "durer_pentagons"),
        ),
        ConstructionSpec(
            "voronoi_cells", "Voronoi Cells (Centroidal)", "foundation", "foundation",
            "Clipped Voronoi tessellation of symmetric sites with Lloyd centroidal relaxation.",
            "Dihedral D_n", ("primary_layout", "infill"), 1.5, "Site count & relaxation iterations",
            gen_voronoi_cells, variants=("radial_voronoi", "relaxed_cellular"),
        ),
        ConstructionSpec(
            "delaunay_mesh", "Delaunay Triangulation", "foundation", "foundation",
            "Dual Delaunay triangulation with deterministic canonical tie-breaking for cocircular sites.",
            "Dihedral D_n", ("primary_layout", "infill"), 1.3, "Site count cap",
            gen_delaunay_mesh, variants=("radial_mesh", "crystal_net"),
        ),
        ConstructionSpec(
            "lsystem_botanical", "Botanical Fern & L-Systems (Felce)", "foundation", "foundation",
            "Leaf outline x = +-W*sin(pi*t)^p, y = H*t with recursive branched venation.",
            "Dihedral D_8", ("primary_layout", "motif"), 1.7, "Depth & vein count",
            gen_lsystem_botanical, variants=("felce_fronds", "binary_tree", "ternary_botanical"),
        ),
        ConstructionSpec(
            "hypotrochoid", "Hypotrochoids & Hypocycloids", "foundation", "foundation",
            "x = (R-r)cos(t) + d*cos((R-r)t/r), y = (R-r)sin(t) - d*sin((R-r)t/r) over reduced period 2*pi*q.",
            "Dihedral D_p", ("primary_layout", "motif", "inlay"), 1.2, "Reduced rational period & chord error",
            gen_hypotrochoid, variants=("deltoid_3", "astroid_4", "spiro_7_2"),
        ),
        ConstructionSpec(
            "epitrochoid", "Epitrochoids & Epicycloids", "foundation", "foundation",
            "x = (R+r)cos(t) - d*cos((R+r)t/r), y = (R+r)sin(t) - d*sin((R+r)t/r) over reduced period 2*pi*q.",
            "Dihedral D_p", ("primary_layout", "motif", "inlay"), 1.2, "Reduced rational period & chord error",
            gen_epitrochoid, variants=("cardioid_1", "nephroid_2", "epirosette_8"),
        ),
        ConstructionSpec(
            "polar_rose", "Polar Roses & Rhodonea", "foundation", "foundation",
            "r(theta) = R*(a + b*cos(k*theta + phi)) + A*cos(f2*theta).",
            "Dihedral D_k", ("primary_layout", "motif", "inlay"), 1.1, "Adaptive chord error",
            gen_polar_rose, variants=("rhodonea_8", "multi_harmonic_rose"),
        ),
        ConstructionSpec(
            "gielis_superformula", "Gielis Superformula & Superellipses", "foundation", "foundation",
            "r(theta) = (|cos(m*theta/4)|^n2 + |sin(m*theta/4)|^n3)^(-1/n1).",
            "Dihedral D_m", ("primary_layout", "motif", "border"), 1.1, "Adaptive chord error",
            gen_gielis_superformula, variants=("superellipse", "starfish_superformula"),
        ),
        ConstructionSpec(
            "islamic_star_strapwork", "Islamic Star & Stella Rosette", "foundation", "foundation",
            "Nested 8-point star & pointed petals in central diamond with recursive L/2 right-isosceles corner subdivision.",
            "Dihedral D_4 / D_8", ("primary_layout", "motif", "border"), 1.5, "Max depth & min tile radius",
            gen_islamic_star_strapwork, variants=("stella_classic", "octagonal_strapwork", "rect_rosette_screen"),
        ),
        ConstructionSpec(
            "penrose_tiling", "Penrose P2/P3 Tiling", "foundation", "foundation",
            "Robinson triangle golden-ratio inflation/subdivision with 5-fold quasicrystalline symmetry.",
            "Dihedral D_5 / D_10", ("primary_layout", "infill"), 1.7, "Max depth <= 4",
            gen_penrose_tiling, variants=("penrose_p3_rhomb", "penrose_p2_kite_dart"),
        ),
        ConstructionSpec(
            "guilloche_envelope", "Guilloche Harmonic Envelopes", "foundation", "foundation",
            "Nested harmonic waves r(t) = R_i + A*sin(f*t + phi)*cos(2*t) bound by radial ribs.",
            "Dihedral D_f", ("primary_layout", "border", "inlay"), 1.2, "Ring count & sample cap",
            gen_guilloche_envelope, variants=("engine_turned_rosette", "harmonic_band"),
        ),
    ]
    for s in specs:
        register_construction(s)
