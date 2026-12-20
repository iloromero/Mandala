"""Extended Non-Euclidean & Field mathematical constructions for Mandala Studio.

Implements and registers:
- poincare_disk_tiling (Finite Poincare disk hyperbolic {p,q} tiling with (p-2)(q-2) > 4)
- hyperbolic_rosette (Hyperbolic rosette via Mobius transformations in Poincare disk)
- spherical_stereographic (Stereographic projection of spherical polyhedral / lat-lon nets)
- power_diagram (Clipped Laguerre power diagram / weighted Voronoi)
- interference_field (Analytic wave interference field contours via marching squares)
- metaball_contours (Symmetric analytic metaball isocontours via marching squares)
- reaction_diffusion (Deterministic seeded Gray-Scott Turing contours via marching squares)
- julia_mandelbrot_levelset (Smooth escape-time Julia/Mandelbrot level sets via marching squares)
- harmonic_warped_grid (Harmonically warped Cartesian/polar lattice)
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


# ---------------------------------------------------------------------------
# Shared Helpers & Vectorized Pure-NumPy Marching Squares
# ---------------------------------------------------------------------------
_MS_CASE_TABLE: dict[int, tuple[tuple[int, int], ...]] = {
    0: (),
    1: ((3, 0),),
    2: ((0, 1),),
    3: ((3, 1),),
    4: ((1, 2),),
    6: ((0, 2),),
    7: ((2, 3),),
    8: ((2, 3),),
    9: ((0, 2),),
    11: ((1, 2),),
    12: ((3, 1),),
    13: ((0, 1),),
    14: ((3, 0),),
    15: (),
}


def _marching_squares_contours(
    field: np.ndarray,
    xs: np.ndarray,
    ys: np.ndarray,
    levels: list[float],
    max_contours: int = 300,
) -> list[tuple[list[tuple[float, float]], bool]]:
    """Vectorized pure-NumPy marching squares contour extractor.

    Returns list of (polyline_points, is_closed) extracted at the given scalar levels.
    Uses exact integer grid-edge IDs to stitch segments topologically without floating-point gaps.
    """
    ny, nx = field.shape
    if ny < 2 or nx < 2:
        return []

    dx = xs[1:] - xs[:-1]
    dy = ys[1:] - ys[:-1]
    v00 = field[:-1, :-1]
    v10 = field[:-1, 1:]
    v11 = field[1:, 1:]
    v01 = field[1:, :-1]
    v_center = 0.25 * (v00 + v10 + v11 + v01)

    contours: list[tuple[list[tuple[float, float]], bool]] = []

    for level in levels:
        if len(contours) >= max_contours:
            break

        # Vectorized edge crossing interpolation on all horizontal (0) and vertical (1) grid edges
        h_va = field[:, :-1]
        h_vb = field[:, 1:]
        h_diff = h_vb - h_va
        h_t = np.clip((level - h_va) / np.where(np.abs(h_diff) > 1e-12, h_diff, 1.0), 0.0, 1.0)
        hx = xs[:-1][None, :] + h_t * dx[None, :]
        hy = np.broadcast_to(ys[:, None], h_va.shape)

        v_va = field[:-1, :]
        v_vb = field[1:, :]
        v_diff = v_vb - v_va
        v_t = np.clip((level - v_va) / np.where(np.abs(v_diff) > 1e-12, v_diff, 1.0), 0.0, 1.0)
        vx = np.broadcast_to(xs[None, :], v_va.shape)
        vy = ys[:-1][:, None] + v_t * dy[:, None]

        # Vectorized 4-bit cell classification
        b00 = v00 >= level
        b10 = v10 >= level
        b11 = v11 >= level
        b01 = v01 >= level
        cases = b00.astype(np.uint8) | (b10.astype(np.uint8) << 1) | (b11.astype(np.uint8) << 2) | (b01.astype(np.uint8) << 3)
        active_j, active_i = np.nonzero((cases > 0) & (cases < 15))
        if active_j.size == 0:
            continue

        # Edge coordinates lookup helper
        def edge_xy(kind: int, ej: int, ei: int) -> tuple[float, float]:
            if kind == 0:
                return (float(hx[ej, ei]), float(hy[ej, ei]))
            return (float(vx[ej, ei]), float(vy[ej, ei]))

        adj: dict[tuple[int, int, int], list[tuple[int, int, int]]] = {}
        coords: dict[tuple[int, int, int], tuple[float, float]] = {}

        for idx in range(active_j.size):
            j = int(active_j[idx])
            i = int(active_i[idx])
            c = int(cases[j, i])
            if c == 5:
                pairs = ((3, 2), (0, 1)) if float(v_center[j, i]) >= level else ((3, 0), (1, 2))
            elif c == 10:
                pairs = ((3, 0), (1, 2)) if float(v_center[j, i]) >= level else ((0, 1), (2, 3))
            else:
                pairs = _MS_CASE_TABLE[c]

            # Map local cell edge 0..3 -> global grid edge ID (kind, ej, ei)
            local_edges = (
                (0, j, i),      # 0: bottom
                (1, j, i + 1),  # 1: right
                (0, j + 1, i),  # 2: top
                (1, j, i),      # 3: left
            )
            for e_a, e_b in pairs:
                ka = local_edges[e_a]
                kb = local_edges[e_b]
                if ka not in coords:
                    coords[ka] = edge_xy(*ka)
                if kb not in coords:
                    coords[kb] = edge_xy(*kb)
                adj.setdefault(ka, []).append(kb)
                adj.setdefault(kb, []).append(ka)

        visited_edges: set[tuple[tuple[int, int, int], tuple[int, int, int]]] = set()

        def mark_edge(u: tuple[int, int, int], v: tuple[int, int, int]) -> None:
            ek = (u, v) if u <= v else (v, u)
            visited_edges.add(ek)

        def is_visited(u: tuple[int, int, int], v: tuple[int, int, int]) -> bool:
            ek = (u, v) if u <= v else (v, u)
            return ek in visited_edges

        # Trace open chains first (degree-1 boundary nodes), then closed loops
        all_nodes = sorted(adj.keys())
        deg1_nodes = [n for n in all_nodes if len(adj[n]) == 1]

        for start in deg1_nodes:
            if len(contours) >= max_contours:
                break
            nbrs = [nb for nb in adj[start] if not is_visited(start, nb)]
            if not nbrs:
                continue
            chain = [coords[start]]
            prev = start
            cur = nbrs[0]
            mark_edge(prev, cur)
            while True:
                chain.append(coords[cur])
                nxts = [nb for nb in adj[cur] if not is_visited(cur, nb)]
                if not nxts:
                    break
                nxt = nxts[0]
                mark_edge(cur, nxt)
                prev, cur = cur, nxt
            if len(chain) >= 3:
                contours.append((chain, False))

        for start in all_nodes:
            if len(contours) >= max_contours:
                break
            nbrs = [nb for nb in adj[start] if not is_visited(start, nb)]
            if not nbrs:
                continue
            chain = [coords[start]]
            prev = start
            cur = nbrs[0]
            mark_edge(prev, cur)
            closed = False
            while True:
                if cur == start:
                    closed = True
                    break
                chain.append(coords[cur])
                nxts = [nb for nb in adj[cur] if not is_visited(cur, nb)]
                if not nxts:
                    break
                nxt = nxts[0]
                mark_edge(cur, nxt)
                prev, cur = cur, nxt
            if len(chain) >= 3:
                contours.append((chain, closed))

    return contours


def _stroke_contours_with_ties(
    contours: list[tuple[list[tuple[float, float]], bool]],
    radius_mm: float,
    width_mm: float,
    order: int,
    draft: bool,
    add_radial_ties: bool = True,
) -> tuple[Any, list[list[tuple[float, float]]]]:
    """Stroke marching-squares contours into material bands clipped inside radius_mm and tied radially."""
    qsegs = 20 if draft else 48
    parts: list[Any] = []
    lines: list[list[tuple[float, float]]] = []

    for pts, closed in contours:
        if len(pts) < 3:
            continue
        # Subsample overly dense chains in draft mode while keeping topology smooth
        stride = 2 if (draft and len(pts) > 40) else 1
        sampled = pts[::stride]
        if len(sampled) >= 3:
            parts.append(stroke_polyline(sampled, width_mm, closed=closed, quad_segs=3))
            if len(lines) < 120:
                lines.append(sampled[:: max(1, len(sampled) // 24)])

    disk = Point(0.0, 0.0).buffer(radius_mm, quad_segs=qsegs)
    solid = safe_union(parts)
    if not solid.is_empty:
        solid = solid.intersection(disk)

    tie_parts: list[Any] = [
        solid,
        ring_band(0.0, 0.0, radius_mm * 0.96, max(width_mm, 1.8), quad_segs=qsegs).intersection(disk),
    ]
    if add_radial_ties:
        n_ties = max(4, min(12, order))
        core_r = max(width_mm * 1.5, radius_mm * 0.08)
        tie_parts.append(ring_band(0.0, 0.0, core_r, width_mm * 0.9, quad_segs=qsegs))
        for k in range(n_ties):
            ang = 2.0 * math.pi * k / n_ties
            p0 = (core_r * math.cos(ang), core_r * math.sin(ang))
            p1 = (radius_mm * 0.96 * math.cos(ang), radius_mm * 0.96 * math.sin(ang))
            tie_parts.append(stroke_polyline([p0, p1], max(width_mm * 0.78, 1.5), quad_segs=3))

    return safe_union(tie_parts).intersection(disk), lines


def _clip_and_tie_edges(
    edges: list[tuple[tuple[float, float], tuple[float, float]]],
    radius_mm: float,
    width_mm: float,
    draft: bool,
    max_edges: int = 2400,
) -> tuple[Any, int]:
    qsegs = 20 if draft else 48
    seen: set[tuple[tuple[int, int], tuple[int, int]]] = set()
    parts: list[Any] = []
    skipped = 0
    for a, b in edges:
        if math.hypot(a[0] - b[0], a[1] - b[1]) < 1e-4:
            continue
        k1 = (int(round(a[0] * 50)), int(round(a[1] * 50)))
        k2 = (int(round(b[0] * 50)), int(round(b[1] * 50)))
        ek = (k1, k2) if k1 <= k2 else (k2, k1)
        if ek in seen:
            continue
        seen.add(ek)
        if len(parts) >= max_edges:
            skipped += 1
            continue
        parts.append(stroke_polyline([a, b], width_mm, quad_segs=3))
    disk = Point(0.0, 0.0).buffer(radius_mm, quad_segs=qsegs)
    inner = safe_union(parts)
    if not inner.is_empty:
        inner = inner.intersection(disk)
    ring = ring_band(0.0, 0.0, radius_mm * 0.96, width_mm, quad_segs=qsegs).intersection(disk)
    return safe_union([inner, ring]), skipped


# ---------------------------------------------------------------------------
# 1. Poincare disk hyperbolic {p, q} tiling with (p-2)(q-2) > 4
# ---------------------------------------------------------------------------
def _geodesic_circle(z1: complex, z2: complex) -> tuple[complex, float] | None:
    """Return (center, radius) of hyperbolic geodesic circle orthogonal to unit disk, or None if diameter."""
    det = z1.real * z2.imag - z1.imag * z2.real
    if abs(det) < 1e-7:
        return None
    rhs1 = 0.5 * (abs(z1) ** 2 + 1.0)
    rhs2 = 0.5 * (abs(z2) ** 2 + 1.0)
    cx = (rhs1 * z2.imag - rhs2 * z1.imag) / det
    cy = (z1.real * rhs2 - z2.real * rhs1) / det
    rad2 = cx * cx + cy * cy - 1.0
    if rad2 <= 1e-9:
        return None
    return (complex(cx, cy), math.sqrt(rad2))


def _sample_geodesic_arc(z1: complex, z2: complex, scale_r: float, steps: int) -> list[tuple[float, float]]:
    geo = _geodesic_circle(z1, z2)
    if geo is None:
        return [(z1.real * scale_r, z1.imag * scale_r), (z2.real * scale_r, z2.imag * scale_r)]
    center, rho = geo
    a1 = math.atan2(z1.imag - center.imag, z1.real - center.real)
    a2 = math.atan2(z2.imag - center.imag, z2.real - center.real)
    da = (a2 - a1 + math.pi) % (2.0 * math.pi) - math.pi
    ts = np.linspace(0.0, 1.0, steps + 1)
    pts: list[tuple[float, float]] = []
    for t in ts:
        ang = a1 + float(t) * da
        z = center + rho * complex(math.cos(ang), math.sin(ang))
        pts.append((z.real * scale_r, z.imag * scale_r))
    return pts


def gen_poincare_disk_tiling(ctx: ConstructionContext) -> ConstructionOutput:
    R = ctx.radius_mm
    w = max(1.3, float(ctx.params.get("layout.ring_material_width_mm", 2.5)))
    p = max(3, min(10, int(ctx.params.get("motif.polygon_sides", 7))))
    q = max(3, min(8, int(ctx.params.get("symmetry.order", 3))))
    raw_depth = int(ctx.params.get("recursion.max_depth", 2))
    depth = max(1, min(2 if ctx.draft else 3, raw_depth))

    # Enforce strict hyperbolic Schlafli condition (p - 2)(q - 2) > 4
    notes: list[str] = []
    if (p - 2) * (q - 2) <= 4:
        if p == 3:
            q = 7
        elif p == 4:
            q = 5
        elif p == 5:
            q = 4
        elif p == 6:
            q = 4
        notes.append(f"Adjusted Schlafli pair to valid hyperbolic {{{p},{q}}} with (p-2)(q-2)={(p-2)*(q-2)} > 4.")

    # Exact Euclidean vertex radius of central {p, q} polygon in Poincare unit disk
    cosh_dv = (1.0 / math.tan(math.pi / p)) * (1.0 / math.tan(math.pi / q))
    r_v = math.sqrt(max(0.0, (cosh_dv - 1.0) / (cosh_dv + 1.0)))
    central_verts = tuple(r_v * cmath.exp(1j * (2.0 * math.pi * k / p)) for k in range(p))

    def poly_key(verts: tuple[complex, ...]) -> tuple[int, int]:
        c = sum(verts) / len(verts)
        return (int(round(c.real * 2000)), int(round(c.imag * 2000)))

    visited_polys: set[tuple[int, int]] = {poly_key(central_verts)}
    queue: list[tuple[tuple[complex, ...], int]] = [(central_verts, 0)]
    all_edges: list[tuple[complex, complex]] = []
    max_polys = 75 if ctx.draft else 220
    eff_depth = 0
    skipped = 0

    while queue:
        verts, d = queue.pop(0)
        eff_depth = max(eff_depth, d)
        for k in range(p):
            z1 = verts[k]
            z2 = verts[(k + 1) % p]
            all_edges.append((z1, z2))
            if d < depth:
                if len(visited_polys) >= max_polys:
                    skipped += 1
                    continue
                if abs(z2 - z1) < 0.045:
                    skipped += 1
                    continue
                geo = _geodesic_circle(z1, z2)
                if geo is None:
                    # Reflect across diameter line through origin
                    u = (z2 - z1) / max(abs(z2 - z1), 1e-12)
                    refl = tuple(z1 + u * (v - z1).conjugate() * u for v in verts)
                else:
                    center, rho = geo
                    refl = tuple(center + (rho * rho) / (v - center).conjugate() for v in verts)
                if any(abs(v) >= 0.992 for v in refl):
                    continue
                pk = poly_key(refl)
                if pk not in visited_polys:
                    visited_polys.add(pk)
                    queue.append((refl, d + 1))

    # Deduplicate geodesic edges and stroke with radius-adaptive material thickness
    scale_r = R * 0.96
    arc_steps = 6 if ctx.draft else 12
    seen_edges: set[tuple[tuple[int, int], tuple[int, int]]] = set()
    parts: list[Any] = [ring_band(0.0, 0.0, scale_r, w, quad_segs=24 if ctx.draft else 56)]
    lines: list[list[tuple[float, float]]] = []

    for z1, z2 in all_edges:
        k1 = (int(round(z1.real * 1500)), int(round(z1.imag * 1500)))
        k2 = (int(round(z2.real * 1500)), int(round(z2.imag * 1500)))
        ek = (k1, k2) if k1 <= k2 else (k2, k1)
        if ek in seen_edges:
            continue
        seen_edges.add(ek)
        r_mid = abs(0.5 * (z1 + z2))
        arc_w = max(1.2, w * (1.05 - 0.55 * r_mid))
        pts = _sample_geodesic_arc(z1, z2, scale_r, arc_steps)
        parts.append(stroke_polyline(pts, arc_w, quad_segs=3))
        if len(lines) < 160:
            lines.append(pts)

    disk = Point(0.0, 0.0).buffer(R, quad_segs=24 if ctx.draft else 56)
    solid = safe_union(parts).intersection(disk)
    return ConstructionOutput(
        solid=solid,
        construction_lines=lines,
        effective_depth=eff_depth,
        skipped_branches=skipped,
        notes=notes or [f"Hyperbolic {{{p},{q}}} tiling, polygons={len(visited_polys)}"],
    )


# ---------------------------------------------------------------------------
# 2. Hyperbolic rosette in Poincare disk
# ---------------------------------------------------------------------------
def _mobius_translate(z: complex, a: complex) -> complex:
    """Isometry of Poincare disk mapping 0 -> a."""
    return (z + a) / (1.0 + a.conjugate() * z)


def gen_hyperbolic_rosette(ctx: ConstructionContext) -> ConstructionOutput:
    R = ctx.radius_mm
    w = max(1.3, float(ctx.params.get("layout.ring_material_width_mm", 2.6)))
    order = max(4, min(16, int(ctx.params.get("symmetry.order", 8))))
    petals = max(4, min(16, int(ctx.params.get("motif.petal_count", 8))))
    rings = max(2, min(4, int(ctx.params.get("layout.ring_count", 3))))

    scale_r = R * 0.96
    qsegs = 20 if ctx.draft else 48
    n_pts = 36 if ctx.draft else 72
    parts: list[Any] = [ring_band(0.0, 0.0, scale_r, w, quad_segs=qsegs)]
    lines: list[list[tuple[float, float]]] = []

    # Central hyperbolic polar rose
    ts = np.linspace(0.0, 2.0 * math.pi, n_pts, endpoint=False)
    r_base = 0.24
    r_amp = 0.14
    central_rose = [
        (
            (r_base + r_amp * math.cos(petals * float(t))) * math.cos(float(t)) * scale_r,
            (r_base + r_amp * math.cos(petals * float(t))) * math.sin(float(t)) * scale_r,
        )
        for t in ts
    ]
    parts.append(stroke_polyline(central_rose, w, closed=True, quad_segs=3))

    # Mobius-translated satellite rosettes in hyperbolic rings
    for ri in range(1, rings + 1):
        # Hyperbolic distance evenly spaced -> Euclidean radius tanh(d / 2)
        a_r = math.tanh(0.45 * ri)
        n_sat = order if ri % 2 == 1 else min(16, order * 2)
        sat_r = 0.22 * (1.0 - 0.15 * ri)
        parts.append(ring_band(0.0, 0.0, a_r * scale_r, w * 0.8, quad_segs=qsegs))

        for k in range(n_sat):
            ang = 2.0 * math.pi * k / n_sat + (math.pi / n_sat if ri % 2 == 0 else 0.0)
            a = a_r * cmath.exp(1j * ang)
            sat_pts: list[tuple[float, float]] = []
            for t in ts[::2]:
                r_loc = sat_r * (0.72 + 0.28 * math.cos(petals * float(t)))
                z_loc = r_loc * cmath.exp(1j * (float(t) + ang))
                z_map = _mobius_translate(z_loc, a)
                sat_pts.append((z_map.real * scale_r, z_map.imag * scale_r))
            parts.append(stroke_polyline(sat_pts, max(1.2, w * (1.0 - 0.35 * a_r)), closed=True, quad_segs=3))
            if k == 0:
                lines.append(sat_pts)

    # Geodesic spokes tying horizon & rings
    for k in range(order):
        ang = 2.0 * math.pi * k / order
        parts.append(stroke_polyline([(0.0, 0.0), (scale_r * math.cos(ang), scale_r * math.sin(ang))], w * 0.75, quad_segs=3))

    disk = Point(0.0, 0.0).buffer(R, quad_segs=qsegs)
    return ConstructionOutput(solid=safe_union(parts).intersection(disk), construction_lines=lines, effective_depth=rings)


# ---------------------------------------------------------------------------
# 3. Spherical stereographic projection
# ---------------------------------------------------------------------------
def _icosahedron_mesh(subdiv: int) -> tuple[list[tuple[float, float, float]], set[tuple[int, int]]]:
    """Generate unit-sphere geodesic icosahedron vertices and edges."""
    phi = (1.0 + math.sqrt(5.0)) / 2.0
    raw_verts = [
        (-1, phi, 0), (1, phi, 0), (-1, -phi, 0), (1, -phi, 0),
        (0, -1, phi), (0, 1, phi), (0, -1, -phi), (0, 1, -phi),
        (phi, 0, -1), (phi, 0, 1), (-phi, 0, -1), (-phi, 0, 1),
    ]
    verts = []
    for x, y, z in raw_verts:
        n = math.sqrt(x * x + y * y + z * z)
        verts.append((x / n, y / n, z / n))
    faces = [
        (0, 11, 5), (0, 5, 1), (0, 1, 7), (0, 7, 10), (0, 10, 11),
        (1, 5, 9), (5, 11, 4), (11, 10, 2), (10, 7, 6), (7, 1, 8),
        (3, 9, 4), (3, 4, 2), (3, 2, 6), (3, 6, 8), (3, 8, 9),
        (4, 9, 5), (2, 4, 11), (6, 2, 10), (8, 6, 7), (9, 8, 1),
    ]

    def midpoint(i: int, j: int, cache: dict[tuple[int, int], int]) -> int:
        key = (i, j) if i < j else (j, i)
        if key in cache:
            return cache[key]
        x = 0.5 * (verts[i][0] + verts[j][0])
        y = 0.5 * (verts[i][1] + verts[j][1])
        z = 0.5 * (verts[i][2] + verts[j][2])
        n = math.sqrt(x * x + y * y + z * z)
        idx = len(verts)
        verts.append((x / n, y / n, z / n))
        cache[key] = idx
        return idx

    for _ in range(subdiv):
        cache: dict[tuple[int, int], int] = {}
        next_faces = []
        for a, b, c in faces:
            ab = midpoint(a, b, cache)
            bc = midpoint(b, c, cache)
            ca = midpoint(c, a, cache)
            next_faces.extend([(a, ab, ca), (b, bc, ab), (c, ca, bc), (ab, bc, ca)])
        faces = next_faces

    edges: set[tuple[int, int]] = set()
    for a, b, c in faces:
        for u, v in ((a, b), (b, c), (c, a)):
            edges.add((u, v) if u < v else (v, u))
    return verts, edges


def gen_spherical_stereographic(ctx: ConstructionContext) -> ConstructionOutput:
    R = ctx.radius_mm
    w = max(1.3, float(ctx.params.get("layout.ring_material_width_mm", 2.5)))
    order = max(4, min(16, int(ctx.params.get("symmetry.order", 8))))
    rings = max(2, min(6, int(ctx.params.get("layout.ring_count", 4))))
    twist_deg = float(ctx.params.get("curvature.twist_per_gen_deg", 15.0))
    variant = str(ctx.coefficients.get("variant", "geodesic_icosahedron"))

    qsegs = 20 if ctx.draft else 48
    parts: list[Any] = []
    lines: list[list[tuple[float, float]]] = []
    scale_proj = R * 0.48

    if variant == "lat_lon_loxodrome":
        # Stereographic latitude circles, meridians, and spherical loxodromes
        tilt = math.radians(max(10.0, min(65.0, abs(twist_deg) + 25.0)))
        ct, st = math.cos(tilt), math.sin(tilt)
        n_samp = 28 if ctx.draft else 56

        def proj_pt(lat: float, lon: float) -> tuple[float, float] | None:
            x0 = math.cos(lat) * math.cos(lon)
            y0 = math.cos(lat) * math.sin(lon)
            z0 = math.sin(lat)
            # Tilt around X axis
            y1 = y0 * ct - z0 * st
            z1 = y0 * st + z0 * ct
            if z1 > 0.86:
                return None
            denom = 1.0 - z1
            return (x0 / denom * scale_proj, y1 / denom * scale_proj)

        for li in range(-rings + 1, rings):
            lat = li * (math.pi * 0.42 / rings)
            seg: list[tuple[float, float]] = []
            for k in range(n_samp + 1):
                lon = 2.0 * math.pi * k / n_samp
                pt = proj_pt(lat, lon)
                if pt is not None and math.hypot(*pt) <= R * 1.15:
                    seg.append(pt)
                elif len(seg) >= 2:
                    parts.append(stroke_polyline(seg, w * 0.85, quad_segs=3))
                    seg = []
            if len(seg) >= 2:
                parts.append(stroke_polyline(seg, w * 0.85, quad_segs=3))

        for mi in range(order):
            lon = 2.0 * math.pi * mi / order
            seg = []
            for k in range(n_samp + 1):
                lat = -0.48 * math.pi + 0.96 * math.pi * k / n_samp
                pt = proj_pt(lat, lon)
                if pt is not None and math.hypot(*pt) <= R * 1.15:
                    seg.append(pt)
                elif len(seg) >= 2:
                    parts.append(stroke_polyline(seg, w * 0.85, quad_segs=3))
                    seg = []
            if len(seg) >= 2:
                parts.append(stroke_polyline(seg, w * 0.85, quad_segs=3))
    else:
        subdiv = 1 if ctx.draft else 2
        verts, edges = _icosahedron_mesh(subdiv)
        tilt_x = math.radians(twist_deg * 0.6)
        cx, sx = math.cos(tilt_x), math.sin(tilt_x)
        arc_steps = 5 if ctx.draft else 10

        for u, v in edges:
            va = verts[u]
            vb = verts[v]
            pts: list[tuple[float, float]] = []
            valid = True
            for k in range(arc_steps + 1):
                t = k / arc_steps
                px = (1.0 - t) * va[0] + t * vb[0]
                py = (1.0 - t) * va[1] + t * vb[1]
                pz = (1.0 - t) * va[2] + t * vb[2]
                n = math.sqrt(px * px + py * py + pz * pz)
                px, py, pz = px / n, py / n, pz / n
                # Rotate around X
                ry = py * cx - pz * sx
                rz = py * sx + pz * cx
                if rz > 0.82:
                    valid = False
                    break
                denom = 1.0 - rz
                sx_p = px / denom * scale_proj
                sy_p = ry / denom * scale_proj
                if math.hypot(sx_p, sy_p) > R * 1.25:
                    valid = False
                    break
                pts.append((sx_p, sy_p))
            if valid and len(pts) >= 2:
                parts.append(stroke_polyline(pts, w * 0.88, quad_segs=3))
                if len(lines) < 150:
                    lines.append(pts)

    disk = Point(0.0, 0.0).buffer(R, quad_segs=qsegs)
    inner = safe_union(parts)
    if not inner.is_empty:
        inner = inner.intersection(disk)
    ring = ring_band(0.0, 0.0, R * 0.96, w, quad_segs=qsegs).intersection(disk)
    return ConstructionOutput(solid=safe_union([inner, ring]), construction_lines=lines, effective_depth=rings)


# ---------------------------------------------------------------------------
# 4. Clipped Laguerre Power Diagram (Weighted Voronoi)
# ---------------------------------------------------------------------------
def _clip_poly_halfplane(
    poly: list[tuple[float, float]], a: float, b: float, c: float
) -> list[tuple[float, float]]:
    """Sutherland-Hodgman clip of polygon to half-plane a*x + b*y <= c."""
    if not poly:
        return []
    out: list[tuple[float, float]] = []
    n = len(poly)
    for idx in range(n):
        p1 = poly[idx]
        p2 = poly[(idx + 1) % n]
        d1 = a * p1[0] + b * p1[1] - c
        d2 = a * p2[0] + b * p2[1] - c
        in1 = d1 <= 1e-9
        in2 = d2 <= 1e-9
        if in1 and in2:
            out.append(p2)
        elif in1 and not in2:
            t = d1 / (d1 - d2)
            out.append((p1[0] + t * (p2[0] - p1[0]), p1[1] + t * (p2[1] - p1[1])))
        elif not in1 and in2:
            t = d1 / (d1 - d2)
            out.append((p1[0] + t * (p2[0] - p1[0]), p1[1] + t * (p2[1] - p1[1])))
            out.append(p2)
    return out


def gen_power_diagram(ctx: ConstructionContext) -> ConstructionOutput:
    R = ctx.radius_mm
    w = max(1.3, float(ctx.params.get("layout.ring_material_width_mm", 2.5)))
    order = max(4, min(14 if ctx.draft else 18, int(ctx.params.get("symmetry.order", 8))))
    rings = max(2, min(4 if ctx.draft else 5, int(ctx.params.get("layout.ring_count", 3))))
    var_int = float(ctx.params.get("variation.intensity", 0.0))

    # Build symmetric weighted sites (x, y, weight)
    sites: list[tuple[float, float, float]] = [(0.0, 0.0, (R * 0.25) ** 2)]
    for ri in range(1, rings + 1):
        r_site = R * 0.90 * (ri / (rings + 0.25))
        phase = (math.pi / order) * (ri % 2)
        w_base = ((R * 0.28) ** 2) * (1.25 if ri % 2 == 1 else 0.55)
        for k in range(order):
            ang = phase + 2.0 * math.pi * k / order
            jitter_r = 1.0 + (ctx.rng.uniform(-0.12, 0.12) * var_int if var_int > 0 else 0.0)
            jitter_w = 1.0 + (ctx.rng.uniform(-0.35, 0.35) * var_int if var_int > 0 else 0.0)
            sites.append((r_site * jitter_r * math.cos(ang), r_site * jitter_r * math.sin(ang), w_base * jitter_w))

    # Initial bounding polygon (regular 32-gon inside R)
    n_bound = 24 if ctx.draft else 36
    bound_poly = [
        (R * 0.98 * math.cos(2.0 * math.pi * k / n_bound), R * 0.98 * math.sin(2.0 * math.pi * k / n_bound))
        for k in range(n_bound)
    ]

    edges: list[tuple[tuple[float, float], tuple[float, float]]] = []
    lines: list[list[tuple[float, float]]] = []

    for i, (xi, yi, wi) in enumerate(sites):
        cell = list(bound_poly)
        norm_i = xi * xi + yi * yi
        for j, (xj, yj, wj) in enumerate(sites):
            if i == j:
                continue
            a = 2.0 * (xj - xi)
            b = 2.0 * (yj - yi)
            if abs(a) + abs(b) < 1e-8:
                continue
            c = (xj * xj + yj * yj) - norm_i - (wj - wi)
            cell = _clip_poly_halfplane(cell, a, b, c)
            if len(cell) < 3:
                break
        if len(cell) >= 3:
            for k in range(len(cell)):
                edges.append((cell[k], cell[(k + 1) % len(cell)]))
            if len(lines) < 80:
                lines.append(cell + [cell[0]])

    solid, skipped = _clip_and_tie_edges(edges, R, w, ctx.draft)
    return ConstructionOutput(solid=solid, construction_lines=lines, effective_depth=rings, skipped_branches=skipped)


# ---------------------------------------------------------------------------
# 5. Analytic Wave Interference Field (Marching Squares)
# ---------------------------------------------------------------------------
def gen_interference_field(ctx: ConstructionContext) -> ConstructionOutput:
    R = ctx.radius_mm
    w = max(1.3, float(ctx.params.get("layout.ring_material_width_mm", 2.5)))
    order = max(3, min(14, int(ctx.params.get("symmetry.order", 7))))
    freq = max(2.0, min(14.0, float(ctx.params.get("curvature.wave_frequency", 6.0))))
    rings = max(1, min(4, int(ctx.params.get("layout.ring_count", 3))))
    var_int = float(ctx.params.get("variation.intensity", 0.0))

    n_grid = 56 if ctx.draft else 104
    bound = R * 1.04
    xs = np.linspace(-bound, bound, n_grid)
    ys = np.linspace(-bound, bound, n_grid)
    X, Y = np.meshgrid(xs, ys)

    k_wave = freq * math.pi / R
    field = np.zeros_like(X)
    for m in range(order):
        ang = 2.0 * math.pi * m / order
        phase = ctx.rng.uniform(-0.8, 0.8) * var_int if var_int > 0 else 0.0
        field += np.cos(k_wave * (math.cos(ang) * X + math.sin(ang) * Y) + phase)
    field /= float(order)
    # Add subtle radial standing wave harmonic
    rad = np.hypot(X, Y)
    field += 0.28 * np.cos(k_wave * rad)

    levels = list(np.linspace(-0.35, 0.45, min(3, rings + 1))) if rings > 1 else [0.15]
    contours = _marching_squares_contours(field, xs, ys, levels, max_contours=180 if ctx.draft else 360)
    solid, lines = _stroke_contours_with_ties(contours, R, w, order, ctx.draft, add_radial_ties=True)
    return ConstructionOutput(solid=solid, construction_lines=lines, effective_depth=len(levels))


# ---------------------------------------------------------------------------
# 6. Symmetric Analytic Metaball Isocontours (Marching Squares)
# ---------------------------------------------------------------------------
def gen_metaball_contours(ctx: ConstructionContext) -> ConstructionOutput:
    R = ctx.radius_mm
    w = max(1.3, float(ctx.params.get("layout.ring_material_width_mm", 2.5)))
    order = max(4, min(14, int(ctx.params.get("symmetry.order", 8))))
    rings = max(2, min(4, int(ctx.params.get("layout.ring_count", 3))))
    var_int = float(ctx.params.get("variation.intensity", 0.0))

    n_grid = 56 if ctx.draft else 104
    bound = R * 1.04
    xs = np.linspace(-bound, bound, n_grid)
    ys = np.linspace(-bound, bound, n_grid)
    X, Y = np.meshgrid(xs, ys)

    # Symmetric metaball kernels (center + radial rings)
    sigma2 = (R * 0.18) ** 2
    field = 1.15 * np.exp(-(X * X + Y * Y) / (2.0 * sigma2))
    for ri in range(1, rings + 1):
        r_ring = R * (0.28 + 0.56 * ri / rings)
        s2_ring = (R * (0.14 - 0.02 * ri)) ** 2
        phase = (math.pi / order) * (ri % 2)
        q = 1.0 + (ctx.rng.uniform(-0.25, 0.25) * var_int if var_int > 0 else 0.0)
        for k in range(order):
            ang = phase + 2.0 * math.pi * k / order
            cx, cy = r_ring * math.cos(ang), r_ring * math.sin(ang)
            field += q * np.exp(-((X - cx) ** 2 + (Y - cy) ** 2) / (2.0 * s2_ring))

    levels = [0.42, 0.72, 1.02][: max(2, min(3, rings))]
    contours = _marching_squares_contours(field, xs, ys, levels, max_contours=180 if ctx.draft else 340)
    solid, lines = _stroke_contours_with_ties(contours, R, w, order, ctx.draft, add_radial_ties=True)
    return ConstructionOutput(solid=solid, construction_lines=lines, effective_depth=len(levels))


# ---------------------------------------------------------------------------
# 7. Seeded Gray-Scott Reaction-Diffusion Turing Contours (Marching Squares)
# ---------------------------------------------------------------------------
def gen_reaction_diffusion(ctx: ConstructionContext) -> ConstructionOutput:
    R = ctx.radius_mm
    w = max(1.3, float(ctx.params.get("layout.ring_material_width_mm", 2.5)))
    order = max(4, min(12, int(ctx.params.get("symmetry.order", 8))))
    rings = max(1, min(3, int(ctx.params.get("layout.ring_count", 2))))

    n_grid = 56 if ctx.draft else 88
    n_steps = 110 if ctx.draft else 180
    bound = R * 1.04
    xs = np.linspace(-bound, bound, n_grid)
    ys = np.linspace(-bound, bound, n_grid)

    U = np.ones((n_grid, n_grid), dtype=np.float64)
    V = np.zeros((n_grid, n_grid), dtype=np.float64)

    # Seed symmetric perturbation spots using ctx.rng so the Turing pattern has rotational symmetry
    cx = cy = n_grid // 2
    Y_idx, X_idx = np.ogrid[:n_grid, :n_grid]
    seed_r = max(2.0, n_grid * 0.045)

    # Central seed
    mask_c = (X_idx - cx) ** 2 + (Y_idx - cy) ** 2 <= seed_r * seed_r
    U[mask_c] = 0.50
    V[mask_c] = 0.25

    n_seed_rings = max(1, min(3, rings))
    for s_ri in range(1, n_seed_rings + 1):
        rad_px = n_grid * (0.16 + 0.22 * s_ri / n_seed_rings) * ctx.rng.uniform(0.92, 1.08)
        ang_off = ctx.rng.uniform(0.0, math.pi / order)
        for k in range(order):
            ang = ang_off + 2.0 * math.pi * k / order
            sx = cx + rad_px * math.cos(ang)
            sy = cy + rad_px * math.sin(ang)
            m = (X_idx - sx) ** 2 + (Y_idx - sy) ** 2 <= seed_r * seed_r
            U[m] = 0.50
            V[m] = 0.25

    # Classic Gray-Scott parameters yielding well-defined Turing spots/coral ridges
    Du, Dv = 0.16, 0.08
    f_rate, k_rate = 0.036, 0.060
    dt = 1.0

    for _ in range(n_steps):
        lap_u = (
            0.2 * (np.roll(U, 1, axis=0) + np.roll(U, -1, axis=0) + np.roll(U, 1, axis=1) + np.roll(U, -1, axis=1))
            + 0.05 * (
                np.roll(np.roll(U, 1, axis=0), 1, axis=1)
                + np.roll(np.roll(U, 1, axis=0), -1, axis=1)
                + np.roll(np.roll(U, -1, axis=0), 1, axis=1)
                + np.roll(np.roll(U, -1, axis=0), -1, axis=1)
            )
            - U
        )
        lap_v = (
            0.2 * (np.roll(V, 1, axis=0) + np.roll(V, -1, axis=0) + np.roll(V, 1, axis=1) + np.roll(V, -1, axis=1))
            + 0.05 * (
                np.roll(np.roll(V, 1, axis=0), 1, axis=1)
                + np.roll(np.roll(V, 1, axis=0), -1, axis=1)
                + np.roll(np.roll(V, -1, axis=0), 1, axis=1)
                + np.roll(np.roll(V, -1, axis=0), -1, axis=1)
            )
            - V
        )
        uv2 = U * V * V
        U = np.clip(U + (Du * lap_u - uv2 + f_rate * (1.0 - U)) * dt, 0.0, 1.0)
        V = np.clip(V + (Dv * lap_v + uv2 - (f_rate + k_rate) * V) * dt, 0.0, 1.0)

    v_max = float(np.max(V))
    levels = [0.22 * v_max / 0.35, 0.30 * v_max / 0.35] if v_max > 0.15 else [0.5 * v_max]
    contours = _marching_squares_contours(V, xs, ys, levels, max_contours=180 if ctx.draft else 340)
    solid, lines = _stroke_contours_with_ties(contours, R, w, order, ctx.draft, add_radial_ties=True)
    return ConstructionOutput(solid=solid, construction_lines=lines, effective_depth=n_steps)


# ---------------------------------------------------------------------------
# 8. Smooth Escape-Time Julia / Mandelbrot Level Sets (Marching Squares)
# ---------------------------------------------------------------------------
def gen_julia_mandelbrot_levelset(ctx: ConstructionContext) -> ConstructionOutput:
    R = ctx.radius_mm
    w = max(1.3, float(ctx.params.get("layout.ring_material_width_mm", 2.5)))
    order = max(2, min(12, int(ctx.params.get("symmetry.order", 6))))
    rings = max(2, min(4, int(ctx.params.get("layout.ring_count", 3))))
    var_int = float(ctx.params.get("variation.intensity", 0.0))

    n_grid = 64 if ctx.draft else 112
    max_iter = 22 if ctx.draft else 34
    bound = R * 1.04
    xs = np.linspace(-bound, bound, n_grid)
    ys = np.linspace(-bound, bound, n_grid)
    X, Y = np.meshgrid(xs, ys)

    # Scale physical domain to complex plane [-1.45, 1.45]
    Z = (X + 1j * Y) * (1.42 / R)
    # Multibrot degree from symmetry order (2, 3, 4, 5, 6) gives natural n-fold Julia symmetry
    deg = max(2, min(6, order // 2 if order >= 4 else 2))
    c_candidates = {
        2: complex(-0.72, 0.24),
        3: complex(-0.48, 0.52),
        4: complex(0.42, 0.44),
        5: complex(0.45, 0.38),
        6: complex(0.50, 0.32),
    }
    c0 = c_candidates[deg]
    if var_int > 0.0:
        c0 += complex(ctx.rng.uniform(-0.08, 0.08), ctx.rng.uniform(-0.08, 0.08)) * var_int

    nu = np.full(Z.shape, float(max_iter), dtype=np.float64)
    active = np.ones(Z.shape, dtype=bool)
    bailout = 16.0
    log_deg = math.log(float(deg))

    for n in range(max_iter):
        Z[active] = (Z[active] ** deg) + c0
        mag = np.abs(Z)
        escaped = active & (mag > bailout)
        if np.any(escaped):
            # Continuous smooth potential
            nu[escaped] = (n + 1.0) - np.log(np.log(np.maximum(mag[escaped], 1.0001))) / log_deg
            active[escaped] = False
        if not np.any(active):
            break

    # Normalize potential and extract nested level sets
    nu_norm = np.clip(nu / float(max_iter), 0.0, 1.0)
    levels = list(np.linspace(0.22, 0.62, min(3, rings)))
    contours = _marching_squares_contours(nu_norm, xs, ys, levels, max_contours=180 if ctx.draft else 340)
    solid, lines = _stroke_contours_with_ties(contours, R, w, max(4, order), ctx.draft, add_radial_ties=True)
    return ConstructionOutput(solid=solid, construction_lines=lines, effective_depth=max_iter)


# ---------------------------------------------------------------------------
# 9. Harmonically Warped Cartesian / Polar Lattice
# ---------------------------------------------------------------------------
def gen_harmonic_warped_grid(ctx: ConstructionContext) -> ConstructionOutput:
    R = ctx.radius_mm
    w = max(1.3, float(ctx.params.get("layout.ring_material_width_mm", 2.5)))
    order = max(4, min(16, int(ctx.params.get("symmetry.order", 8))))
    rings = max(3, min(8, int(ctx.params.get("layout.ring_count", 5))))
    freq = max(2.0, min(16.0, float(ctx.params.get("curvature.wave_frequency", 6.0))))
    amp = min(R * 0.16, max(2.0, float(ctx.params.get("curvature.wave_amplitude_mm", 8.0))))

    samp = 20 if ctx.draft else 44
    n_lines = max(4, min(7 if ctx.draft else 11, rings + 2))
    parts: list[Any] = []
    lines: list[list[tuple[float, float]]] = []

    def warp(x: float, y: float) -> tuple[float, float]:
        r = math.hypot(x, y)
        theta = math.atan2(y, x)
        # Smooth vanishing harmonic displacement near boundary r=R so outer ring seals cleanly
        env = math.sin(math.pi * min(1.0, r / R)) if r > 1e-6 else 0.0
        dr = amp * env * math.cos(order * theta)
        dtheta = (amp / max(R * 0.5, 10.0)) * env * math.sin(freq * (r / R) * math.pi)
        r2 = max(0.0, r + dr)
        t2 = theta + dtheta
        return (r2 * math.cos(t2), r2 * math.sin(t2))

    # Warped Cartesian lattice lines
    coords = np.linspace(-R * 0.92, R * 0.92, n_lines)
    ts = np.linspace(-R * 1.02, R * 1.02, samp)
    for c in coords:
        h_pts = [warp(float(t), float(c)) for t in ts]
        v_pts = [warp(float(c), float(t)) for t in ts]
        parts.append(stroke_polyline(h_pts, w * 0.88, quad_segs=3))
        parts.append(stroke_polyline(v_pts, w * 0.88, quad_segs=3))
        if len(lines) < 40:
            lines.append(h_pts)

    # Warped concentric rings for radial cohesion
    ang_ts = np.linspace(0.0, 2.0 * math.pi, samp * 2, endpoint=False)
    for ri in range(1, rings):
        rr = R * 0.90 * (ri / rings)
        r_pts = [warp(rr * math.cos(float(a)), rr * math.sin(float(a))) for a in ang_ts]
        parts.append(stroke_polyline(r_pts, w * 0.85, closed=True, quad_segs=3))

    qsegs = 20 if ctx.draft else 48
    disk = Point(0.0, 0.0).buffer(R, quad_segs=qsegs)
    inner = safe_union(parts).intersection(disk)
    ring = ring_band(0.0, 0.0, R * 0.96, w, quad_segs=qsegs).intersection(disk)
    return ConstructionOutput(solid=safe_union([inner, ring]), construction_lines=lines, effective_depth=rings)


def register_extended_fields() -> None:
    specs = [
        ConstructionSpec(
            "poincare_disk_tiling", "Poincare Disk Hyperbolic Tiling", "non_euclidean_fields", "extended",
            "Finite hyperbolic {p,q} tessellation in the Poincare disk ((p-2)(q-2) > 4) via exact circle inversion.",
            "Hyperbolic Fuchsian {p,q}", ("primary_layout", "infill"), 1.8, "Max depth & polygon cap",
            gen_poincare_disk_tiling, variants=("poincare_7_3", "poincare_5_4", "poincare_4_5"),
        ),
        ConstructionSpec(
            "hyperbolic_rosette", "Hyperbolic Rosette", "non_euclidean_fields", "extended",
            "Poincare disk rosette generated via Mobius disk isometries T_a(z) = (z+a)/(1+conj(a)z).",
            "Hyperbolic dihedral", ("primary_layout", "motif"), 1.5, "Ring count & symmetry order",
            gen_hyperbolic_rosette, variants=("mobius_rosette",),
        ),
        ConstructionSpec(
            "spherical_stereographic", "Spherical Stereographic Net", "non_euclidean_fields", "extended",
            "Stereographic projection of subdivided geodesic icosahedron or tilted spherical lat-lon graticules.",
            "Projected polyhedral / C_n", ("primary_layout", "infill"), 1.6, "Subdivision depth & pole clipping",
            gen_spherical_stereographic, variants=("geodesic_icosahedron", "lat_lon_loxodrome"),
        ),
        ConstructionSpec(
            "power_diagram", "Laguerre Power Diagram", "non_euclidean_fields", "extended",
            "Clipped weighted Voronoi / Laguerre power diagram via exact half-plane polygon clipping.",
            "Dihedral D_n", ("primary_layout", "infill"), 1.5, "Site ring count & symmetry order",
            gen_power_diagram, variants=("weighted_radial_power",),
        ),
        ConstructionSpec(
            "interference_field", "Wave Interference Contours", "non_euclidean_fields", "extended",
            "Coherent multi-wave standing interference field extracted via vectorized pure-NumPy marching squares.",
            "Dihedral D_n", ("primary_layout", "infill"), 1.6, "Grid resolution & contour cap",
            gen_interference_field, variants=("quasicrystal_waves",),
        ),
        ConstructionSpec(
            "metaball_contours", "Symmetric Metaball Isocontours", "non_euclidean_fields", "extended",
            "Rotational Gaussian metaball potential isocontours extracted via marching squares with radial ties.",
            "Dihedral D_n", ("primary_layout", "motif"), 1.5, "Grid resolution & level count",
            gen_metaball_contours, variants=("gaussian_metaballs",),
        ),
        ConstructionSpec(
            "reaction_diffusion", "Reaction-Diffusion Turing Contours", "non_euclidean_fields", "extended",
            "Seeded symmetric Gray-Scott reaction-diffusion PDE isolines extracted via marching squares.",
            "Dihedral D_n", ("primary_layout", "infill"), 1.9, "Grid size & PDE step cap",
            gen_reaction_diffusion, variants=("gray_scott_turing",),
        ),
        ConstructionSpec(
            "julia_mandelbrot_levelset", "Julia / Mandelbrot Level Sets", "non_euclidean_fields", "extended",
            "Smooth continuous escape-time Multibrot/Julia potential isolines extracted via marching squares.",
            "Cyclic / Dihedral D_d", ("primary_layout", "motif"), 1.7, "Grid size & iteration cap",
            gen_julia_mandelbrot_levelset, variants=("multibrot_julia",),
        ),
        ConstructionSpec(
            "harmonic_warped_grid", "Harmonic Warped Lattice", "non_euclidean_fields", "extended",
            "Cartesian & concentric polar grid deformed by a smooth boundary-vanishing harmonic displacement field.",
            "Dihedral D_n", ("primary_layout", "infill"), 1.4, "Lattice line count & sample density",
            gen_harmonic_warped_grid, variants=("harmonic_cartesian_polar",),
        ),
    ]
    for s in specs:
        register_construction(s)
