"""Extended Recursive Paths & Space-Filling Curves for Mandala Studio (9 families).

Implements:
- hilbert_curve: Finite-order Hilbert curve converted to joined band
- peano_curve: Finite-order 3x3 Peano space-filling curve
- moore_curve: Closed Moore space-filling loop
- gosper_curve: Hexagonal Gosper flowsnake curve
- levy_c_curve: Radially replicated Levy C fractal curve
- heighway_dragon: 4-fold radial Heighway dragon fold curve
- terdragon_curve: 3/6-fold radial Terdragon curve
- cesaro_minkowski: Cesaro & Minkowski sausage fractal borders
- vicsek_htree_cross: Vicsek, H-tree & Greek cross recursive substitutions
"""

from __future__ import annotations

import cmath
import math
from typing import Any

from shapely.affinity import rotate
from shapely.geometry import Point

from mandala_core.constructions.base import (
    ConstructionContext,
    ConstructionOutput,
    ConstructionSpec,
    register_construction,
    safe_union,
)
from mandala_core.primitives import ring_band, stroke_polyline


def _expand_lsystem(axiom: str, rules: dict[str, str], depth: int, max_len: int = 8000) -> str:
    s = axiom
    for _ in range(depth):
        out: list[str] = []
        total = 0
        for ch in s:
            rep = rules.get(ch, ch)
            out.append(rep)
            total += len(rep)
            if total > max_len:
                break
        s = "".join(out)
        if len(s) > max_len:
            s = s[:max_len]
            break
    return s


def _trace_turtle(program: str, angle_deg: float, draw_chars: set[str], max_pts: int = 2000) -> list[tuple[float, float]]:
    ang = 0.0
    step_ang = math.radians(angle_deg)
    x, y = 0.0, 0.0
    pts: list[tuple[float, float]] = [(x, y)]
    for ch in program:
        if ch in draw_chars:
            x += math.cos(ang)
            y += math.sin(ang)
            pts.append((x, y))
            if len(pts) >= max_pts:
                break
        elif ch == "+":
            ang += step_ang
        elif ch == "-":
            ang -= step_ang
    return pts


def _fit_pts_in_disk(pts: list[tuple[float, float]], target_r: float) -> list[tuple[float, float]]:
    if not pts:
        return pts
    xs = [p[0] for p in pts]
    ys = [p[1] for p in pts]
    cx = 0.5 * (min(xs) + max(xs))
    cy = 0.5 * (min(ys) + max(ys))
    centered = [(x - cx, y - cy) for x, y in pts]
    max_d = max((math.hypot(x, y) for x, y in centered), default=1.0)
    if max_d < 1e-6:
        return centered
    s = target_r / max_d
    return [(x * s, y * s) for x, y in centered]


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


# ---------------------------------------------------------------------------
# 1. Hilbert Curve
# ---------------------------------------------------------------------------
def gen_hilbert_curve(ctx: ConstructionContext) -> ConstructionOutput:
    R = ctx.radius_mm * 0.94
    w = max(1.4, min(float(ctx.params.get("layout.ring_material_width_mm", 2.4)), R * 0.08))
    depth = min(3 if ctx.draft else 4, max(2, int(ctx.params.get("recursion.max_depth", 3))))
    prog = _expand_lsystem("A", {"A": "-BF+AFA+FB-", "B": "+AF-BFB-FA+"}, depth, max_len=3500)
    pts = _fit_pts_in_disk(_trace_turtle(prog, 90.0, {"F"}, max_pts=1200), R * 0.94)
    qsegs = 14 if ctx.draft else 32

    parts: list[Any] = [
        ring_band(0.0, 0.0, R, w * 1.1, quad_segs=qsegs),
        stroke_polyline(pts, w * 0.85, closed=False, quad_segs=3),
    ]
    # Anchor endpoints & diagonal frame to outer ring
    if pts:
        for end_pt in (pts[0], pts[-1]):
            ang = math.atan2(end_pt[1], end_pt[0])
            parts.append(stroke_polyline([end_pt, (R * math.cos(ang), R * math.sin(ang))], w * 0.85, quad_segs=3))
    parts.extend(_radial_spokes(R * 0.72, R, 4, w * 0.8, offset_rad=math.pi / 4.0))
    return ConstructionOutput(solid=safe_union(parts), effective_depth=depth)


