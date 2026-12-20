"""Extended Circle Systems constructions for Mandala Studio (7 families).

Implements:
- steiner_chain: Concentric & Möbius-mapped non-concentric Steiner chains
- arbelos_pappus: Arbelos & exact inverted Pappus chain of tangent circles
- ford_circles: Exact Möbius-disk & sector Ford circle packings
- circle_inversion: Circle-inversion images z -> R^2 / conj(z) of lattices
- orthogonal_circle_net: Bipolar coaxial orthogonal circle pencils
- farey_circles: Farey sequence tangent circles and orthogonal neighbor arcs
- inscribed_polygons: Recursively inscribed twisted polygons with radial ties
"""

from __future__ import annotations

import cmath
import math
from typing import Any

import numpy as np
from shapely.geometry import Point, Polygon

from mandala_core.constructions.base import (
    ConstructionContext,
    ConstructionOutput,
    ConstructionSpec,
    register_construction,
    safe_union,
)
from mandala_core.primitives import ring_band, stroke_polyline


def _xy(z: complex) -> tuple[float, float]:
    return (float(z.real), float(z.imag))


def _circumcircle(p1: complex, p2: complex, p3: complex) -> tuple[complex, float] | None:
    """Return (center, radius) of circle through 3 complex points, or None if collinear."""
    x1, y1 = p1.real, p1.imag
    x2, y2 = p2.real, p2.imag
    x3, y3 = p3.real, p3.imag
    denom = 2.0 * (x1 * (y2 - y3) + x2 * (y3 - y1) + x3 * (y1 - y2))
    if abs(denom) < 1e-9:
        return None
    n1 = x1 * x1 + y1 * y1
    n2 = x2 * x2 + y2 * y2
    n3 = x3 * x3 + y3 * y3
    ux = (n1 * (y2 - y3) + n2 * (y3 - y1) + n3 * (y1 - y2)) / denom
    uy = (n1 * (x3 - x2) + n2 * (x1 - x3) + n3 * (x2 - x1)) / denom
    c = complex(ux, uy)
    return (c, abs(p1 - c))


def _invert_circle(c: complex, r: float, center: complex, inv_r: float) -> tuple[complex, float] | None:
    """Invert circle (c, r) across circle (center, inv_r); returns None if image is a line."""
    w = c - center
    denom = (w.real * w.real + w.imag * w.imag) - r * r
    if abs(denom) < 1e-6 * inv_r * inv_r:
        return None
    s = (inv_r * inv_r) / denom
    c_inv = center + s * w
    r_inv = abs(s) * r
    return (c_inv, r_inv)


def _mobius_disk_circle(c: complex, r: float, alpha: float) -> tuple[complex, float]:
    """Map circle (c, r) inside unit disk under M(w) = (w + alpha) / (1 + alpha * w)."""
    if abs(alpha) < 1e-9:
        return (c, r)

    def m(w: complex) -> complex:
        return (w + alpha) / (1.0 + alpha * w)

    res = _circumcircle(m(c + r), m(c - r), m(c + 1j * r))
    if res is None:
        return (m(c), r)
    return res


def _radial_spokes(r_in: float, r_out: float, count: int, width: float, offset_rad: float = 0.0) -> list[Any]:
    spokes: list[Any] = []
    for i in range(max(2, count)):
        ang = offset_rad + 2.0 * math.pi * i / max(2, count)
        p0 = (r_in * math.cos(ang), r_in * math.sin(ang))
        p1 = (r_out * math.cos(ang), r_out * math.sin(ang))
        spokes.append(stroke_polyline([p0, p1], width, quad_segs=3))
    return spokes


def _stroke_circle_arc_pts(c: complex, r: float, n_pts: int) -> list[tuple[float, float]]:
    return [_xy(c + cmath.rect(r, 2.0 * math.pi * k / n_pts)) for k in range(n_pts)]


