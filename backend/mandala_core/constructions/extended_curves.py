"""Extended Parametric Curves constructions for Mandala Studio (9 families).

Implements:
- lissajous_curve: Reduced rational frequency ratio Lissajous figures
- fourier_epicycles: Multi-harmonic Fourier epicycle rosettes
- butterfly_curve: Temple Fay transcendental butterfly curve
- lemniscate: Bernoulli & Gerono lemniscates arranged radially
- cassini_ovals: Nested Cassini oval families
- cardioid_limacon: Cardioids & limacons replicated radially
- nephroid_deltoid_astroid: Nephroid, deltoid & astroid radial envelopes
- harmonograph: Damped 2D harmonograph trajectories
- rolling_circle_family: Rational rolling-circle trochoid families
"""

from __future__ import annotations

import cmath
import math
from typing import Any

import numpy as np
from shapely.affinity import rotate
from shapely.geometry import Point

from mandala_core.constructions.base import (
    ConstructionContext,
    ConstructionOutput,
    ConstructionSpec,
    register_construction,
    safe_union,
)
from mandala_core.primitives import adaptive_sample_parametric, ring_band, stroke_polyline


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


def _normalize_pts(pts: list[tuple[float, float]], target_r: float) -> list[tuple[float, float]]:
    max_r = max((math.hypot(x, y) for x, y in pts), default=1.0)
    if max_r < 1e-6:
        return pts
    s = target_r / max_r
    return [(x * s, y * s) for x, y in pts]