# ---------------------------------------------------------------------------
# 2. Peano Curve
# ---------------------------------------------------------------------------
def gen_peano_curve(ctx: ConstructionContext) -> ConstructionOutput:
    R = ctx.radius_mm * 0.94
    w = max(1.4, min(float(ctx.params.get("layout.ring_material_width_mm", 2.2)), R * 0.07))
    depth = min(2 if ctx.draft else 3, max(1, int(ctx.params.get("recursion.max_depth", 2))))
    rules = {"X": "XFYFX+F+YFXFY-F-XFYFX", "Y": "YFXFY-F-XFYFX+F+YFXFY"}
    prog = _expand_lsystem("X", rules, depth, max_len=5000)
    pts = _fit_pts_in_disk(_trace_turtle(prog, 90.0, {"F"}, max_pts=1400), R * 0.94)
    qsegs = 14 if ctx.draft else 32

    parts: list[Any] = [
        ring_band(0.0, 0.0, R, w * 1.1, quad_segs=qsegs),
        stroke_polyline(pts, w * 0.82, closed=False, quad_segs=3),
    ]
    if pts:
        for end_pt in (pts[0], pts[-1]):
            ang = math.atan2(end_pt[1], end_pt[0])
            parts.append(stroke_polyline([end_pt, (R * math.cos(ang), R * math.sin(ang))], w * 0.85, quad_segs=3))
    return ConstructionOutput(solid=safe_union(parts), effective_depth=depth)


# ---------------------------------------------------------------------------
# 3. Moore Curve (Closed Loop)
# ---------------------------------------------------------------------------
def gen_moore_curve(ctx: ConstructionContext) -> ConstructionOutput:
    R = ctx.radius_mm * 0.94
    w = max(1.4, min(float(ctx.params.get("layout.ring_material_width_mm", 2.4)), R * 0.08))
    depth = min(2 if ctx.draft else 3, max(1, int(ctx.params.get("recursion.max_depth", 3)) - 1))
    rules = {"L": "-RF+LFL+FR-", "R": "+LF-RFR-FL+"}
    prog = _expand_lsystem("LFL+F+LFL", rules, depth, max_len=4000)
    pts = _fit_pts_in_disk(_trace_turtle(prog, 90.0, {"F"}, max_pts=1200), R * 0.94)
    qsegs = 14 if ctx.draft else 32

    parts: list[Any] = [
        ring_band(0.0, 0.0, R, w * 1.1, quad_segs=qsegs),
        stroke_polyline(pts, w * 0.84, closed=True, quad_segs=3),
        ring_band(0.0, 0.0, R * 0.16, w * 0.85, quad_segs=qsegs),
    ]
    parts.extend(_radial_spokes(R * 0.16, R, 4, w * 0.82, offset_rad=math.pi / 4.0))
    return ConstructionOutput(solid=safe_union(parts), effective_depth=depth + 1)


# ---------------------------------------------------------------------------
# 4. Gosper Flowsnake Curve
# ---------------------------------------------------------------------------
def gen_gosper_curve(ctx: ConstructionContext) -> ConstructionOutput:
    R = ctx.radius_mm * 0.94
    w = max(1.4, min(float(ctx.params.get("layout.ring_material_width_mm", 2.4)), R * 0.08))
    depth = min(2 if ctx.draft else 3, max(1, int(ctx.params.get("recursion.max_depth", 3))))
    rules = {"A": "A-B--B+A++AA+B-", "B": "+A-BB--B-A++A+B"}
    prog = _expand_lsystem("A", rules, depth, max_len=4000)
    pts = _fit_pts_in_disk(_trace_turtle(prog, 60.0, {"A", "B"}, max_pts=1200), R * 0.94)
    qsegs = 14 if ctx.draft else 32

    parts: list[Any] = [
        ring_band(0.0, 0.0, R, w * 1.1, quad_segs=qsegs),
        stroke_polyline(pts, w * 0.82, closed=False, quad_segs=3),
    ]
    if pts:
        for end_pt in (pts[0], pts[-1]):
            ang = math.atan2(end_pt[1], end_pt[0])
            parts.append(stroke_polyline([end_pt, (R * math.cos(ang), R * math.sin(ang))], w * 0.85, quad_segs=3))
    parts.extend(_radial_spokes(R * 0.78, R, 6, w * 0.8))
    return ConstructionOutput(solid=safe_union(parts), effective_depth=depth)