# ---------------------------------------------------------------------------
# 1. Steiner Chain
# ---------------------------------------------------------------------------
def gen_steiner_chain(ctx: ConstructionContext) -> ConstructionOutput:
    R = ctx.radius_mm * 0.94
    w = max(1.5, min(float(ctx.params.get("layout.ring_material_width_mm", 2.8)), R * 0.08))
    n = max(4, min(20, int(ctx.params.get("motif.petal_count", 8))))
    depth = max(1, min(3, int(ctx.params.get("recursion.max_depth", 2))))
    variant = str(ctx.coefficients.get("variant", "nonconcentric"))
    intensity = float(ctx.params.get("variation.intensity", 0.0))
    qsegs = 16 if ctx.draft else 48

    alpha = 0.0 if variant == "concentric" else 0.28
    if intensity > 0.0 and variant != "concentric":
        alpha = max(0.10, min(0.48, alpha + ctx.rng.uniform(-0.10, 0.10) * intensity))
    rot_phase = math.radians(float(ctx.params.get("symmetry.start_angle_deg", 0.0)))

    s = math.sin(math.pi / n)
    r_c = s / (1.0 + s)
    r_in = (1.0 - s) / (1.0 + s)
    d_c = 1.0 - r_c

    parts: list[Any] = [ring_band(0.0, 0.0, R, w * 1.1, quad_segs=qsegs)]
    lines: list[list[tuple[float, float]]] = []

    c_in_u, r_in_u = _mobius_disk_circle(0j, r_in, alpha)
    c_in = c_in_u * R
    rad_in = r_in_u * R
    parts.append(ring_band(c_in.real, c_in.imag, rad_in, w, quad_segs=qsegs))

    # Inner core ring & spokes inside inner bounding circle
    core_open = max(rad_in * 0.28, float(ctx.params.get("layout.central_opening_mm", 8.0)) * 0.5)
    if rad_in > core_open + w:
        parts.append(ring_band(c_in.real, c_in.imag, core_open, w * 0.9, quad_segs=qsegs))
        for i in range(min(n, 12)):
            ang = rot_phase + 2.0 * math.pi * i / min(n, 12)
            p0 = c_in + cmath.rect(core_open, ang)
            p1 = c_in + cmath.rect(rad_in, ang)
            parts.append(stroke_polyline([_xy(p0), _xy(p1)], w * 0.8, quad_segs=3))

    for k in range(n):
        ang = rot_phase + 2.0 * math.pi * k / n
        c_k_u, r_k_u = _mobius_disk_circle(cmath.rect(d_c, ang), r_c, alpha)
        c_k = c_k_u * R
        rad_k = r_k_u * R
        parts.append(ring_band(c_k.real, c_k.imag, rad_k, w * 0.92, quad_segs=qsegs))
        lines.append([_xy(c_in), _xy(c_k)])
        # Nested sub-chain or inner petal ring inside large chain circles
        if depth >= 2 and rad_k > w * 3.5:
            sub_n = 5 if ctx.draft else 6
            sub_s = math.sin(math.pi / sub_n)
            sub_r = rad_k * sub_s / (1.0 + sub_s)
            sub_d = rad_k - sub_r
            parts.append(ring_band(c_k.real, c_k.imag, max(rad_k - 2.0 * sub_r, w * 1.4), w * 0.72, quad_segs=qsegs // 2))
            if depth >= 3 and rad_k > w * 5.0:
                for j in range(sub_n):
                    sc = c_k + cmath.rect(sub_d, ang + 2.0 * math.pi * j / sub_n)
                    parts.append(ring_band(sc.real, sc.imag, sub_r, w * 0.65, quad_segs=max(10, qsegs // 3)))
            else:
                parts.extend(
                    stroke_polyline([_xy(c_k), _xy(c_k + cmath.rect(rad_k, ang + j * 2.0 * math.pi / 4))], w * 0.7, quad_segs=3)
                    for j in range(4)
                )

    # Ensure outer ring and inner disk are tied along symmetry axis
    parts.append(stroke_polyline([(-R, 0.0), (R, 0.0)], w * 0.8, quad_segs=3))
    return ConstructionOutput(solid=safe_union(parts), construction_lines=lines, effective_depth=depth)


# ---------------------------------------------------------------------------
# 2. Arbelos & Pappus Chain
# ---------------------------------------------------------------------------
def gen_arbelos_pappus(ctx: ConstructionContext) -> ConstructionOutput:
    R = ctx.radius_mm * 0.94
    w = max(1.5, min(float(ctx.params.get("layout.ring_material_width_mm", 2.8)), R * 0.08))
    max_n = min(6 if ctx.draft else 12, max(3, int(ctx.params.get("recursion.max_depth", 3)) * 3))
    t_split = max(0.24, min(0.68, float(ctx.params.get("motif.length_ratio", 0.38))))
    intensity = float(ctx.params.get("variation.intensity", 0.0))
    if intensity > 0.0:
        t_split = max(0.22, min(0.72, t_split + ctx.rng.uniform(-0.08, 0.08) * intensity))
    qsegs = 16 if ctx.draft else 44

    a = R * t_split
    b = R * (1.0 - t_split)
    inv_center = complex(-R, 0.0)
    inv_r = 2.0 * R

    # In inverted plane around A=(-R, 0): outer circle -> x = R, left circle -> x = -R + 2*R^2/a
    x_right = R
    x_left = -R + (2.0 * R * R) / a
    x_mid = 0.5 * (x_right + x_left)
    r_inv = 0.5 * abs(x_left - x_right)

    parts: list[Any] = [
        ring_band(0.0, 0.0, R, w * 1.1, quad_segs=qsegs),
        ring_band(-R + a, 0.0, a, w, quad_segs=qsegs),
        ring_band(R - b, 0.0, b, w, quad_segs=qsegs),
        stroke_polyline([(-R, 0.0), (R, 0.0)], w * 0.9, quad_segs=3),
    ]
    lines: list[list[tuple[float, float]]] = []
    eff = 0
    skipped = 0

    for n in range(1, max_n + 1):
        for sgn in (1.0, -1.0):
            c_p_inv = complex(x_mid, sgn * 2.0 * n * r_inv)
            res = _invert_circle(c_p_inv, r_inv, inv_center, inv_r)
            if res is None:
                continue
            c_p, r_p = res
            if r_p < max(w * 0.75, 2.2):
                skipped += 1
                continue
            eff = max(eff, n)
            parts.append(ring_band(c_p.real, c_p.imag, r_p, w * 0.85, quad_segs=max(12, qsegs // 2)))
            lines.append([_xy(inv_center), _xy(c_p)])

    # Add inner rosette ribs inside the two main semicircles for structural balance
    for c_sub, r_sub in ((complex(-R + a, 0.0), a), (complex(R - b, 0.0), b)):
        if r_sub > w * 4.0:
            parts.append(ring_band(c_sub.real, c_sub.imag, r_sub * 0.45, w * 0.8, quad_segs=max(14, qsegs // 2)))
            parts.append(
                stroke_polyline(
                    [_xy(c_sub - complex(0.0, r_sub)), _xy(c_sub + complex(0.0, r_sub))],
                    w * 0.75,
                    quad_segs=3,
                )
            )

    return ConstructionOutput(solid=safe_union(parts), construction_lines=lines, effective_depth=eff, skipped_branches=skipped)


# ---------------------------------------------------------------------------
# 3. Ford Circles
# ---------------------------------------------------------------------------
def gen_ford_circles(ctx: ConstructionContext) -> ConstructionOutput:
    R = ctx.radius_mm * 0.94
    w = max(1.4, min(float(ctx.params.get("layout.ring_material_width_mm", 2.6)), R * 0.08))
    q_max = 5 if ctx.draft else min(8, 4 + int(ctx.params.get("recursion.max_depth", 3)))
    variant = str(ctx.coefficients.get("variant", "mobius_disk"))
    order = max(4, min(16, int(ctx.params.get("symmetry.order", 8))))
    qsegs = 14 if ctx.draft else 36

    parts: list[Any] = [ring_band(0.0, 0.0, R, w * 1.1, quad_segs=qsegs)]
    lines: list[list[tuple[float, float]]] = []
    skipped = 0

    if variant == "radial_border":
        # Pack Ford circles for p/q in [0, 1] inside each angular sector along the outer rim
        sector_ang = 2.0 * math.pi / order
        fracs: list[tuple[int, int]] = [(0, 1)]
        for q in range(1, q_max + 1):
            for p in range(1, q + 1):
                if math.gcd(p, q) == 1:
                    fracs.append((p, q))
        base_rad = R * (sector_ang / (2.0 * math.pi)) * 0.92
        for s_idx in range(order):
            a0 = s_idx * sector_ang
            for p, q in fracs:
                if p == q and s_idx > 0:
                    continue
                rad_c = min(R * 0.28, base_rad / (2.0 * q * q))
                if rad_c < max(w * 0.65, 2.0):
                    skipped += 1
                    continue
                ang = a0 + (p / q) * sector_ang
                dist = R - rad_c
                cx, cy = dist * math.cos(ang), dist * math.sin(ang)
                parts.append(ring_band(cx, cy, rad_c, w * 0.8, quad_segs=max(10, qsegs // 2)))
        parts.append(ring_band(0.0, 0.0, R * 0.42, w, quad_segs=qsegs))
        parts.extend(_radial_spokes(R * 0.42, R, order, w * 0.85))
    else:
        # Exact Möbius transform T(z) = R * (z - i) / (z + i) maps upper half-plane to |w| < R
        def mobius(z: complex) -> complex:
            return R * (z - 1j) / (z + 1j)

        # Include infinity horocycle image: circle centered at (R/2, 0), radius R/2
        parts.append(ring_band(R * 0.5, 0.0, R * 0.5, w * 0.95, quad_segs=qsegs))
        max_p_span = 4
        for q in range(1, q_max + 1):
            for p in range(-max_p_span * q, max_p_span * q + 1):
                if math.gcd(abs(p), q) != 1:
                    continue
                r_f = 1.0 / (2.0 * q * q)
                c_f = complex(p / q, r_f)
                res = _circumcircle(mobius(c_f + r_f), mobius(c_f - r_f), mobius(c_f + 1j * r_f))
                if res is None:
                    continue
                c_m, r_m = res
                if r_m < max(w * 0.65, 1.8) or abs(c_m) + r_m > R * 1.03:
                    skipped += 1
                    continue
                parts.append(ring_band(c_m.real, c_m.imag, r_m, w * 0.82, quad_segs=max(10, qsegs // 2)))
                lines.append([(0.0, 0.0), _xy(c_m)])

        parts.append(stroke_polyline([(-R, 0.0), (R, 0.0)], w * 0.85, quad_segs=3))

    return ConstructionOutput(solid=safe_union(parts), construction_lines=lines, effective_depth=q_max, skipped_branches=skipped)


# ---------------------------------------------------------------------------
# 4. Circle Inversion
# ---------------------------------------------------------------------------
def gen_circle_inversion(ctx: ConstructionContext) -> ConstructionOutput:
    R = ctx.radius_mm * 0.94
    w = max(1.4, min(float(ctx.params.get("layout.ring_material_width_mm", 2.6)), R * 0.08))
    rings = max(2, min(5, int(ctx.params.get("layout.ring_count", 3))))
    order = max(4, min(16, int(ctx.params.get("symmetry.order", 8))))
    variant = str(ctx.coefficients.get("variant", "inverted_grid"))
    qsegs = 14 if ctx.draft else 36

    R_inv = R * 0.62
    parts: list[Any] = [
        ring_band(0.0, 0.0, R, w * 1.1, quad_segs=qsegs),
        ring_band(0.0, 0.0, R_inv, w * 0.95, quad_segs=qsegs),
    ]
    lines: list[list[tuple[float, float]]] = []
    skipped = 0

    if variant == "inverted_apollonian":
        base_r = R * 0.24
        for ring_i in range(1, rings + 1):
            dist = R_inv * (0.45 + 0.45 * ring_i)
            for k in range(order):
                ang = 2.0 * math.pi * (k + 0.5 * (ring_i % 2)) / order
                c0 = cmath.rect(dist, ang)
                r0 = base_r * (0.75 ** (ring_i - 1))
                inv = _invert_circle(c0, r0, 0j, R_inv)
                if inv is None:
                    continue
                ci, ri = inv
                if ri < max(w * 0.6, 2.0) or abs(ci) - ri > R:
                    skipped += 1
                    continue
                parts.append(ring_band(ci.real, ci.imag, ri, w * 0.82, quad_segs=max(10, qsegs // 2)))
    else:
        # Cartesian circle lattice inverted across z -> R_inv^2 / conj(z)
        grid_n = 2 if ctx.draft else min(4, rings + 1)
        step = R_inv * 0.62
        circ_r = step * 0.48
        for ix in range(-grid_n, grid_n + 1):
            for iy in range(-grid_n, grid_n + 1):
                if ix == 0 and iy == 0:
                    continue
                c0 = complex(ix * step, iy * step)
                if abs(c0) < step * 0.5:
                    continue
                inv = _invert_circle(c0, circ_r, 0j, R_inv)
                if inv is None:
                    continue
                ci, ri = inv
                if ri < max(w * 0.65, 2.0) or abs(ci) - ri > R:
                    skipped += 1
                    continue
                parts.append(ring_band(ci.real, ci.imag, ri, w * 0.8, quad_segs=max(10, qsegs // 2)))
                lines.append([(0.0, 0.0), _xy(ci)])

    spoke_count = order * 2 if variant == "inverted_apollonian" else min(order, 8)
    parts.extend(_radial_spokes(0.0, R, spoke_count, w * 0.8))
    clip_disk = Point(0.0, 0.0).buffer(R + w * 0.6, quad_segs=qsegs)
    solid = safe_union(parts).intersection(clip_disk)
    solid = safe_union([solid, ring_band(0.0, 0.0, R, w * 1.1, quad_segs=qsegs)])
    return ConstructionOutput(solid=solid, construction_lines=lines, effective_depth=rings, skipped_branches=skipped)


# ---------------------------------------------------------------------------
# 5. Orthogonal Circle Net (Bipolar Coaxial Pencils)
# ---------------------------------------------------------------------------
def gen_orthogonal_circle_net(ctx: ConstructionContext) -> ConstructionOutput:
    R = ctx.radius_mm * 0.94
    w = max(1.4, min(float(ctx.params.get("layout.ring_material_width_mm", 2.6)), R * 0.08))
    rings = max(2, min(7, int(ctx.params.get("layout.ring_count", 4))))
    n_hyp = (3 if ctx.draft else min(8, rings + 2))
    n_ell = (3 if ctx.draft else min(8, rings + 2))
    qsegs = 18 if ctx.draft else 44

    a = R * 0.46
    parts: list[Any] = [
        ring_band(0.0, 0.0, R, w * 1.1, quad_segs=qsegs),
        stroke_polyline([(-R, 0.0), (R, 0.0)], w * 0.85, quad_segs=3),
        stroke_polyline([(0.0, -R), (0.0, R)], w * 0.85, quad_segs=3),
    ]
    lines: list[list[tuple[float, float]]] = [[(-a, 0.0), (a, 0.0)]]

    # Hyperbolic pencil: passes through (-a, 0) and (a, 0)
    for k in range(1, n_hyp + 1):
        alpha = (math.pi * 0.45) * k / (n_hyp + 1)
        cy = a / math.tan(alpha)
        rad = a / math.sin(alpha)
        for sgn in (1.0, -1.0):
            parts.append(ring_band(0.0, sgn * cy, rad, w * 0.82, quad_segs=qsegs))

    # Elliptic pencil: orthogonal to hyperbolic pencil, surrounding poles (-a, 0) and (a, 0)
    for j in range(1, n_ell + 1):
        u = 0.35 + 1.35 * (j - 1) / max(1, n_ell - 1)
        cx = a / math.tanh(u)
        rad = a / math.sinh(u)
        if rad >= max(w * 0.7, 2.0):
            for sgn in (1.0, -1.0):
                parts.append(ring_band(sgn * cx, 0.0, rad, w * 0.82, quad_segs=qsegs))

    clip_disk = Point(0.0, 0.0).buffer(R + w * 0.55, quad_segs=qsegs)
    solid = safe_union(parts).intersection(clip_disk)
    solid = safe_union([solid, ring_band(0.0, 0.0, R, w * 1.1, quad_segs=qsegs)])
    return ConstructionOutput(solid=solid, construction_lines=lines, effective_depth=n_hyp)


# ---------------------------------------------------------------------------
# 6. Farey Circles & Geodesic Arcs
# ---------------------------------------------------------------------------
def gen_farey_circles(ctx: ConstructionContext) -> ConstructionOutput:
    R = ctx.radius_mm * 0.94
    w = max(1.4, min(float(ctx.params.get("layout.ring_material_width_mm", 2.6)), R * 0.08))
    n_farey = 4 if ctx.draft else min(7, 3 + int(ctx.params.get("recursion.max_depth", 3)))
    order = max(3, min(12, int(ctx.params.get("symmetry.order", 6))))
    qsegs = 14 if ctx.draft else 36

    # Generate Farey sequence F_n in [0, 1]
    farey: list[tuple[int, int]] = [(0, 1)]
    a, b, c, d = 0, 1, 1, n_farey
    while c <= n_farey:
        k = (n_farey + b) // d
        a, b, c, d = c, d, k * c - a, k * d - b
        farey.append((a, b))

    parts: list[Any] = [ring_band(0.0, 0.0, R, w * 1.1, quad_segs=qsegs)]
    lines: list[list[tuple[float, float]]] = []
    skipped = 0
    sector_ang = 2.0 * math.pi / order
    arc_steps = 12 if ctx.draft else 24

    for s_idx in range(order):
        a0 = s_idx * sector_ang
        pts_boundary: list[complex] = []
        for p, q in farey:
            ang = a0 + (p / q) * sector_ang
            pts_boundary.append(cmath.rect(R, ang))
            if p == q and s_idx > 0:
                continue
            rad_c = min(R * 0.24, (R * sector_ang / (2.0 * math.pi)) * 0.95 / (2.0 * q * q))
            if rad_c < max(w * 0.65, 2.0):
                skipped += 1
                continue
            center = cmath.rect(R - rad_c, ang)
            parts.append(ring_band(center.real, center.imag, rad_c, w * 0.78, quad_segs=max(10, qsegs // 2)))

        # Orthogonal hyperbolic geodesic arcs between consecutive Farey points
        for idx in range(len(pts_boundary) - 1):
            z1 = pts_boundary[idx]
            z2 = pts_boundary[idx + 1]
            mid_ang = cmath.phase(z1 + z2)
            chord_ang = abs(cmath.phase(z2 / z1))
            if chord_ang < 0.04 or chord_ang > math.pi - 0.04:
                parts.append(stroke_polyline([_xy(z1), _xy(z2)], w * 0.7, quad_segs=3))
                continue
            # Orthogonal circle center & radius
            c_dist = R / math.cos(0.5 * chord_ang)
            r_ortho = R * math.tan(0.5 * chord_ang)
            c_ortho = cmath.rect(c_dist, mid_ang)
            th1 = cmath.phase(z1 - c_ortho)
            th2 = cmath.phase(z2 - c_ortho)
            dth = (th2 - th1 + math.pi) % (2.0 * math.pi) - math.pi
            arc_pts = [_xy(c_ortho + cmath.rect(r_ortho, th1 + dth * (t / arc_steps))) for t in range(arc_steps + 1)]
            parts.append(stroke_polyline(arc_pts, w * 0.72, quad_segs=3))
            lines.append([_xy(z1), _xy(z2)])

    core_r = max(R * 0.22, float(ctx.params.get("layout.central_opening_mm", 8.0)))
    parts.append(ring_band(0.0, 0.0, core_r, w, quad_segs=qsegs))
    parts.extend(_radial_spokes(core_r, R, order, w * 0.85))
    return ConstructionOutput(solid=safe_union(parts), construction_lines=lines, effective_depth=n_farey, skipped_branches=skipped)


# ---------------------------------------------------------------------------
# 7. Recursively Inscribed Rotated Polygons
# ---------------------------------------------------------------------------
def gen_inscribed_polygons(ctx: ConstructionContext) -> ConstructionOutput:
    R = ctx.radius_mm * 0.94
    w = max(1.4, min(float(ctx.params.get("layout.ring_material_width_mm", 2.6)), R * 0.08))
    sides = max(3, min(14, int(ctx.params.get("motif.polygon_sides", 6))))
    depth_param = max(1, min(8, int(ctx.params.get("recursion.max_depth", 4))))
    steps = (depth_param * 2) if ctx.draft else (depth_param * 3 + 2)
    twist_deg = float(ctx.params.get("recursion.rotation_per_gen_deg", 12.0))
    t_frac = max(0.08, min(0.42, abs(twist_deg) / 90.0 + 0.14))
    if twist_deg < 0.0:
        t_frac = 1.0 - t_frac
    min_ext = max(float(ctx.params.get("recursion.min_child_extent_mm", 8.0)) * 0.6, w * 2.0)
    qsegs = 16 if ctx.draft else 40

    poly_pts = [cmath.rect(R, 2.0 * math.pi * i / sides) for i in range(sides)]
    parts: list[Any] = [ring_band(0.0, 0.0, R, w * 1.05, quad_segs=qsegs)]
    lines: list[list[tuple[float, float]]] = []
    eff = 0
    skipped = 0

    for gen in range(steps):
        rad_cur = abs(poly_pts[0])
        if rad_cur < min_ext:
            skipped += 1
            break
        eff = gen + 1
        pts_xy = [_xy(p) for p in poly_pts]
        parts.append(stroke_polyline(pts_xy, w * max(0.65, 1.0 - 0.025 * gen), closed=True, quad_segs=4))
        poly_pts = [
            (1.0 - t_frac) * poly_pts[i] + t_frac * poly_pts[(i + 1) % sides]
            for i in range(sides)
        ]

    # Connect nested rings cleanly with radial spokes & core ring
    inner_r = max(abs(poly_pts[0]), min_ext * 0.8)
    parts.append(ring_band(0.0, 0.0, inner_r, w * 0.9, quad_segs=qsegs))
    parts.extend(_radial_spokes(inner_r, R, sides, w * 0.82))
    lines.append([_xy(p) for p in poly_pts] + [_xy(poly_pts[0])])

    return ConstructionOutput(solid=safe_union(parts), construction_lines=lines, effective_depth=eff, skipped_branches=skipped)


def register_extended_circles() -> None:
    specs = [
        ConstructionSpec(
            "steiner_chain", "Steiner Circle Chain", "circle_systems", "extended",
            "Concentric chain r_c = R*sin(pi/n)/(1+sin(pi/n)) mapped by Möbius transform M(w) = (w+alpha)/(1+alpha*w).",
            "Dihedral D_n / Bilateral D_1", ("primary_layout", "motif"), 1.6, "Chain count & recursion depth <= 3",
            gen_steiner_chain, variants=("nonconcentric", "concentric"),
        ),
        ConstructionSpec(
            "arbelos_pappus", "Arbelos & Pappus Chain", "circle_systems", "extended",
            "Arbelos semicircles of radii a, b=R-a inverted across A=(-R,0) to generate exact tangent Pappus chain.",
            "Bilateral D_1", ("primary_layout", "motif"), 1.5, "Max chain index & min circle radius",
            gen_arbelos_pappus, variants=("symmetric_arbelos", "asymmetric_pappus"),
        ),
        ConstructionSpec(
            "ford_circles", "Ford Tangent Circles", "circle_systems", "extended",
            "Ford circles C(p/q, 1/(2q^2)) mapped by Cayley/Möbius transform T(z)=R(z-i)/(z+i) or radial sectors.",
            "Bilateral / Cyclic C_n", ("primary_layout", "infill", "border"), 1.6, "Denominator cap Q_max & min radius",
            gen_ford_circles, variants=("mobius_disk", "radial_border"),
        ),
        ConstructionSpec(
            "circle_inversion", "Circle Inversion Lattice", "circle_systems", "extended",
            "Inversion z -> R_inv^2 / conj(z) mapping (c,r) to (c*s, r*|s|) where s = R_inv^2 / (|c|^2 - r^2).",
            "Dihedral D_4 / D_n", ("primary_layout", "infill"), 1.5, "Grid span & min inverted radius",
            gen_circle_inversion, variants=("inverted_grid", "inverted_apollonian"),
        ),
        ConstructionSpec(
            "orthogonal_circle_net", "Orthogonal Coaxial Circle Net", "circle_systems", "extended",
            "Bipolar orthogonal pencils: hyperbolic (0, +-a*cot(alpha)) and elliptic (+-a*coth(u), 0).",
            "Dihedral D_2", ("primary_layout", "infill"), 1.4, "Pencil circle count",
            gen_orthogonal_circle_net, variants=("bipolar_net",),
        ),
        ConstructionSpec(
            "farey_circles", "Farey Sequence Circles", "circle_systems", "extended",
            "Farey sequence F_n mapped around sectors with tangent Ford-like circles and orthogonal geodesic arcs.",
            "Cyclic C_n / Dihedral D_n", ("primary_layout", "border", "infill"), 1.6, "Farey order n <= 7",
            gen_farey_circles, variants=("farey_geodesic",),
        ),
        ConstructionSpec(
            "inscribed_polygons", "Inscribed Twisted Polygons", "circle_systems", "extended",
            "Recursive vertex interpolation P_{k+1}[i] = (1-t)*P_k[i] + t*P_k[i+1] anchored by radial spokes.",
            "Cyclic C_n", ("primary_layout", "motif", "recursive_child"), 1.2, "Generation cap & min radius",
            gen_inscribed_polygons, variants=("whirling_polygon",),
        ),
    ]
    for s in specs:
        register_construction(s)
