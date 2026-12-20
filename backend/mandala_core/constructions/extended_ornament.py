"""Extended Ornament mathematical constructions for Mandala Studio.

Implements and registers:
- celtic_knot (Celtic knotwork grid with interlaced over/under bands)
- braid_weave (Braid permutation & basket weave lattice)
- quatrefoil_trefoil (Quatrefoil & trefoil architectural tracery)
- gothic_tracery (Gothic rose window tracery & pointed lancet arches)
- nested_starburst (Nested starburst rays & concentric rings)
- scallop_fretwork (Scallop shells, Greek key meanders & fretwork)
- fan_vault_art_deco (Gothic fan vaults & Art Deco sunbursts)
- diamond_mosaic (Recursive diamond & lozenge mosaic)
"""

from __future__ import annotations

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


def _clip_disk(geom: Any, radius_mm: float, draft: bool) -> Any:
    if geom is None or geom.is_empty:
        return Polygon()
    qsegs = 24 if draft else 56
    return geom.intersection(Point(0.0, 0.0).buffer(radius_mm, quad_segs=qsegs))


def _arc_pts(cx: float, cy: float, r: float, a0: float, a1: float, steps: int) -> list[tuple[float, float]]:
    ts = np.linspace(a0, a1, steps + 1)
    return [(cx + r * math.cos(float(t)), cy + r * math.sin(float(t))) for t in ts]


def _star_ring_pts(
    n_points: int, r_outer: float, r_inner: float, phase_rad: float = 0.0
) -> list[tuple[float, float]]:
    pts: list[tuple[float, float]] = []
    for k in range(2 * n_points):
        ang = phase_rad + k * math.pi / n_points
        r = r_outer if (k % 2 == 0) else r_inner
        pts.append((r * math.cos(ang), r * math.sin(ang)))
    return pts