# ---------------------------------------------------------------------------
# 5. Levy C Fractal Curve (Radially Replicated)
# ---------------------------------------------------------------------------
def gen_levy_c_curve(ctx: ConstructionContext) -> ConstructionOutput:
    R = ctx.radius_mm * 0.94
    w = max(1.4, min(float(ctx.params.get("layout.ring_material_width_mm", 2.2)), R * 0.07))
    depth = min(5 if ctx.draft else 7, max(3, int(ctx.params.get("recursion.max_depth", 5)) + 2))
    order = max(4, min(8, int(ctx.params.get("symmetry.order", 4))))
    qsegs = 14 if ctx.draft else 32

    prog = _expand_lsystem("F", {"F": "+F--F+"}, depth, max_len=2500)
    raw = _trace_turtle(prog, 45.0, {"F"}, max_pts=600)
    # Map segment (raw[0] -> raw[-1]) onto (r_core, 0) -> (R, 0) or chord
    p_end = raw[-1]
    span = max(math.hypot(p_end[0], p_end[1]), 1e-6)
    ang0 = math.atan2(p_end[1], p_end[0])
    r_core = R * 0.18
    arm_len = (R - r_core) * 0.92
    scale_f = arm_len / span
    c_rot = cmath.rect(scale_f, -ang0)
    arm_pts = [
        (r_core + (complex(x, y) * c_rot).real, (complex(x, y) * c_rot).imag)
        for x, y in raw
    ]
    arm_geom = stroke_polyline(arm_pts, w * 0.78, closed=False, quad_segs=3)

    parts: list[Any] = [
        ring_band(0.0, 0.0, R, w * 1.1, quad_segs=qsegs),
        ring_band(0.0, 0.0, r_core, w * 0.95, quad_segs=qsegs),
    ]
    for k in range(order):
        parts.append(rotate(arm_geom, k * 360.0 / order, origin=(0.0, 0.0)))
    parts.extend(_radial_spokes(r_core, R, order, w * 0.8))

    clip_disk = Point(0.0, 0.0).buffer(R + w * 0.55, quad_segs=qsegs)
    solid = safe_union(parts).intersection(clip_disk)
    solid = safe_union([solid, ring_band(0.0, 0.0, R, w * 1.1, quad_segs=qsegs)])
    return ConstructionOutput(solid=solid, effective_depth=depth)


# ---------------------------------------------------------------------------
# 6. Heighway Dragon Fold Curve (4-Fold Radial)
# ---------------------------------------------------------------------------
def gen_heighway_dragon(ctx: ConstructionContext) -> ConstructionOutput:
    R = ctx.radius_mm * 0.94
    w = max(1.4, min(float(ctx.params.get("layout.ring_material_width_mm", 2.2)), R * 0.07))
    depth = min(6 if ctx.draft else 8, max(4, int(ctx.params.get("recursion.max_depth", 6)) + 2))
    qsegs = 14 if ctx.draft else 32

    prog = _expand_lsystem("FX", {"X": "X+YF+", "Y": "-FX-Y"}, depth, max_len=3000)
    raw = _trace_turtle(prog, 90.0, {"F"}, max_pts=600)
    max_d = max((math.hypot(x, y) for x, y in raw), default=1.0)
    s = (R * 0.94) / max(max_d, 1e-6)
    arm_pts = [(x * s, y * s) for x, y in raw]
    arm_geom = stroke_polyline(arm_pts, w * 0.82, closed=False, quad_segs=3)

    parts: list[Any] = [
        ring_band(0.0, 0.0, R, w * 1.1, quad_segs=qsegs),
        ring_band(0.0, 0.0, R * 0.14, w * 0.9, quad_segs=qsegs),
    ]
    for k in range(4):
        parts.append(rotate(arm_geom, k * 90.0, origin=(0.0, 0.0)))
    parts.extend(_radial_spokes(R * 0.14, R, 4, w * 0.8))

    clip_disk = Point(0.0, 0.0).buffer(R + w * 0.55, quad_segs=qsegs)
    solid = safe_union(parts).intersection(clip_disk)
    solid = safe_union([solid, ring_band(0.0, 0.0, R, w * 1.1, quad_segs=qsegs)])
    return ConstructionOutput(solid=solid, effective_depth=depth)