# ---------------------------------------------------------------------------
# 1. Lissajous Curve
# ---------------------------------------------------------------------------
def gen_lissajous_curve(ctx: ConstructionContext) -> ConstructionOutput:
    R = ctx.radius_mm * 0.92
    w = max(1.4, min(float(ctx.params.get("layout.ring_material_width_mm", 2.8)), R * 0.08))
    a_raw = max(1, min(13, int(ctx.params.get("motif.petal_count", 5))))
    b_raw = max(2, min(15, int(round(float(ctx.params.get("curvature.wave_frequency", 6.0)))) or 6))
    if a_raw == b_raw:
        b_raw += 1
    g = math.gcd(a_raw, b_raw)
    a_freq, b_freq = a_raw // g, b_raw // g
    rings = max(1, min(4, int(ctx.params.get("layout.ring_count", 2))))
    order = max(2, min(12, int(ctx.params.get("symmetry.order", 4))))
    variant = str(ctx.coefficients.get("variant", "radial_lissajous"))
    chord = ctx.chord_error_mm * (3.5 if ctx.draft else 1.8)
    qsegs = 14 if ctx.draft else 36

    delta_base = math.radians(float(ctx.params.get("symmetry.phase_deg", 45.0)))
    if float(ctx.params.get("variation.intensity", 0.0)) > 0.0:
        delta_base += ctx.rng.uniform(-0.35, 0.35) * float(ctx.params.get("variation.intensity", 0.0))

    amp_r = R * 0.95 / math.sqrt(2.0) if variant == "classic_lissajous" else R * 0.96
    parts: list[Any] = [ring_band(0.0, 0.0, R, w * 1.05, quad_segs=qsegs)]

    for r_i in range(rings):
        scale_f = 1.0 - 0.16 * r_i
        delta = delta_base + r_i * math.pi / 6.0

        def fn(t: float, sf: float = scale_f, d: float = delta) -> tuple[float, float]:
            return (
                amp_r * sf * math.sin(a_freq * t + d),
                amp_r * sf * math.sin(b_freq * t),
            )

        pts = adaptive_sample_parametric(
            fn, 0.0, 2.0 * math.pi,
            chord_error_mm=chord,
            min_segments=96 if ctx.draft else 220,
            max_segments=400 if ctx.draft else 1200,
        )
        pts = _normalize_pts(pts, R * 0.96 * scale_f)
        curve = stroke_polyline(pts, w * 0.9, closed=True, quad_segs=4)
        if variant == "radial_lissajous":
            reps = min(4, max(2, order // 2))
            for k in range(reps):
                parts.append(rotate(curve, k * 180.0 / reps, origin=(0.0, 0.0)))
        else:
            parts.append(curve)

    parts.append(ring_band(0.0, 0.0, R * 0.25, w * 0.85, quad_segs=qsegs))
    parts.extend(_radial_spokes(R * 0.25, R, max(4, min(8, order)), w * 0.85))
    return ConstructionOutput(solid=safe_union(parts), effective_depth=rings)


# ---------------------------------------------------------------------------
# 2. Fourier Epicycles
# ---------------------------------------------------------------------------
def gen_fourier_epicycles(ctx: ConstructionContext) -> ConstructionOutput:
    R = ctx.radius_mm * 0.92
    w = max(1.4, min(float(ctx.params.get("layout.ring_material_width_mm", 2.8)), R * 0.08))
    order = max(3, min(16, int(ctx.params.get("symmetry.order", 8))))
    harmonics = max(2, min(5, int(ctx.params.get("motif.internal_subdivisions", 3)) + 1))
    rings = max(1, min(4, int(ctx.params.get("layout.ring_count", 2))))
    intensity = float(ctx.params.get("variation.intensity", 0.0))
    chord = ctx.chord_error_mm * (3.5 if ctx.draft else 1.8)
    qsegs = 14 if ctx.draft else 36

    # Frequencies congruent to 1 (mod order) yield exact C_order rotational symmetry
    freqs = [1]
    for k in range(1, harmonics):
        freqs.append(1 + k * order if k % 2 == 1 else 1 - ((k + 1) // 2) * order)
    amps = [1.0 / (1.0 + 0.7 * idx) for idx in range(len(freqs))]
    phases = [0.0 for _ in freqs]
    if intensity > 0.0:
        for idx in range(1, len(freqs)):
            amps[idx] *= 1.0 + ctx.rng.uniform(-0.35, 0.35) * intensity
            phases[idx] += ctx.rng.uniform(-0.6, 0.6) * intensity

    parts: list[Any] = [ring_band(0.0, 0.0, R, w * 1.05, quad_segs=qsegs)]
    for r_i in range(rings):
        sf = 0.62 + 0.36 * (r_i + 1) / rings
        ph_shift = r_i * math.pi / order

        def fn(t: float, s: float = sf, ps: float = ph_shift) -> tuple[float, float]:
            z = 0j
            for f, a, ph in zip(freqs, amps, phases):
                z += a * cmath.rect(1.0, f * t + ph + ps)
            return (z.real * s, z.imag * s)

        pts = adaptive_sample_parametric(
            fn, 0.0, 2.0 * math.pi,
            chord_error_mm=chord,
            min_segments=110 if ctx.draft else 260,
            max_segments=450 if ctx.draft else 1400,
        )
        pts = _normalize_pts(pts, R * sf)
        parts.append(stroke_polyline(pts, w * 0.9, closed=True, quad_segs=4))

    core_r = max(R * 0.22, float(ctx.params.get("layout.central_opening_mm", 8.0)))
    parts.append(ring_band(0.0, 0.0, core_r, w * 0.9, quad_segs=qsegs))
    parts.extend(_radial_spokes(core_r, R, min(order, 12), w * 0.85))
    return ConstructionOutput(solid=safe_union(parts), effective_depth=harmonics)


# ---------------------------------------------------------------------------
# 3. Butterfly Curve (Temple Fay)
# ---------------------------------------------------------------------------
def gen_butterfly_curve(ctx: ConstructionContext) -> ConstructionOutput:
    R = ctx.radius_mm * 0.92
    w = max(1.4, min(float(ctx.params.get("layout.ring_material_width_mm", 2.6)), R * 0.08))
    order = max(1, min(6, int(ctx.params.get("symmetry.order", 4))))
    variant = str(ctx.coefficients.get("variant", "radial_butterflies"))
    turns = 2 if ctx.draft else min(6, max(2, int(ctx.params.get("recursion.max_depth", 3)) * 2))
    qsegs = 14 if ctx.draft else 36
    n_pts = (160 if ctx.draft else 360) * max(1, turns // 2)

    ts = np.linspace(0.0, turns * 2.0 * math.pi, n_pts, endpoint=True)
    raw_pts: list[tuple[float, float]] = []
    for t_val in ts:
        t = float(t_val)
        r = math.exp(math.cos(t)) - 2.0 * math.cos(4.0 * t) + (math.sin(t / 12.0) ** 5)
        raw_pts.append((r * math.sin(t), r * math.cos(t)))

    norm_pts = _normalize_pts(raw_pts, R * 0.96)
    base_curve = stroke_polyline(norm_pts, w * 0.85, closed=False, quad_segs=4)

    parts: list[Any] = [ring_band(0.0, 0.0, R, w * 1.05, quad_segs=qsegs)]
    if variant == "single_butterfly":
        parts.append(base_curve)
        parts.extend(_radial_spokes(0.0, R, 4, w * 0.85))
    else:
        reps = max(2, min(6, order))
        for k in range(reps):
            parts.append(rotate(base_curve, k * 360.0 / reps, origin=(0.0, 0.0)))
        parts.extend(_radial_spokes(0.0, R, reps, w * 0.85))

    parts.append(ring_band(0.0, 0.0, R * 0.24, w * 0.9, quad_segs=qsegs))
    return ConstructionOutput(solid=safe_union(parts), effective_depth=turns)


# ---------------------------------------------------------------------------
# 4. Lemniscate (Bernoulli & Gerono)
# ---------------------------------------------------------------------------
def gen_lemniscate(ctx: ConstructionContext) -> ConstructionOutput:
    R = ctx.radius_mm * 0.92
    w = max(1.4, min(float(ctx.params.get("layout.ring_material_width_mm", 2.8)), R * 0.08))
    order = max(2, min(16, int(ctx.params.get("symmetry.order", 6))))
    rings = max(1, min(4, int(ctx.params.get("layout.ring_count", 3))))
    variant = str(ctx.coefficients.get("variant", "bernoulli"))
    chord = ctx.chord_error_mm * (3.5 if ctx.draft else 1.8)
    qsegs = 14 if ctx.draft else 36

    parts: list[Any] = [ring_band(0.0, 0.0, R, w * 1.05, quad_segs=qsegs)]
    reps = max(2, order // 2 if order >= 4 and order % 2 == 0 else order)

    for r_i in range(rings):
        a = R * (0.45 + 0.52 * (r_i + 1) / rings)

        def fn(t: float, rad: float = a) -> tuple[float, float]:
            s = math.sin(t)
            c = math.cos(t)
            if variant == "gerono":
                return (rad * c, rad * s * c)
            denom = 1.0 + s * s
            return (rad * c / denom, rad * s * c / denom)

        pts = adaptive_sample_parametric(
            fn, 0.0, 2.0 * math.pi,
            chord_error_mm=chord,
            min_segments=80 if ctx.draft else 180,
            max_segments=320 if ctx.draft else 900,
        )
        loop = stroke_polyline(pts, w * 0.88, closed=True, quad_segs=4)
        for k in range(reps):
            parts.append(rotate(loop, k * 180.0 / reps, origin=(0.0, 0.0)))

    parts.append(ring_band(0.0, 0.0, R * 0.22, w * 0.95, quad_segs=qsegs))
    parts.extend(_radial_spokes(R * 0.22, R, min(12, reps * 2), w * 0.8))
    return ConstructionOutput(solid=safe_union(parts), effective_depth=rings)


# ---------------------------------------------------------------------------
# 5. Cassini Ovals
# ---------------------------------------------------------------------------
def gen_cassini_ovals(ctx: ConstructionContext) -> ConstructionOutput:
    R = ctx.radius_mm * 0.92
    w = max(1.4, min(float(ctx.params.get("layout.ring_material_width_mm", 2.6)), R * 0.08))
    rings = max(2, min(6, int(ctx.params.get("layout.ring_count", 4))))
    order = max(2, min(8, int(ctx.params.get("symmetry.order", 4))))
    qsegs = 14 if ctx.draft else 36
    n_th = 64 if ctx.draft else 140

    a = R * 0.52
    parts: list[Any] = [ring_band(0.0, 0.0, R, w * 1.05, quad_segs=qsegs)]
    reps = max(2, min(6, order // 2 if order >= 4 else order))

    ratios = np.linspace(0.75, 1.38, rings)
    for ratio in ratios:
        b = a * float(ratio)
        a2, b4, a4 = a * a, b ** 4, a ** 4
        if b >= a:
            # Single connected peanut/oval loop around origin
            pts = []
            for k in range(n_th):
                th = 2.0 * math.pi * k / n_th
                disc = max(0.0, b4 - a4 * (math.sin(2.0 * th) ** 2))
                r2 = a2 * math.cos(2.0 * th) + math.sqrt(disc)
                r = min(R * 0.98, math.sqrt(max(0.0, r2)))
                pts.append((r * math.cos(th), r * math.sin(th)))
            geom = stroke_polyline(pts, w * 0.82, closed=True, quad_segs=4)
        else:
            # Two disconnected loops around (+-a, 0): compute upper/lower branch of right lobe and mirror
            th_max = 0.5 * math.asin(min(1.0, (b * b) / a2)) * 0.999
            thetas = np.linspace(-th_max, th_max, max(16, n_th // 4))
            upper: list[tuple[float, float]] = []
            lower: list[tuple[float, float]] = []
            for th in thetas:
                disc = max(0.0, b4 - a4 * (math.sin(2.0 * float(th)) ** 2))
                r_plus = math.sqrt(max(0.0, a2 * math.cos(2.0 * float(th)) + math.sqrt(disc)))
                r_minus = math.sqrt(max(0.0, a2 * math.cos(2.0 * float(th)) - math.sqrt(disc)))
                upper.append((r_plus * math.cos(float(th)), r_plus * math.sin(float(th))))
                lower.append((r_minus * math.cos(float(th)), r_minus * math.sin(float(th))))
            right_pts = upper + lower[::-1]
            left_pts = [(-x, y) for x, y in right_pts]
            geom = safe_union([
                stroke_polyline(right_pts, w * 0.82, closed=True, quad_segs=4),
                stroke_polyline(left_pts, w * 0.82, closed=True, quad_segs=4),
            ])

        for k in range(reps):
            parts.append(rotate(geom, k * 180.0 / reps, origin=(0.0, 0.0)))

    parts.append(ring_band(0.0, 0.0, R * 0.25, w * 0.9, quad_segs=qsegs))
    parts.extend(_radial_spokes(0.0, R, max(4, reps * 2), w * 0.85))
    clip_disk = Point(0.0, 0.0).buffer(R + w * 0.55, quad_segs=qsegs)
    solid = safe_union(parts).intersection(clip_disk)
    solid = safe_union([solid, ring_band(0.0, 0.0, R, w * 1.05, quad_segs=qsegs)])
    return ConstructionOutput(solid=solid, effective_depth=rings)


# ---------------------------------------------------------------------------
# 6. Cardioid & Limacons
# ---------------------------------------------------------------------------
def gen_cardioid_limacon(ctx: ConstructionContext) -> ConstructionOutput:
    R = ctx.radius_mm * 0.92
    w = max(1.4, min(float(ctx.params.get("layout.ring_material_width_mm", 2.6)), R * 0.08))
    order = max(3, min(16, int(ctx.params.get("symmetry.order", 8))))
    rings = max(1, min(4, int(ctx.params.get("layout.ring_count", 3))))
    variant = str(ctx.coefficients.get("variant", "cardioid"))
    chord = ctx.chord_error_mm * (3.5 if ctx.draft else 1.8)
    qsegs = 14 if ctx.draft else 36

    b_ratio = 1.0 if variant == "cardioid" else (1.35 if variant == "looped_limacon" else 0.72)
    parts: list[Any] = [ring_band(0.0, 0.0, R, w * 1.05, quad_segs=qsegs)]

    for r_i in range(rings):
        scale_r = R * (0.46 + 0.50 * (r_i + 1) / rings) / (1.0 + b_ratio)

        def fn(t: float, sr: float = scale_r) -> tuple[float, float]:
            rad = sr * (1.0 + b_ratio * math.cos(t))
            return (rad * math.cos(t), rad * math.sin(t))

        pts = adaptive_sample_parametric(
            fn, 0.0, 2.0 * math.pi,
            chord_error_mm=chord,
            min_segments=64 if ctx.draft else 140,
            max_segments=260 if ctx.draft else 700,
        )
        curve = stroke_polyline(pts, w * 0.85, closed=True, quad_segs=4)
        for k in range(order):
            parts.append(rotate(curve, k * 360.0 / order, origin=(0.0, 0.0)))

    parts.append(ring_band(0.0, 0.0, R * 0.22, w * 0.9, quad_segs=qsegs))
    parts.extend(_radial_spokes(R * 0.22, R, min(order, 12), w * 0.8))
    return ConstructionOutput(solid=safe_union(parts), effective_depth=rings)


# ---------------------------------------------------------------------------
# 7. Nephroid, Deltoid & Astroid Radial Envelopes
# ---------------------------------------------------------------------------
def gen_nephroid_deltoid_astroid(ctx: ConstructionContext) -> ConstructionOutput:
    R = ctx.radius_mm * 0.92
    w = max(1.4, min(float(ctx.params.get("layout.ring_material_width_mm", 2.6)), R * 0.08))
    variant = str(ctx.coefficients.get("variant", "astroid_envelope"))
    rings = max(1, min(4, int(ctx.params.get("layout.ring_count", 3))))
    order = max(2, min(12, int(ctx.params.get("symmetry.order", 4))))
    qsegs = 14 if ctx.draft else 36
    n_pts = 72 if ctx.draft else 180

    parts: list[Any] = [ring_band(0.0, 0.0, R, w * 1.05, quad_segs=qsegs)]

    for r_i in range(rings):
        rad = R * (0.42 + 0.54 * (r_i + 1) / rings)
        ts = np.linspace(0.0, 2.0 * math.pi, n_pts, endpoint=False)
        if variant == "nephroid":
            a = rad / 4.0
            pts = [(a * (3.0 * math.cos(float(t)) - math.cos(3.0 * float(t))), a * (3.0 * math.sin(float(t)) - math.sin(3.0 * float(t)))) for t in ts]
        elif variant == "deltoid":
            a = rad / 3.0
            pts = [(a * (2.0 * math.cos(float(t)) + math.cos(2.0 * float(t))), a * (2.0 * math.sin(float(t)) - math.sin(2.0 * float(t)))) for t in ts]
        else:
            pts = [(rad * (math.cos(float(t)) ** 3), rad * (math.sin(float(t)) ** 3)) for t in ts]
        curve = stroke_polyline(pts, w * 0.88, closed=True, quad_segs=4)
        reps = 2 if variant == "nephroid" else (2 if variant == "deltoid" else min(4, max(2, order // 2)))
        for k in range(reps):
            parts.append(rotate(curve, k * (180.0 / reps if variant != "deltoid" else 60.0), origin=(0.0, 0.0)))

    # Tangent envelope / caustic chords
    n_chords = (16 if ctx.draft else 36)
    for k in range(n_chords):
        th = 2.0 * math.pi * k / n_chords
        if variant == "nephroid":
            p0 = (R * math.cos(th), R * math.sin(th))
            p1 = (R * math.cos(3.0 * th), R * math.sin(3.0 * th))
        elif variant == "deltoid":
            p0 = (R * math.cos(th), R * math.sin(th))
            p1 = (R * math.cos(-2.0 * th), R * math.sin(-2.0 * th))
        else:
            p0 = (R * math.cos(th), 0.0)
            p1 = (0.0, R * math.sin(th))
        parts.append(stroke_polyline([p0, p1], w * 0.58, quad_segs=3))

    parts.append(ring_band(0.0, 0.0, R * 0.22, w * 0.9, quad_segs=qsegs))
    parts.extend(_radial_spokes(R * 0.22, R, min(8, max(4, order)), w * 0.8))
    return ConstructionOutput(solid=safe_union(parts), effective_depth=rings)


# ---------------------------------------------------------------------------
# 8. Damped 2D Harmonograph
# ---------------------------------------------------------------------------
def gen_harmonograph(ctx: ConstructionContext) -> ConstructionOutput:
    R = ctx.radius_mm * 0.92
    w = max(1.4, min(float(ctx.params.get("layout.ring_material_width_mm", 2.4)), R * 0.08))
    f_base = max(2.0, min(8.0, float(ctx.params.get("curvature.wave_frequency", 3.0))))
    intensity = float(ctx.params.get("variation.intensity", 0.0))
    order = max(2, min(8, int(ctx.params.get("symmetry.order", 4))))
    qsegs = 14 if ctx.draft else 36

    t_max = 18.0 if ctx.draft else 34.0
    n_pts = 480 if ctx.draft else 1400
    f1 = round(f_base)
    f2 = f1 + 1.0
    detune = 0.015 + (ctx.rng.uniform(-0.01, 0.02) * intensity if intensity > 0.0 else 0.0)
    p1 = 0.0
    p2 = math.pi * 0.5
    p3 = math.pi * 0.25
    d = 0.045

    ts = np.linspace(0.0, t_max, n_pts)
    pts: list[tuple[float, float]] = []
    for tv in ts:
        t = float(tv)
        env = math.exp(-d * t)
        x = env * (0.55 * math.sin(f1 * t + p1) + 0.45 * math.sin((f2 + detune) * t + p2))
        y = env * (0.55 * math.sin((f1 + detune) * t + p2) + 0.45 * math.sin(f2 * t + p3))
        pts.append((x, y))

    pts = _normalize_pts(pts, R * 0.96)
    parts: list[Any] = [
        ring_band(0.0, 0.0, R, w * 1.05, quad_segs=qsegs),
        stroke_polyline(pts, w * 0.78, closed=False, quad_segs=3),
        ring_band(0.0, 0.0, R * 0.22, w * 0.9, quad_segs=qsegs),
    ]
    parts.extend(_radial_spokes(R * 0.22, R, min(8, max(4, order)), w * 0.82))
    return ConstructionOutput(solid=safe_union(parts), effective_depth=2)


# ---------------------------------------------------------------------------
# 9. Rational Rolling-Circle Trochoid Family
# ---------------------------------------------------------------------------
def gen_rolling_circle_family(ctx: ConstructionContext) -> ConstructionOutput:
    R = ctx.radius_mm * 0.92
    w = max(1.4, min(float(ctx.params.get("layout.ring_material_width_mm", 2.6)), R * 0.08))
    p_raw = max(3, min(18, int(ctx.params.get("motif.petal_count", 9))))
    q_raw = max(1, min(7, int(ctx.params.get("motif.internal_subdivisions", 4)) or 2))
    if p_raw == q_raw:
        q_raw = max(1, p_raw - 2)
    g = math.gcd(p_raw, q_raw)
    p, q = p_raw // g, q_raw // g
    rings = max(1, min(4, int(ctx.params.get("layout.ring_count", 3))))
    chord = ctx.chord_error_mm * (3.5 if ctx.draft else 1.8)
    qsegs = 14 if ctx.draft else 36

    parts: list[Any] = [ring_band(0.0, 0.0, R, w * 1.05, quad_segs=qsegs)]
    period = 2.0 * math.pi * q

    for r_i in range(rings):
        band_r = R * (0.40 + 0.55 * (r_i + 1) / rings)
        sign = 1.0 if r_i % 2 == 0 else -1.0
        big_r = band_r * 0.65
        small_r = big_r * (q / p)
        d = small_r * (0.65 + 0.15 * r_i)

        def fn(t: float, br: float = big_r, sr: float = small_r, dist: float = d, sgn: float = sign) -> tuple[float, float]:
            if sgn > 0:
                x = (br - sr) * math.cos(t) + dist * math.cos(((br - sr) / sr) * t)
                y = (br - sr) * math.sin(t) - dist * math.sin(((br - sr) / sr) * t)
            else:
                x = (br + sr) * math.cos(t) - dist * math.cos(((br + sr) / sr) * t)
                y = (br + sr) * math.sin(t) - dist * math.sin(((br + sr) / sr) * t)
            return (x, y)

        pts = adaptive_sample_parametric(
            fn, 0.0, period,
            chord_error_mm=chord,
            min_segments=min(360, 36 * q) if ctx.draft else min(720, 64 * q),
            max_segments=600 if ctx.draft else 1600,
        )
        pts = _normalize_pts(pts, band_r)
        parts.append(stroke_polyline(pts, w * 0.85, closed=True, quad_segs=4))

    parts.append(ring_band(0.0, 0.0, R * 0.25, w * 0.9, quad_segs=qsegs))
    parts.extend(_radial_spokes(R * 0.25, R, max(3, min(12, p)), w * 0.82))
    return ConstructionOutput(solid=safe_union(parts), effective_depth=rings)


def register_extended_curves() -> None:
    specs = [
        ConstructionSpec(
            "lissajous_curve", "Lissajous Harmonic Figure", "parametric_curves", "extended",
            "x(t) = A*sin(a*t + delta), y(t) = B*sin(b*t) over reduced rational period 2*pi.",
            "Dihedral D_2 / D_n", ("primary_layout", "motif", "inlay"), 1.2, "Reduced frequency ratio & chord error",
            gen_lissajous_curve, variants=("radial_lissajous", "classic_lissajous"),
        ),
        ConstructionSpec(
            "fourier_epicycles", "Fourier Epicycle Rosette", "parametric_curves", "extended",
            "z(t) = sum_k c_k * exp(i*(1 + k*N)*t + phi_k) producing exact N-fold symmetry.",
            "Cyclic C_n / Dihedral D_n", ("primary_layout", "motif"), 1.3, "Harmonic count & chord error",
            gen_fourier_epicycles, variants=("harmonic_rosette",),
        ),
        ConstructionSpec(
            "butterfly_curve", "Temple Fay Butterfly Curve", "parametric_curves", "extended",
            "r(t) = exp(cos t) - 2*cos(4t) + sin^5(t/12) scaled radially.",
            "Bilateral D_1 / Dihedral D_n", ("primary_layout", "motif"), 1.3, "Finite turn cap <= 6",
            gen_butterfly_curve, variants=("radial_butterflies", "single_butterfly"),
        ),
        ConstructionSpec(
            "lemniscate", "Bernoulli & Gerono Lemniscates", "parametric_curves", "extended",
            "Bernoulli x = a*cos(t)/(1+sin^2(t)), y = a*sin(t)*cos(t)/(1+sin^2(t)) & Gerono figure-8.",
            "Dihedral D_n", ("primary_layout", "motif", "inlay"), 1.1, "Ring count & chord error",
            gen_lemniscate, variants=("bernoulli", "gerono"),
        ),
        ConstructionSpec(
            "cassini_ovals", "Nested Cassini Ovals", "parametric_curves", "extended",
            "(x^2 + y^2)^2 - 2*a^2*(x^2 - y^2) + a^4 - b^4 = 0 across twin-loop, lemniscate & oval regimes.",
            "Dihedral D_2 / D_n", ("primary_layout", "motif"), 1.3, "Level-set family count",
            gen_cassini_ovals, variants=("cassini_family",),
        ),
        ConstructionSpec(
            "cardioid_limacon", "Cardioids & Limacons", "parametric_curves", "extended",
            "r(theta) = a*(1 + b*cos(theta)) replicated radially for cardioid (b=1) & looped/dimpled limacons.",
            "Dihedral D_n", ("primary_layout", "motif"), 1.2, "Ring count & order",
            gen_cardioid_limacon, variants=("cardioid", "looped_limacon", "dimpled_limacon"),
        ),
        ConstructionSpec(
            "nephroid_deltoid_astroid", "Nephroid, Deltoid & Astroid", "parametric_curves", "extended",
            "Caustic envelopes: astroid (cos^3 t, sin^3 t), deltoid (k=3) & nephroid (k=2) with tangent chords.",
            "Dihedral D_n", ("primary_layout", "motif", "border"), 1.3, "Envelope ring & chord count",
            gen_nephroid_deltoid_astroid, variants=("astroid_envelope", "deltoid", "nephroid"),
        ),
        ConstructionSpec(
            "harmonograph", "Damped 2D Harmonograph", "parametric_curves", "extended",
            "x(t), y(t) = sum_i A_i * sin(f_i*t + p_i) * exp(-d_i*t) over finite time window.",
            "Pseudo-symmetric / Bilateral", ("primary_layout", "inlay"), 1.4, "Finite damping duration T_max",
            gen_harmonograph, variants=("damped_rotary",),
        ),
        ConstructionSpec(
            "rolling_circle_family", "Rational Rolling-Circle Trochoids", "parametric_curves", "extended",
            "Alternating concentric epi/hypotrochoid bands over reduced period 2*pi*q.",
            "Dihedral D_p", ("primary_layout", "motif"), 1.3, "Reduced rational period 2*pi*q",
            gen_rolling_circle_family, variants=("alternating_trochoids",),
        ),
    ]
    for s in specs:
        register_construction(s)