# ---------------------------------------------------------------------------
# 1. Celtic knotwork (interlaced annular plait + center knot)
# ---------------------------------------------------------------------------
def gen_celtic_knot(ctx: ConstructionContext) -> ConstructionOutput:
    R = ctx.radius_mm
    w = max(1.4, float(ctx.params.get("layout.ring_material_width_mm", 2.8)))
    order = max(4, min(16 if ctx.draft else 20, int(ctx.params.get("symmetry.order", 8))))
    rings = max(1, min(4, int(ctx.params.get("layout.ring_count", 2))))
    core_r = max(R * 0.14, float(ctx.params.get("layout.central_opening_mm", 12.0)))
    interlace = str(ctx.params.get("interconnect.intersection_treatment", "alternating_weave")) != "merge"

    qsegs = 18 if ctx.draft else 44
    steps_per_arc = 10 if ctx.draft else 22
    parts: list[Any] = []
    lines: list[list[tuple[float, float]]] = []

    r_span = max(R * 0.94 - core_r, R * 0.5)
    parts.append(ring_band(0.0, 0.0, core_r, w, quad_segs=qsegs))

    for ri in range(rings):
        r0 = core_r + r_span * (ri / rings)
        r1 = core_r + r_span * ((ri + 1) / rings)
        r_mid = 0.5 * (r0 + r1)
        r_amp = 0.44 * (r1 - r0)

        # Structural boundary rings tie every turnback so over/under breaks never leave islands
        parts.append(ring_band(0.0, 0.0, r1, w * 0.95, quad_segs=qsegs))

        # Two counter-winding sinusoidal plait strands with N crossings
        total_steps = order * steps_per_arc
        ts = np.linspace(0.0, 2.0 * math.pi, total_steps, endpoint=False)
        strand_a = [
            (
                (r_mid + r_amp * math.cos(order * float(t))) * math.cos(float(t)),
                (r_mid + r_amp * math.cos(order * float(t))) * math.sin(float(t)),
            )
            for t in ts
        ]
        strand_b = [
            (
                (r_mid - r_amp * math.cos(order * float(t))) * math.cos(float(t)),
                (r_mid - r_amp * math.cos(order * float(t))) * math.sin(float(t)),
            )
            for t in ts
        ]
        geom_a = stroke_polyline(strand_a, w, closed=True, quad_segs=3)
        geom_b = stroke_polyline(strand_b, w, closed=True, quad_segs=3)

        if interlace:
            # Create clean over/under crossing gaps at alternating crossings (cos(N*t) == 0)
            gap_r = w * 1.15
            over_a_masks = []
            over_b_masks = []
            for k in range(2 * order):
                ang = (k + 0.5) * math.pi / order
                cx, cy = r_mid * math.cos(ang), r_mid * math.sin(ang)
                mask = Point(cx, cy).buffer(gap_r, quad_segs=8)
                if k % 2 == 0:
                    over_b_masks.append(mask)
                else:
                    over_a_masks.append(mask)
            if over_b_masks:
                geom_b = geom_b.difference(safe_union(over_b_masks))
            if over_a_masks:
                geom_a = geom_a.difference(safe_union(over_a_masks))

        parts.extend([geom_a, geom_b])
        lines.append(strand_a[:: max(1, steps_per_arc // 2)])

    # Optional central knot cross-strap
    if core_r > w * 2.5:
        for k in range(order // 2):
            ang = k * 2.0 * math.pi / order
            parts.append(
                stroke_polyline(
                    [(-core_r * math.cos(ang), -core_r * math.sin(ang)), (core_r * math.cos(ang), core_r * math.sin(ang))],
                    w * 0.85,
                    quad_segs=3,
                )
            )

    solid = _clip_disk(safe_union(parts), R, ctx.draft)
    return ConstructionOutput(solid=solid, construction_lines=lines[:120], effective_depth=rings)


# ---------------------------------------------------------------------------
# 2. Braid permutation & basket weave lattice
# ---------------------------------------------------------------------------
def gen_braid_weave(ctx: ConstructionContext) -> ConstructionOutput:
    R = ctx.radius_mm
    w = max(1.4, float(ctx.params.get("layout.ring_material_width_mm", 2.6)))
    order = max(4, min(16, int(ctx.params.get("symmetry.order", 8))))
    variant = str(ctx.coefficients.get("variant", "radial_braid"))

    qsegs = 18 if ctx.draft else 44
    parts: list[Any] = []
    lines: list[list[tuple[float, float]]] = []

    if variant == "basket_weave":
        # Orthogonal basket-weave over/under ribbons clipped inside perimeter ring
        n_strips = max(4, min(7 if ctx.draft else 12, int(ctx.params.get("layout.ring_count", 4)) * 2))
        step = (1.8 * R) / n_strips
        gap = w * 1.1
        h_bars: list[Any] = []
        v_bars: list[Any] = []
        h_masks: list[Any] = []
        v_masks: list[Any] = []
        coords = [(-0.9 * R + (i + 0.5) * step) for i in range(n_strips)]
        for i, y in enumerate(coords):
            p0, p1 = (-R * 1.02, y), (R * 1.02, y)
            h_bars.append(stroke_polyline([p0, p1], w, quad_segs=3))
            lines.append([p0, p1])
        for j, x in enumerate(coords):
            p0, p1 = (x, -R * 1.02), (x, R * 1.02)
            v_bars.append(stroke_polyline([p0, p1], w, quad_segs=3))
            for i, y in enumerate(coords):
                if (i + j) % 2 == 0:
                    v_masks.append(Point(x, y).buffer(gap, quad_segs=6))
                else:
                    h_masks.append(Point(x, y).buffer(gap, quad_segs=6))
        h_geom = safe_union(h_bars).difference(safe_union(h_masks)) if h_masks else safe_union(h_bars)
        v_geom = safe_union(v_bars).difference(safe_union(v_masks)) if v_masks else safe_union(v_bars)
        parts.extend([h_geom, v_geom, ring_band(0.0, 0.0, R * 0.96, w * 1.1, quad_segs=qsegs)])
    else:
        # Radial Artin braid permutation: m strands exchanging around concentric ring
        m_strands = max(3, min(5, int(ctx.params.get("motif.internal_subdivisions", 3)) + 1))
        r_in = max(R * 0.22, float(ctx.params.get("layout.central_opening_mm", 14.0)))
        r_out = R * 0.94
        parts.append(ring_band(0.0, 0.0, r_in, w, quad_segs=qsegs))
        parts.append(ring_band(0.0, 0.0, r_out, w, quad_segs=qsegs))

        # Construct a closed permutation word of length `steps` divisible by order
        steps = order * m_strands
        # Radial positions of the m lanes
        lanes = [r_in + (r_out - r_in) * (k + 0.5) / m_strands for k in range(m_strands)]
        # Current lane index of each strand
        perm = list(range(m_strands))
        strand_pts: list[list[tuple[float, float]]] = [[] for _ in range(m_strands)]
        over_masks: list[list[Any]] = [[] for _ in range(m_strands)]

        sub_steps = 4 if ctx.draft else 8
        for s_idx in range(steps):
            ang0 = 2.0 * math.pi * s_idx / steps
            ang1 = 2.0 * math.pi * (s_idx + 1) / steps
            # Alternate swap generator: even steps swap (0,1), (2,3)...; odd steps swap (1,2), (3,4)...
            parity = s_idx % 2
            swap_pairs: list[tuple[int, int]] = []
            for l_i in range(parity, m_strands - 1, 2):
                swap_pairs.append((l_i, l_i + 1))

            # Identify which strand is currently in each lane
            lane_to_strand = [0] * m_strands
            for st_id, ln in enumerate(perm):
                lane_to_strand[ln] = st_id

            # Emit smooth Hermite transition along [ang0, ang1]
            next_perm = list(perm)
            swapped_lanes: set[int] = set()
            for l_a, l_b in swap_pairs:
                st_a = lane_to_strand[l_a]
                st_b = lane_to_strand[l_b]
                next_perm[st_a] = l_b
                next_perm[st_b] = l_a
                swapped_lanes.add(l_a)
                swapped_lanes.add(l_b)
                # Crossing midpoint mask: st_a goes over if (s_idx + l_a) % 2 == 0
                mid_ang = 0.5 * (ang0 + ang1)
                mid_r = 0.5 * (lanes[l_a] + lanes[l_b])
                mask = Point(mid_r * math.cos(mid_ang), mid_r * math.sin(mid_ang)).buffer(w * 1.05, quad_segs=6)
                if (s_idx + l_a) % 2 == 0:
                    over_masks[st_b].append(mask)
                else:
                    over_masks[st_a].append(mask)

            for k_sub in range(sub_steps):
                u = k_sub / sub_steps
                smooth_u = 0.5 * (1.0 - math.cos(math.pi * u))
                ang = ang0 + (ang1 - ang0) * u
                for st_id in range(m_strands):
                    r_cur = lanes[perm[st_id]] * (1.0 - smooth_u) + lanes[next_perm[st_id]] * smooth_u
                    strand_pts[st_id].append((r_cur * math.cos(ang), r_cur * math.sin(ang)))
            perm = next_perm

        # Add radial spokes tying braid to hub & perimeter
        for k in range(order):
            ang = 2.0 * math.pi * k / order
            parts.append(stroke_polyline([(r_in * math.cos(ang), r_in * math.sin(ang)), (r_out * math.cos(ang), r_out * math.sin(ang))], w * 0.75, quad_segs=3))

        for st_id in range(m_strands):
            g = stroke_polyline(strand_pts[st_id], w, closed=True, quad_segs=3)
            if over_masks[st_id]:
                g = g.difference(safe_union(over_masks[st_id]))
            parts.append(g)
            lines.append(strand_pts[st_id][::sub_steps])

    solid = _clip_disk(safe_union(parts), R, ctx.draft)
    return ConstructionOutput(solid=solid, construction_lines=lines[:120], effective_depth=order)


# ---------------------------------------------------------------------------
# 3. Quatrefoil & Trefoil architectural tracery
# ---------------------------------------------------------------------------
def _make_foil_band(
    cx: float, cy: float, outer_r: float, lobes: int, band_w: float, rot_rad: float, qsegs: int
) -> Any:
    """Create a hollow multi-lobe foil (trefoil, quatrefoil, cinquefoil) architectural rib."""
    s = math.sin(math.pi / lobes)
    # Overlapping cusp factor 1.12 gives authentic pointed cusps between lobes
    lobe_r = (outer_r * s / (1.0 + s)) * 1.12
    offset_r = outer_r - lobe_r
    circles = [
        Point(
            cx + offset_r * math.cos(rot_rad + 2.0 * math.pi * k / lobes),
            cy + offset_r * math.sin(rot_rad + 2.0 * math.pi * k / lobes),
        ).buffer(lobe_r, quad_segs=qsegs)
        for k in range(lobes)
    ]
    foil_body = safe_union(circles)
    outer_shell = foil_body.buffer(band_w * 0.5, quad_segs=max(6, qsegs // 2))
    inner_cut = foil_body.buffer(-band_w * 0.5, quad_segs=max(6, qsegs // 2))
    if inner_cut.is_empty:
        return outer_shell
    return outer_shell.difference(inner_cut)


def gen_quatrefoil_trefoil(ctx: ConstructionContext) -> ConstructionOutput:
    R = ctx.radius_mm
    w = max(1.4, float(ctx.params.get("layout.ring_material_width_mm", 2.8)))
    order = max(4, min(16, int(ctx.params.get("symmetry.order", 8))))
    rings = max(1, min(4, int(ctx.params.get("layout.ring_count", 3))))
    lobes = max(3, min(8, int(ctx.params.get("motif.petal_count", 4))))
    if lobes > 6:
        lobes = 4

    qsegs = 14 if ctx.draft else 28
    parts: list[Any] = []
    lines: list[list[tuple[float, float]]] = []

    core_r = max(R * 0.18, float(ctx.params.get("layout.central_opening_mm", 14.0)))
    parts.append(_make_foil_band(0.0, 0.0, core_r, lobes, w, 0.0, qsegs))
    parts.append(ring_band(0.0, 0.0, core_r, w * 0.9, quad_segs=qsegs * 2))

    r_span = max(R * 0.95 - core_r, R * 0.5)
    for ri in range(rings):
        r_in = core_r + r_span * (ri / rings)
        r_out = core_r + r_span * ((ri + 1) / rings)
        r_mid = 0.5 * (r_in + r_out)
        band_half = 0.5 * (r_out - r_in)

        n_ring = max(order, int(round(order * (r_mid / (core_r + 0.5 * band_half)))))
        n_ring = min(20 if ctx.draft else 28, max(4, n_ring))
        # Fit circle radius between radial band and angular pitch
        chord_half = r_mid * math.sin(math.pi / n_ring)
        cell_r = min(band_half * 0.95, chord_half * 0.98)

        parts.append(ring_band(0.0, 0.0, r_out, w, quad_segs=qsegs * 2))
        ring_lobes = 3 if (ri % 2 == 1 and lobes == 4) else lobes
        phase = (math.pi / n_ring) if (ri % 2 == 1) else 0.0

        for k in range(n_ring):
            ang = phase + 2.0 * math.pi * k / n_ring
            cx, cy = r_mid * math.cos(ang), r_mid * math.sin(ang)
            parts.append(ring_band(cx, cy, cell_r, w * 0.85, quad_segs=qsegs))
            turn = math.radians(orientation_turn(ctx.params, math.degrees(ang), k, ring_lobes))
            parts.append(_make_foil_band(cx, cy, cell_r * 0.92, ring_lobes, w * 0.78, ang + turn, qsegs))
            lines.append([(r_in * math.cos(ang), r_in * math.sin(ang)), (r_out * math.cos(ang), r_out * math.sin(ang))])

    solid = _clip_disk(safe_union(parts), R, ctx.draft)
    return ConstructionOutput(solid=solid, construction_lines=lines[:120], effective_depth=rings)


# ---------------------------------------------------------------------------
# 4. Gothic rose window tracery & pointed lancet arches
# ---------------------------------------------------------------------------
def _pointed_arch_pts(
    p_left: tuple[float, float], p_right: tuple[float, float], apex: tuple[float, float], steps: int
) -> list[tuple[float, float]]:
    """Construct a pointed Gothic lancet arch using quadratic/circular curve from left -> apex -> right."""
    mx = 0.5 * (p_left[0] + p_right[0])
    my = 0.5 * (p_left[1] + p_right[1])
    pts: list[tuple[float, float]] = []
    # Left curve: Bezier bulging slightly outward toward apex tangent
    ctrl_l = (p_left[0] + 0.35 * (apex[0] - mx), p_left[1] + 0.35 * (apex[1] - my))
    ctrl_r = (p_right[0] + 0.35 * (apex[0] - mx), p_right[1] + 0.35 * (apex[1] - my))
    for i in range(steps + 1):
        t = i / steps
        u = 1.0 - t
        pts.append((
            u * u * p_left[0] + 2 * u * t * ctrl_l[0] + t * t * apex[0],
            u * u * p_left[1] + 2 * u * t * ctrl_l[1] + t * t * apex[1],
        ))
    for i in range(1, steps + 1):
        t = i / steps
        u = 1.0 - t
        pts.append((
            u * u * apex[0] + 2 * u * t * ctrl_r[0] + t * t * p_right[0],
            u * u * apex[1] + 2 * u * t * ctrl_r[1] + t * t * p_right[1],
        ))
    return pts


def gen_gothic_tracery(ctx: ConstructionContext) -> ConstructionOutput:
    R = ctx.radius_mm
    w = max(1.4, float(ctx.params.get("layout.ring_material_width_mm", 2.8)))
    order = max(6, min(16 if ctx.draft else 24, int(ctx.params.get("symmetry.order", 12))))
    rings = max(2, min(4, int(ctx.params.get("layout.ring_count", 3))))
    core_r = max(R * 0.16, float(ctx.params.get("layout.central_opening_mm", 14.0)))

    qsegs = 14 if ctx.draft else 28
    arch_steps = 8 if ctx.draft else 16
    parts: list[Any] = []
    lines: list[list[tuple[float, float]]] = []

    # Central oculus rose
    parts.append(ring_band(0.0, 0.0, core_r, w, quad_segs=qsegs * 2))
    parts.append(_make_foil_band(0.0, 0.0, core_r * 0.92, min(8, max(4, order // 2)), w * 0.8, 0.0, qsegs))

    # Concentric tracery zones
    r_mid = core_r + 0.45 * (R * 0.96 - core_r)
    r_outer = R * 0.96
    parts.append(ring_band(0.0, 0.0, r_mid, w, quad_segs=qsegs * 2))
    parts.append(ring_band(0.0, 0.0, r_outer, w * 1.1, quad_segs=qsegs * 2))

    sector_ang = 2.0 * math.pi / order
    for k in range(order):
        a0 = k * sector_ang
        a1 = (k + 1) * sector_ang
        am = 0.5 * (a0 + a1)

        # Primary radial colonnette
        parts.append(stroke_polyline([(core_r * math.cos(a0), core_r * math.sin(a0)), (r_outer * math.cos(a0), r_outer * math.sin(a0))], w, quad_segs=3))

        # Inner lancet arch spanning [a0, a1] from core_r to r_mid
        p_l = (core_r * math.cos(a0), core_r * math.sin(a0))
        p_r = (core_r * math.cos(a1), core_r * math.sin(a1))
        apex_in = (r_mid * 0.96 * math.cos(am), r_mid * 0.96 * math.sin(am))
        arch_in = _pointed_arch_pts(p_l, p_r, apex_in, arch_steps)
        parts.append(stroke_polyline(arch_in, w * 0.85, quad_segs=3))

        # Outer twin lancets + spandrel quatrefoil oculus
        q_l = (r_mid * math.cos(a0), r_mid * math.sin(a0))
        q_m = (r_mid * math.cos(am), r_mid * math.sin(am))
        q_r = (r_mid * math.cos(a1), r_mid * math.sin(a1))

        sub_r = r_mid + 0.62 * (r_outer - r_mid)
        a_l = 0.5 * (a0 + am)
        a_r = 0.5 * (am + a1)
        apex_1 = (sub_r * math.cos(a_l), sub_r * math.sin(a_l))
        apex_2 = (sub_r * math.cos(a_r), sub_r * math.sin(a_r))
        parts.append(stroke_polyline(_pointed_arch_pts(q_l, q_m, apex_1, arch_steps), w * 0.78, quad_segs=3))
        parts.append(stroke_polyline(_pointed_arch_pts(q_m, q_r, apex_2, arch_steps), w * 0.78, quad_segs=3))

        # Outer enclosing arch + spandrel trefoil/oculus
        apex_out = (r_outer * 0.98 * math.cos(am), r_outer * 0.98 * math.sin(am))
        parts.append(stroke_polyline(_pointed_arch_pts(q_l, q_r, apex_out, arch_steps), w * 0.9, quad_segs=3))

        oc_r = min((r_outer - r_mid) * 0.24, r_outer * math.sin(0.25 * sector_ang) * 0.85)
        if oc_r > w * 1.1:
            oc_dist = r_mid + 0.68 * (r_outer - r_mid)
            ox, oy = oc_dist * math.cos(am), oc_dist * math.sin(am)
            parts.append(ring_band(ox, oy, oc_r, w * 0.75, quad_segs=qsegs))
            if rings >= 3:
                turn = math.radians(orientation_turn(ctx.params, math.degrees(am), k, 3))
                parts.append(_make_foil_band(ox, oy, oc_r * 0.88, 3, w * 0.65, am + turn, max(8, qsegs // 2)))

        lines.append([p_l, apex_in, p_r])

    solid = _clip_disk(safe_union(parts), R, ctx.draft)
    return ConstructionOutput(solid=solid, construction_lines=lines[:120], effective_depth=rings)


# ---------------------------------------------------------------------------
# 5. Nested starburst rays & concentric rings
# ---------------------------------------------------------------------------
def gen_nested_starburst(ctx: ConstructionContext) -> ConstructionOutput:
    R = ctx.radius_mm
    w = max(1.4, float(ctx.params.get("layout.ring_material_width_mm", 2.8)))
    star_pts = max(5, min(24, int(ctx.params.get("motif.star_points", 12))))
    inner_ratio = min(0.85, max(0.22, float(ctx.params.get("motif.star_inner_ratio", 0.48))))
    rings = max(2, min(7, int(ctx.params.get("layout.ring_count", 4))))
    phase_rad = math.radians(float(ctx.params.get("symmetry.phase_deg", 15.0)))
    core_r = max(R * 0.08, float(ctx.params.get("layout.central_opening_mm", 10.0)))

    qsegs = 20 if ctx.draft else 48
    parts: list[Any] = [ring_band(0.0, 0.0, core_r, w, quad_segs=qsegs)]
    lines: list[list[tuple[float, float]]] = []

    for ri in range(rings):
        r_out = core_r + (R * 0.96 - core_r) * ((ri + 1) / rings)
        r_in = max(core_r, r_out * inner_ratio)
        ph = ri * phase_rad
        pts = _star_ring_pts(star_pts, r_out, r_in, ph)
        parts.append(stroke_polyline(pts, w, closed=True, quad_segs=3))
        parts.append(ring_band(0.0, 0.0, r_out, w * 0.9, quad_segs=qsegs))
        lines.append(pts + [pts[0]])

    # Primary & secondary radial starburst rays
    for k in range(star_pts):
        ang = 2.0 * math.pi * k / star_pts
        parts.append(stroke_polyline([(core_r * math.cos(ang), core_r * math.sin(ang)), (R * 0.96 * math.cos(ang), R * 0.96 * math.sin(ang))], w * 0.85, quad_segs=3))
        ang_mid = ang + math.pi / star_pts
        parts.append(stroke_polyline([(core_r * math.cos(ang_mid), core_r * math.sin(ang_mid)), (R * 0.72 * math.cos(ang_mid), R * 0.72 * math.sin(ang_mid))], w * 0.7, quad_segs=3))

    solid = _clip_disk(safe_union(parts), R, ctx.draft)
    return ConstructionOutput(solid=solid, construction_lines=lines[:120], effective_depth=rings)


# ---------------------------------------------------------------------------
# 6. Scallop shells, Greek key meanders & fretwork
# ---------------------------------------------------------------------------
def _greek_key_unit(r0: float, r1: float, a0: float, a1: float) -> list[tuple[float, float]]:
    """Build one continuous spiral Greek-key meander unit in polar coords (r, theta)."""
    dr = r1 - r0
    da = a1 - a0
    # Meander path in normalized (u in [0,1] angular, v in [0,1] radial)
    uv_pts = [
        (0.0, 0.12),
        (0.84, 0.12),
        (0.84, 0.88),
        (0.16, 0.88),
        (0.16, 0.34),
        (0.62, 0.34),
        (0.62, 0.66),
        (0.38, 0.66),
        (0.38, 0.50),
        (0.46, 0.50),
    ]
    # Connect outward from unit end or build continuous outer-step meander
    # Continuous meander (no dead end; loops smoothly to next cell at (1.0, 0.12)):
    uv_continuous = [
        (0.0, 0.12),
        (0.82, 0.12),
        (0.82, 0.88),
        (0.18, 0.88),
        (0.18, 0.35),
        (0.62, 0.35),
        (0.62, 0.65),
        (0.38, 0.65),
        (0.38, 0.50),
        (0.48, 0.50),
        (0.48, 0.50),
    ]
    # Better: classic continuous interlocking Greek key path from (0, 0.12) to (1.0, 0.12)
    uv_pts = [
        (0.00, 0.14),
        (0.84, 0.14),
        (0.84, 0.86),
        (0.16, 0.86),
        (0.16, 0.36),
        (0.60, 0.36),
        (0.60, 0.64),
        (0.36, 0.64),
    ]
    # Note: connect back to outer ring edge via radial tie or use pure continuous wave-fret:
    # A pure continuous double-spiral fret from (0, 0.15) to (1, 0.15) without self-intersection:
    uv_fret = [
        (0.00, 0.15),
        (0.76, 0.15),
        (0.76, 0.85),
        (0.18, 0.85),
        (0.18, 0.42),
        (0.54, 0.42),
        (0.54, 0.64),
        (0.36, 0.64),
        (0.36, 0.52),
        (0.44, 0.52),
    ]
    # Wait: if we end at (0.44, 0.52), it's a crisp spiral key tied to the inner rail at (0, 0.15)!
    # Let's map (u, v) -> polar (r, theta)
    out: list[tuple[float, float]] = []
    for u, v in uv_fret:
        r = r0 + v * dr
        a = a0 + u * da
        out.append((r * math.cos(a), r * math.sin(a)))
    return out


def gen_scallop_fretwork(ctx: ConstructionContext) -> ConstructionOutput:
    R = ctx.radius_mm
    w = max(1.4, float(ctx.params.get("layout.ring_material_width_mm", 2.6)))
    order = max(6, min(16 if ctx.draft else 24, int(ctx.params.get("symmetry.order", 12))))
    rings = max(2, min(5, int(ctx.params.get("layout.ring_count", 3))))
    variant = str(ctx.coefficients.get("variant", "combined"))

    qsegs = 16 if ctx.draft else 36
    arc_steps = 8 if ctx.draft else 16
    parts: list[Any] = []
    lines: list[list[tuple[float, float]]] = []

    # Outer Greek key fretwork border band
    r_fret_out = R * 0.95
    r_fret_in = R * (0.68 if variant == "combined" else 0.30 if variant == "greek_key" else 0.84)
    parts.append(ring_band(0.0, 0.0, r_fret_out, w, quad_segs=qsegs))
    parts.append(ring_band(0.0, 0.0, r_fret_in, w, quad_segs=qsegs))

    if variant in ("combined", "greek_key"):
        n_keys = order
        for k in range(n_keys):
            a0 = 2.0 * math.pi * k / n_keys
            a1 = 2.0 * math.pi * (k + 1) / n_keys
            pts = _greek_key_unit(r_fret_in, r_fret_out, a0, a1)
            parts.append(stroke_polyline(pts, w * 0.85, quad_segs=3))
            # Bridge key end cleanly to outer rail so it forms a stiff fretwork cell
            parts.append(stroke_polyline([(r_fret_in * math.cos(a0), r_fret_in * math.sin(a0)), (r_fret_out * math.cos(a0), r_fret_out * math.sin(a0))], w * 0.8, quad_segs=3))
            lines.append(pts)

    # Inner imbricated scallop shells / seigaiha fans
    if variant in ("combined", "scallop_shell"):
        r_scallop_max = r_fret_in if variant == "combined" else R * 0.92
        n_shells = max(6, order)
        n_layers = max(2, min(4, rings))
        core_r = max(R * 0.12, r_scallop_max * 0.18)
        parts.append(ring_band(0.0, 0.0, core_r, w, quad_segs=qsegs))

        for li in range(n_layers):
            r_base = core_r + (r_scallop_max - core_r) * (li / n_layers)
            r_top = core_r + (r_scallop_max - core_r) * ((li + 1) / n_layers)
            shell_r = (r_top - r_base) * 1.15
            phase = (math.pi / n_shells) * (li % 2)
            for k in range(n_shells):
                ang = phase + 2.0 * math.pi * k / n_shells
                cx, cy = r_base * math.cos(ang), r_base * math.sin(ang)
                # Concentric scallop fan arcs
                for sub_r in (shell_r * 0.45, shell_r * 0.72, shell_r):
                    pts = _arc_pts(cx, cy, sub_r, ang - 0.55 * math.pi, ang + 0.55 * math.pi, arc_steps)
                    parts.append(stroke_polyline(pts, w * 0.75, quad_segs=3))
                # Radial shell flutes
                for fl in (-1, 0, 1):
                    fang = ang + fl * 0.32 * math.pi
                    parts.append(stroke_polyline([(cx, cy), (cx + shell_r * math.cos(fang), cy + shell_r * math.sin(fang))], w * 0.65, quad_segs=2))

    solid = _clip_disk(safe_union(parts), R, ctx.draft)
    return ConstructionOutput(solid=solid, construction_lines=lines[:120], effective_depth=rings)


# ---------------------------------------------------------------------------
# 7. Gothic fan vaults & Art Deco sunbursts
# ---------------------------------------------------------------------------
def gen_fan_vault_art_deco(ctx: ConstructionContext) -> ConstructionOutput:
    R = ctx.radius_mm
    w = max(1.4, float(ctx.params.get("layout.ring_material_width_mm", 2.6)))
    order = max(6, min(16 if ctx.draft else 24, int(ctx.params.get("symmetry.order", 12))))
    rings = max(2, min(6, int(ctx.params.get("layout.ring_count", 4))))
    variant = str(ctx.coefficients.get("variant", "art_deco_sunburst"))

    qsegs = 18 if ctx.draft else 40
    parts: list[Any] = []
    lines: list[list[tuple[float, float]]] = []

    parts.append(ring_band(0.0, 0.0, R * 0.96, w * 1.1, quad_segs=qsegs))

    if variant == "fan_vault":
        # Gothic fan vault conoids springing from N perimeter bosses + central lierne star
        n_boss = max(4, min(12, order // 2 if order >= 8 else order))
        core_r = R * 0.25
        parts.append(ring_band(0.0, 0.0, core_r, w, quad_segs=qsegs))
        n_ribs = 4 if ctx.draft else 6
        arc_steps = 8 if ctx.draft else 16

        for k in range(n_boss):
            ang = 2.0 * math.pi * k / n_boss
            bx, by = R * 0.96 * math.cos(ang), R * 0.96 * math.sin(ang)
            inward_ang = ang + math.pi
            # Fan conoid ribs radiating inward across [-pi/n_boss, +pi/n_boss]
            spread = math.pi / n_boss * 0.95
            for ri in range(n_ribs):
                ra = inward_ang - spread + 2.0 * spread * ri / max(1, n_ribs - 1)
                rib_len = R * 0.72
                p_end = (bx + rib_len * math.cos(ra), by + rib_len * math.sin(ra))
                parts.append(stroke_polyline([(bx, by), p_end], w * 0.78, quad_segs=3))
                lines.append([(bx, by), p_end])
            # Transverse tierceron/lierne arcs around each boss
            for li in range(1, rings + 1):
                rad = R * 0.70 * (li / rings)
                pts = _arc_pts(bx, by, rad, inward_ang - spread, inward_ang + spread, arc_steps)
                parts.append(stroke_polyline(pts, w * 0.8, quad_segs=3))
        # Central star lierne ribs
        parts.append(stroke_polyline(_star_ring_pts(n_boss, core_r * 1.45, core_r * 0.65, 0.0), w, closed=True, quad_segs=3))
    else:
        # Art Deco stepped sunbursts & overlapping arch chevrons
        core_r = max(R * 0.14, float(ctx.params.get("layout.central_opening_mm", 12.0)))
        parts.append(ring_band(0.0, 0.0, core_r, w, quad_segs=qsegs))
        for ri in range(rings):
            r0 = core_r + (R * 0.95 - core_r) * (ri / rings)
            r1 = core_r + (R * 0.95 - core_r) * ((ri + 1) / rings)
            rm = 0.5 * (r0 + r1)
            # Stepped chevron ring
            stepped_pts: list[tuple[float, float]] = []
            for k in range(order):
                a0 = 2.0 * math.pi * k / order
                a_mid = 2.0 * math.pi * (k + 0.5) / order
                a1 = 2.0 * math.pi * (k + 1) / order
                stepped_pts.append((r0 * math.cos(a0), r0 * math.sin(a0)))
                stepped_pts.append((rm * math.cos(a0), rm * math.sin(a0)))
                stepped_pts.append((r1 * math.cos(a_mid), r1 * math.sin(a_mid)))
                stepped_pts.append((rm * math.cos(a1), rm * math.sin(a1)))
            parts.append(stroke_polyline(stepped_pts, w * 0.85, closed=True, quad_segs=3))
            lines.append(stepped_pts[:16])

        # Fluted Deco sunrays
        for k in range(order):
            ang = 2.0 * math.pi * k / order
            parts.append(stroke_polyline([(core_r * math.cos(ang), core_r * math.sin(ang)), (R * 0.96 * math.cos(ang), R * 0.96 * math.sin(ang))], w * 0.9, quad_segs=3))

    solid = _clip_disk(safe_union(parts), R, ctx.draft)
    return ConstructionOutput(solid=solid, construction_lines=lines[:120], effective_depth=rings)


# ---------------------------------------------------------------------------
# 8. Recursive diamond & lozenge mosaic
# ---------------------------------------------------------------------------
def _subdivide_lozenge(
    p0: tuple[float, float],
    p1: tuple[float, float],
    p2: tuple[float, float],
    p3: tuple[float, float],
    depth: int,
    edges: list[tuple[tuple[float, float], tuple[float, float]]],
    min_len: float,
) -> None:
    edges.extend([(p0, p1), (p1, p2), (p2, p3), (p3, p0)])
    if depth <= 0:
        return
    if math.hypot(p2[0] - p0[0], p2[1] - p0[1]) < min_len:
        return
    # Midpoints of the 4 sides form an inscribed diamond + 4 corner triangles, or 4 quadrant lozenges
    m01 = (0.5 * (p0[0] + p1[0]), 0.5 * (p0[1] + p1[1]))
    m12 = (0.5 * (p1[0] + p2[0]), 0.5 * (p1[1] + p2[1]))
    m23 = (0.5 * (p2[0] + p3[0]), 0.5 * (p2[1] + p3[1]))
    m30 = (0.5 * (p3[0] + p0[0]), 0.5 * (p3[1] + p0[1]))
    center = (0.25 * (p0[0] + p1[0] + p2[0] + p3[0]), 0.25 * (p0[1] + p1[1] + p2[1] + p3[1]))

    # Subdivide into 4 smaller lozenges sharing center
    _subdivide_lozenge(p0, m01, center, m30, depth - 1, edges, min_len)
    _subdivide_lozenge(m01, p1, m12, center, depth - 1, edges, min_len)
    _subdivide_lozenge(center, m12, p2, m23, depth - 1, edges, min_len)
    _subdivide_lozenge(m30, center, m23, p3, depth - 1, edges, min_len)


def gen_diamond_mosaic(ctx: ConstructionContext) -> ConstructionOutput:
    R = ctx.radius_mm
    w = max(1.3, float(ctx.params.get("layout.ring_material_width_mm", 2.5)))
    order = max(5, min(14 if ctx.draft else 18, int(ctx.params.get("symmetry.order", 8))))
    raw_depth = int(ctx.params.get("recursion.max_depth", 2))
    depth = max(0, min(1 if ctx.draft else 2, raw_depth))
    min_ext = max(6.0, float(ctx.params.get("recursion.min_child_extent_mm", 8.0)))

    qsegs = 18 if ctx.draft else 44
    edges: list[tuple[tuple[float, float], tuple[float, float]]] = []
    # Concentric staggered diamond star rings (inspired by radial lozenge star mosaics)
    r_step = (R * 0.94) / 2.2
    for k in range(order):
        a0 = 2.0 * math.pi * k / order
        a_mid = 2.0 * math.pi * (k + 0.5) / order
        a1 = 2.0 * math.pi * (k + 1) / order

        p0 = (0.0, 0.0)
        p1 = (r_step * math.cos(a0), r_step * math.sin(a0))
        p2 = (2.0 * r_step * math.cos(a_mid), 2.0 * r_step * math.sin(a_mid))
        p3 = (r_step * math.cos(a1), r_step * math.sin(a1))
        _subdivide_lozenge(p0, p1, p2, p3, depth, edges, min_ext)

        # Outer bridging lozenge in valley
        q0 = p1
        q1 = p2
        q2 = (R * 0.96 * math.cos(a0), R * 0.96 * math.sin(a0))
        a_prev_mid = 2.0 * math.pi * (k - 0.5) / order
        q3 = (2.0 * r_step * math.cos(a_prev_mid), 2.0 * r_step * math.sin(a_prev_mid))
        _subdivide_lozenge(q0, q1, q2, q3, max(0, depth - 1), edges, min_ext)

    seen: set[tuple[tuple[int, int], tuple[int, int]]] = set()
    parts: list[Any] = [ring_band(0.0, 0.0, R * 0.96, w, quad_segs=qsegs)]
    for a, b in edges:
        if math.hypot(a[0] - b[0], a[1] - b[1]) < 0.5:
            continue
        k1 = (int(round(a[0] * 50)), int(round(a[1] * 50)))
        k2 = (int(round(b[0] * 50)), int(round(b[1] * 50)))
        ek = (k1, k2) if k1 <= k2 else (k2, k1)
        if ek not in seen:
            seen.add(ek)
            parts.append(stroke_polyline([a, b], w, quad_segs=3))

    solid = _clip_disk(safe_union(parts), R, ctx.draft)
    return ConstructionOutput(solid=solid, effective_depth=depth + 1)


def register_extended_ornament() -> None:
    specs = [
        ConstructionSpec(
            "celtic_knot", "Celtic Knotwork", "ornament", "extended",
            "Annular interlaced Celtic plait strands with alternating over/under crossing gaps and tied boundary rings.",
            "Dihedral D_n", ("primary_layout", "border", "motif"), 1.5, "Symmetry order & ring count",
            gen_celtic_knot, variants=("annular_plait",),
        ),
        ConstructionSpec(
            "braid_weave", "Braid & Basket Weave", "ornament", "extended",
            "Artin braid permutation strands around concentric tracks or orthogonal basket-weave lattice.",
            "Cyclic C_n / Dihedral D_4", ("primary_layout", "border", "infill"), 1.5, "Strand count & symmetry order",
            gen_braid_weave, variants=("radial_braid", "basket_weave"),
        ),
        ConstructionSpec(
            "quatrefoil_trefoil", "Quatrefoil & Trefoil Tracery", "ornament", "extended",
            "Concentric rings of multi-lobe architectural foil bands (trefoil, quatrefoil) with tangent spandrel rings.",
            "Dihedral D_n", ("primary_layout", "motif", "infill"), 1.4, "Ring count & symmetry order",
            gen_quatrefoil_trefoil, variants=("quatrefoil_lattice", "trefoil_screen"),
        ),
        ConstructionSpec(
            "gothic_tracery", "Gothic Rose Window Tracery", "ornament", "extended",
            "Pointed lancet arches, central rose oculus, twin sub-lancets, and spandrel trefoil medallions.",
            "Dihedral D_n", ("primary_layout", "motif"), 1.6, "Symmetry order & ring count",
            gen_gothic_tracery, variants=("rose_window",),
        ),
        ConstructionSpec(
            "nested_starburst", "Nested Starburst", "ornament", "extended",
            "Staggered nested star polygons, radial rays, and concentric structural rings.",
            "Dihedral D_k", ("primary_layout", "motif"), 1.2, "Ring count & star point count",
            gen_nested_starburst, variants=("staggered_starburst",),
        ),
        ConstructionSpec(
            "scallop_fretwork", "Scallop & Greek Key Fretwork", "ornament", "extended",
            "Greek key spiral meander border combined with imbricated scallop shell / seigaiha fan arches.",
            "Dihedral D_n", ("primary_layout", "border", "infill"), 1.4, "Ring count & symmetry order",
            gen_scallop_fretwork, variants=("combined", "greek_key", "scallop_shell"),
        ),
        ConstructionSpec(
            "fan_vault_art_deco", "Fan Vault & Art Deco Sunburst", "ornament", "extended",
            "Art Deco stepped chevron sunbursts and Gothic fan-vault conoid rib networks.",
            "Dihedral D_n", ("primary_layout", "motif"), 1.4, "Ring count & symmetry order",
            gen_fan_vault_art_deco, variants=("art_deco_sunburst", "fan_vault"),
        ),
        ConstructionSpec(
            "diamond_mosaic", "Recursive Diamond Mosaic", "ornament", "extended",
            "Radial lozenge star mosaic recursively subdivided into nested diamond cells.",
            "Dihedral D_n", ("primary_layout", "infill"), 1.5, "Max depth & min child extent",
            gen_diamond_mosaic, variants=("recursive_lozenge",),
        ),
    ]
    for s in specs:
        register_construction(s)