# ---------------------------------------------------------------------------
# 7. Terdragon Curve (3/6-Fold Radial)
# ---------------------------------------------------------------------------
def gen_terdragon_curve(ctx: ConstructionContext) -> ConstructionOutput:
    R = ctx.radius_mm * 0.94
    w = max(1.4, min(float(ctx.params.get("layout.ring_material_width_mm", 2.2)), R * 0.07))
    depth = min(4 if ctx.draft else 5, max(2, int(ctx.params.get("recursion.max_depth", 4))))
    reps = 3 if int(ctx.params.get("symmetry.order", 6)) % 2 == 1 else 6
    qsegs = 14 if ctx.draft else 32

    prog = _expand_lsystem("F", {"F": "F+F-F"}, depth, max_len=2500)
    raw = _trace_turtle(prog, 120.0, {"F"}, max_pts=600)
    max_d = max((math.hypot(x, y) for x, y in raw), default=1.0)
    s = (R * 0.94) / max(max_d, 1e-6)
    arm_pts = [(x * s, y * s) for x, y in raw]
    arm_geom = stroke_polyline(arm_pts, w * 0.80, closed=False, quad_segs=3)

    parts: list[Any] = [
        ring_band(0.0, 0.0, R, w * 1.1, quad_segs=qsegs),
        ring_band(0.0, 0.0, R * 0.15, w * 0.9, quad_segs=qsegs),
    ]
    for k in range(reps):
        parts.append(rotate(arm_geom, k * 360.0 / reps, origin=(0.0, 0.0)))
    parts.extend(_radial_spokes(R * 0.15, R, reps, w * 0.8))

    clip_disk = Point(0.0, 0.0).buffer(R + w * 0.55, quad_segs=qsegs)
    solid = safe_union(parts).intersection(clip_disk)
    solid = safe_union([solid, ring_band(0.0, 0.0, R, w * 1.1, quad_segs=qsegs)])
    return ConstructionOutput(solid=solid, effective_depth=depth)


# ---------------------------------------------------------------------------
# 8. Cesaro & Minkowski Sausage Fractal Border
# ---------------------------------------------------------------------------
def gen_cesaro_minkowski(ctx: ConstructionContext) -> ConstructionOutput:
    R = ctx.radius_mm * 0.94
    w = max(1.4, min(float(ctx.params.get("layout.ring_material_width_mm", 2.4)), R * 0.08))
    variant = str(ctx.coefficients.get("variant", "minkowski_sausage"))
    depth = min(2 if ctx.draft else 3, max(1, int(ctx.params.get("recursion.max_depth", 2))))
    rings = max(1, min(3, int(ctx.params.get("layout.ring_count", 2))))
    qsegs = 14 if ctx.draft else 32

    parts: list[Any] = [ring_band(0.0, 0.0, R, w * 1.1, quad_segs=qsegs)]

    if variant == "cesaro_fractal":
        sides = max(3, min(6, int(ctx.params.get("motif.polygon_sides", 4))))
        alpha = math.radians(82.0)
        base_poly = [cmath.rect(R * 0.88, 2.0 * math.pi * i / sides) for i in range(sides)]

        def cesaro_subdivide(pts_z: list[complex], d: int) -> list[complex]:
            for _ in range(d):
                nxt: list[complex] = []
                n = len(pts_z)
                for i in range(n):
                    a = pts_z[i]
                    b = pts_z[(i + 1) % n]
                    v = b - a
                    seg = abs(v)
                    if seg < 4.0:
                        nxt.append(a)
                        continue
                    frac = 1.0 / (2.0 * (1.0 + math.cos(alpha)))
                    p1 = a + v * frac
                    p3 = b - v * frac
                    u = v / seg
                    # Peak angled inward/outward at alpha
                    p2 = p1 + u * (seg * frac) * cmath.exp(-1j * alpha)
                    nxt.extend([a, p1, p2, p3])
                pts_z = nxt
                if len(pts_z) > 800:
                    break
            return pts_z

        c_pts = cesaro_subdivide(base_poly, depth)
        for r_i in range(rings):
            sf = 1.0 - 0.30 * r_i
            scaled = [(z.real * sf, z.imag * sf) for z in c_pts]
            parts.append(stroke_polyline(scaled, w * 0.85, closed=True, quad_segs=3))
        parts.extend(_radial_spokes(0.0, R, sides, w * 0.82))
    else:
        prog = _expand_lsystem("F+F+F+F", {"F": "F+F-F-FF+F+F-F"}, depth, max_len=3500)
        raw = _trace_turtle(prog, 90.0, {"F"}, max_pts=1100)
        for r_i in range(rings):
            sf = (0.94 - 0.28 * r_i) * R
            fitted = _fit_pts_in_disk(raw, sf)
            parts.append(stroke_polyline(fitted, w * 0.82, closed=True, quad_segs=3))
        parts.extend(_radial_spokes(0.0, R, 4, w * 0.82, offset_rad=math.pi / 4.0))

    parts.append(ring_band(0.0, 0.0, R * 0.16, w * 0.9, quad_segs=qsegs))
    return ConstructionOutput(solid=safe_union(parts), effective_depth=depth)


# ---------------------------------------------------------------------------
# 9. Vicsek, H-Tree & Greek Cross Recursive Substitution
# ---------------------------------------------------------------------------
def gen_vicsek_htree_cross(ctx: ConstructionContext) -> ConstructionOutput:
    R = ctx.radius_mm * 0.94
    w = max(1.4, min(float(ctx.params.get("layout.ring_material_width_mm", 2.4)), R * 0.08))
    variant = str(ctx.coefficients.get("variant", "vicsek"))
    depth = min(3 if ctx.draft else 4, max(2, int(ctx.params.get("recursion.max_depth", 3))))
    min_ext = max(float(ctx.params.get("recursion.min_child_extent_mm", 8.0)) * 0.5, 4.0)
    qsegs = 14 if ctx.draft else 32

    parts: list[Any] = [ring_band(0.0, 0.0, R, w * 1.1, quad_segs=qsegs)]
    eff = 0
    skipped = 0

    if variant == "htree":
        def htree(cx: float, cy: float, half: float, d: int) -> None:
            nonlocal eff, skipped
            if d > depth or half < min_ext or len(parts) >= ctx.max_nodes:
                skipped += 1
                return
            eff = max(eff, d)
            sw = max(w * 0.65, w * (0.85 ** (d - 1)))
            parts.append(stroke_polyline([(cx - half, cy), (cx + half, cy)], sw, quad_segs=3))
            parts.append(stroke_polyline([(cx - half, cy - half), (cx - half, cy + half)], sw, quad_segs=3))
            parts.append(stroke_polyline([(cx + half, cy - half), (cx + half, cy + half)], sw, quad_segs=3))
            nh = half * 0.5
            for sx in (-1.0, 1.0):
                for sy in (-1.0, 1.0):
                    htree(cx + sx * half, cy + sy * half, nh, d + 1)

        htree(0.0, 0.0, R * 0.42, 1)
        parts.extend(_radial_spokes(0.0, R, 4, w * 0.85))
    elif variant == "greek_cross":
        def cross(cx: float, cy: float, arm: float, d: int) -> None:
            nonlocal eff, skipped
            if d > depth or arm < min_ext or len(parts) >= ctx.max_nodes:
                skipped += 1
                return
            eff = max(eff, d)
            sw = max(w * 0.68, w * (0.88 ** (d - 1)))
            parts.append(stroke_polyline([(cx - arm, cy), (cx + arm, cy)], sw, quad_segs=3))
            parts.append(stroke_polyline([(cx, cy - arm), (cx, cy + arm)], sw, quad_segs=3))
            na = arm * 0.42
            for dx, dy in ((arm, 0.0), (-arm, 0.0), (0.0, arm), (0.0, -arm)):
                cross(cx + dx, cy + dy, na, d + 1)

        cross(0.0, 0.0, R * 0.52, 1)
        parts.extend(_radial_spokes(0.0, R, 4, w * 0.85))
    else:
        # Vicsek 5-cross fractal
        def vicsek(cx: float, cy: float, half: float, d: int) -> None:
            nonlocal eff, skipped
            if d > depth or half < min_ext or len(parts) >= ctx.max_nodes:
                skipped += 1
                return
            eff = max(eff, d)
            sw = max(w * 0.65, w * (0.88 ** (d - 1)))
            parts.append(stroke_polyline([(cx - half, cy), (cx + half, cy)], sw, quad_segs=3))
            parts.append(stroke_polyline([(cx, cy - half), (cx, cy + half)], sw, quad_segs=3))
            nh = half / 3.0
            for dx, dy in ((0.0, 0.0), (2.0 * nh, 0.0), (-2.0 * nh, 0.0), (0.0, 2.0 * nh), (0.0, -2.0 * nh)):
                vicsek(cx + dx, cy + dy, nh, d + 1)

        vicsek(0.0, 0.0, R * 0.88, 1)
        parts.extend(_radial_spokes(0.0, R, 4, w * 0.85))

    clip_disk = Point(0.0, 0.0).buffer(R + w * 0.55, quad_segs=qsegs)
    solid = safe_union(parts).intersection(clip_disk)
    solid = safe_union([solid, ring_band(0.0, 0.0, R, w * 1.1, quad_segs=qsegs)])
    return ConstructionOutput(solid=solid, effective_depth=eff, skipped_branches=skipped)


def register_extended_paths() -> None:
    specs = [
        ConstructionSpec(
            "hilbert_curve", "Hilbert Space-Filling Curve", "recursive_paths", "extended",
            "L-system A -> -BF+AFA+FB-, B -> +AF-BFB-FA+ at 90 deg, stroked to joined lattice.",
            "Bilateral D_1", ("primary_layout", "infill"), 1.4, "Order <= 4 & segment cap",
            gen_hilbert_curve, variants=("hilbert_square",),
        ),
        ConstructionSpec(
            "peano_curve", "Peano 3x3 Space-Filling Curve", "recursive_paths", "extended",
            "3x3 Peano L-system X -> XFYFX+F+YFXFY-F-XFYFX at 90 deg.",
            "Central C_2", ("primary_layout", "infill"), 1.5, "Order <= 3 & segment cap",
            gen_peano_curve, variants=("peano_grid",),
        ),
        ConstructionSpec(
            "moore_curve", "Moore Closed Space-Filling Curve", "recursive_paths", "extended",
            "Closed Moore loop axiom LFL+F+LFL with Hilbert-style rules.",
            "Dihedral D_4", ("primary_layout", "infill"), 1.4, "Order <= 3 & segment cap",
            gen_moore_curve, variants=("moore_closed",),
        ),
        ConstructionSpec(
            "gosper_curve", "Gosper Flowsnake Curve", "recursive_paths", "extended",
            "Hexagonal flowsnake A -> A-B--B+A++AA+B-, B -> +A-BB--B-A++A+B at 60 deg.",
            "Hexagonal pseudo-symmetric", ("primary_layout", "infill"), 1.5, "Order <= 3 & segment cap",
            gen_gosper_curve, variants=("flowsnake",),
        ),
        ConstructionSpec(
            "levy_c_curve", "Levy C Fractal Curve", "recursive_paths", "extended",
            "L-system F -> +F--F+ at 45 deg replicated radially around central hub.",
            "Cyclic C_n / Dihedral D_n", ("primary_layout", "motif"), 1.4, "Order <= 7 & segment cap",
            gen_levy_c_curve, variants=("radial_levy_c",),
        ),
        ConstructionSpec(
            "heighway_dragon", "Heighway Dragon Fold Curve", "recursive_paths", "extended",
            "Dragon fold X -> X+YF+, Y -> -FX-Y at 90 deg replicated 4-fold radially.",
            "Cyclic C_4", ("primary_layout", "infill"), 1.5, "Order <= 8 & segment cap",
            gen_heighway_dragon, variants=("dragon_4fold",),
        ),
        ConstructionSpec(
            "terdragon_curve", "Terdragon Fractal Curve", "recursive_paths", "extended",
            "Terdragon F -> F+F-F at 120 deg replicated radially around origin.",
            "Cyclic C_3 / C_6", ("primary_layout", "infill"), 1.4, "Order <= 5 & segment cap",
            gen_terdragon_curve, variants=("terdragon_radial",),
        ),
        ConstructionSpec(
            "cesaro_minkowski", "Cesaro & Minkowski Border", "recursive_paths", "extended",
            "Minkowski sausage F -> F+F-F-FF+F+F-F & Cesaro torn-polygon fractal borders.",
            "Dihedral D_4 / D_n", ("primary_layout", "border"), 1.4, "Order <= 3 & segment cap",
            gen_cesaro_minkowski, variants=("minkowski_sausage", "cesaro_fractal"),
        ),
        ConstructionSpec(
            "vicsek_htree_cross", "Vicsek, H-Tree & Greek Cross", "recursive_paths", "extended",
            "Recursive 5-cross Vicsek, binary H-tree, and Greek cross substitution lattices.",
            "Dihedral D_4", ("primary_layout", "infill", "recursive_child"), 1.3, "Depth <= 4 & min extent",
            gen_vicsek_htree_cross, variants=("vicsek", "htree", "greek_cross"),
        ),
    ]
    for s in specs:
        register_construction(s)
