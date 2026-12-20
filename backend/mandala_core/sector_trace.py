"""Measure the repeating sectors of an uploaded design.

Used for designs none of the mathematical constructions can draw. Solid rings divide a design into zones, and
each zone has its own number of repeats: a 12-petal flower may sit inside a chain of 41 links. The repeats of a
zone (and both mirror halves, when it has a mirror line) are averaged, so noise and small flaws in one petal are
evened out by the others. Only one sector per zone is stored.
"""

from __future__ import annotations

import itertools
import math
from dataclasses import dataclass
from typing import Any

import numpy as np
import shapely
from scipy import ndimage, optimize
from shapely.geometry import MultiLineString, Point, Polygon

from mandala_core.constructions.extended_fields import _marching_squares_contours
from mandala_core.constructions.uploaded import MAX_ZONE_REPEATS, UNITS
from mandala_core.weave import trace_crossings

TRACE_PX = 1400
SAME = 0.88  # correlation at which two repeats count as the same motif
SAME_MIRRORED = 0.95
HAIRLINE = 0.0002  # overlap in radians where mirrored halves meet; more would show as a forked tip
EVENED = 0.35  # weakest repetition that still shows which regular design was meant
MAX_SECTOR_POINTS = 12_000
PANEL_ORDERS = {"square": (4, 2), "rectangle": (2,), "hexagon": (6, 3, 2), "octagon": (8, 4, 2)}


@dataclass(frozen=True)
class TracedSector:
    """A design reduced to one sector per zone, ready to store in a recipe."""

    data: dict[str, Any]
    orders: tuple[int, ...]  # repeats of each zone, from the centre outwards
    mirrored: bool
    evened: bool = False  # rebuilt from its most regular sector instead of copied as it is
    thickened: bool = False  # lines too thin to cut were made wider

    @property
    def order(self) -> int:
        return int(self.data["order"])


def _turn(img: np.ndarray, centre: tuple[float, float], angle: float, mirror: bool = False) -> np.ndarray:
    """Rotate (or mirror about the x axis, then rotate) an image around a centre given as (x, y)."""
    c, s = math.cos(angle), math.sin(angle)
    # Output (y, x) -> input (y, x)
    matrix = np.array([[c, -s], [s, c]])
    if mirror:
        matrix = np.array([[-1.0, 0.0], [0.0, 1.0]]) @ matrix
    at = np.array([centre[1], centre[0]])
    return ndimage.affine_transform(img, matrix, offset=at - matrix @ at, order=1)


def _alike(a: np.ndarray, b: np.ndarray, where: np.ndarray) -> float:
    u, v = a[where], b[where]
    u, v = u - u.mean(), v - v.mean()
    return float(u @ v / max(math.sqrt(float(u @ u) * float(v @ v)), 1e-9))


def _polar(img: np.ndarray, centre: tuple[float, float], inner: float, outer: float, rings: int = 72, steps: int = 1440, stretch: float = 1.0) -> np.ndarray:
    theta = np.linspace(0, 2 * np.pi, steps, endpoint=False)
    radius = np.linspace(inner, outer, rings)
    at = [centre[1] + stretch * radius[:, None] * np.sin(theta), centre[0] + radius[:, None] * np.cos(theta)]
    return ndimage.map_coordinates(img, at, order=1) * np.sqrt(radius)[:, None]


def _repeat_scores(img: np.ndarray, centre: tuple[float, float], inner: float, outer: float, rings: int = 72, steps: int = 1440, stretch: float = 1.0) -> dict[int, float]:
    """How well a zone maps onto itself when turned by 1/n of a full turn, for n = 2 to 72."""
    polar = _polar(img, centre, inner, outer, rings, steps, stretch)
    power = (np.abs(np.fft.rfft(polar - polar.mean(axis=1, keepdims=True), axis=1)) ** 2).sum(axis=0)[1:]
    total = float(power.sum())
    k = np.arange(1, len(power) + 1)
    return {n: float((power * np.cos(2 * np.pi * k / n)).sum()) / max(total, 1e-9) for n in range(2, 73)}


def _centre_of_rings(img: np.ndarray, start: tuple[float, float], reach: float) -> tuple[float, float, float] | None:
    """Centre and stretch at which the design's circles stay even all the way round, or None without clear circles."""

    def evenness(c: Any) -> float:
        rings = _polar(img, (c[0], c[1]), 0.05 * reach, 0.97 * reach, 240, 180, c[2])
        weight = np.linspace(0.05, 0.97, 240)
        rings = rings / np.sqrt(weight * reach)[:, None]
        means = rings.mean(axis=1)
        between = float((weight * (means - np.average(means, weights=weight)) ** 2).sum())
        return between / max(between + float((weight * rings.var(axis=1)).sum()), 1e-9)

    best = (*start, 1.0)
    for size in (0.03, 0.01, 0.003):
        steps = np.linspace(-size, size, 7) * reach
        best = max(((best[0] + dx, best[1] + dy, 1.0) for dx in steps for dy in steps), key=evenness)
    size = 0.002 * reach
    simplex = [best, (best[0] + size, best[1], 1.0), (best[0], best[1] + size, 1.0), (best[0], best[1], 1.005)]
    found = optimize.minimize(
        lambda c: -evenness(c) + 50 * max(0.0, abs(c[2] - 1.0) - 0.05),
        best,
        method="Nelder-Mead",
        options={"initial_simplex": simplex, "xatol": 1e-3, "fatol": 1e-5, "maxiter": 120},
    )
    x, y, stretch = (float(v) for v in found.x)
    if evenness((x, y, stretch)) < 0.12:
        return None
    return x, y, stretch if abs(stretch - 1.0) >= 0.003 else 1.0


def _centre_of_symmetry(img: np.ndarray, reach: float) -> tuple[tuple[float, float], float, int, float]:
    """Where and how the design repeats best: (centre, stretch, repeats, score).

    `stretch` is the height the picture gives to a true circle of width 1. Photos are often a little off.
    """
    h, w = img.shape
    middle = ((w - 1) / 2, (h - 1) / 2)

    def score(c: Any) -> float:
        """Average over four bands of rings, because each band may repeat a different number of times."""
        polar = _polar(img, (c[0], c[1]), 0.12 * reach, 0.9 * reach, 28, 360, c[2])
        power = np.abs(np.fft.rfft(polar - polar.mean(axis=1, keepdims=True), axis=1)) ** 2
        bands = power.reshape(4, 7, -1).sum(axis=1)[:, 1:]
        return float((bands @ turns).max(axis=1).sum() / max(float(bands.sum()), 1e-9))

    k = np.arange(1, 181)
    turns = np.cos(2 * np.pi * k[:, None] / np.arange(3, 49))
    start = (*middle, 1.0)
    if score(start) < 0.8:
        steps = np.linspace(-0.06, 0.06, 7) * reach
        start = max(((middle[0] + dx, middle[1] + dy, 1.0) for dx in steps for dy in steps), key=score)
    size = 0.01 * reach
    simplex = [start, (start[0] + size, start[1], 1.0), (start[0], start[1] + size, 1.0), (start[0], start[1], 1.015)]
    found = optimize.minimize(
        lambda c: -score(c) + 50 * max(0.0, abs(c[2] - 1.0) - 0.05),
        start,
        method="Nelder-Mead",
        options={"initial_simplex": simplex, "xatol": 1e-3, "fatol": 1e-4, "maxiter": 120},
    )
    centre, stretch = (float(found.x[0]), float(found.x[1])), float(found.x[2])
    if abs(stretch - 1.0) < 0.003 or score(found.x) < score((*centre, 1.0)) + 0.01:
        stretch = 1.0
    whole = _repeat_scores(img, centre, 0.12 * reach, 0.9 * reach, stretch=stretch)
    best = max(whole[n] for n in range(3, 37))
    return centre, stretch, max(n for n in range(3, 37) if whole[n] >= best - 0.03), best


def _zone_borders(img: np.ndarray, centre: tuple[float, float], reach: float) -> list[float]:
    """Radii of solid rings that separate independent zones, as pixels."""
    radius = np.linspace(0.25, 0.94, 600) * reach
    theta = np.linspace(0, 2 * np.pi, 1440, endpoint=False)
    rings = ndimage.map_coordinates(img, [centre[1] + radius[:, None] * np.sin(theta), centre[0] + radius[:, None] * np.cos(theta)], order=1)
    solid = (rings > 0.5).mean(axis=1) > 0.985
    labels, count = ndimage.label(solid)
    borders: list[float] = []
    for i in range(1, count + 1):
        middle = float(radius[labels == i].mean())
        if middle - (borders[-1] if borders else 0.0) > 0.1 * reach:
            borders.append(middle)
    return borders


def _zone_repeats(img: np.ndarray, where: np.ndarray, centre: tuple[float, float], inner: float, outer: float, allowed: tuple[int, ...] | None) -> int:
    """Largest repeat count that maps a whole zone onto itself, or 1."""
    scores = _repeat_scores(img, centre, max(inner, 2.0), outer)
    likely = [n for n, v in scores.items() if v > SAME - 0.2 and (allowed is None or n in allowed)]
    found = {n: _alike(img, _turn(img, centre, 2 * math.pi / n), where) for n in likely}
    if not found or max(found.values()) < SAME:
        return 1
    top = max(found, key=lambda n: found[n])
    # A true 12 also repeats 6, 4, 3 and 2 times, and those can score a little higher because errors add up
    # with every step. Multiples of the best count get that leeway; a neighbour such as 42 for 41 does not.
    return max(n for n, v in found.items() if v >= SAME - 0.05 and (n % top == 0 or v >= found[top] - 0.01))


def _ring_repeats(rings: np.ndarray) -> int:
    """Repeats of a narrow band, given as rings of equal steps, or 1.

    A band that repeats n times has waves at multiples of n only. Unlike a comparison of neighbours, this tells 54
    from 55 repeats.
    """
    power = (np.abs(np.fft.rfft(rings - rings.mean(axis=1, keepdims=True), axis=1)) ** 2).sum(axis=0)
    total = max(float(power[1:].sum()), 1e-9)
    share = {n: float(power[n::n].sum()) / total for n in range(2, MAX_ZONE_REPEATS + 1)}
    best = max(share.values())
    return max(n for n, v in share.items() if v > 0.9 * best) if best > 0.7 else 1


def _explained(img: np.ndarray, centre: tuple[float, float], reach: float, zones: list[tuple[float, float, int]]) -> float:
    """Share of the pattern that the repeats of these zones can draw, 0..1."""
    radius = np.linspace(0.03, 0.97, 600) * reach
    polar = _polar(img, centre, float(radius[0]), float(radius[-1]), 600, 2880)
    power = np.abs(np.fft.rfft(polar - polar.mean(axis=1, keepdims=True), axis=1)) ** 2
    drawn = sum(float(power[(radius >= inner) & (radius < outer)][:, n::n].sum()) for inner, outer, n in zones if n > 1)
    return drawn / max(float(power[:, 1:].sum()), 1e-9)


def _ring_zones(img: np.ndarray, centre: tuple[float, float], reach: float) -> list[tuple[float, float, int]]:
    """Divide a round design at every plain ring, solid or empty."""
    radius = np.linspace(0.03, 0.995, 900) * reach
    rings = _polar(img, centre, float(radius[0]), float(radius[-1]), 900, 2880) / np.sqrt(radius)[:, None]
    solid = (rings > 0.5).mean(axis=1)
    labels, count = ndimage.label((solid > 0.93) | (solid < 0.01))
    edges = [float(radius[labels == i].mean()) for i in range(1, count + 1)]
    limits = [0.0, *(e for e in edges if 0.04 * reach < e < 0.985 * reach), 4.0 * reach]
    varying = rings.var(axis=1) * radius
    zones: list[tuple[float, float, int]] = []
    for inner, outer in itertools.pairwise(limits):
        band = (radius >= inner) & (radius < outer)
        weight = float(varying[band].sum())
        order = _ring_repeats(rings[band] * np.sqrt(radius[band])[:, None]) if weight > 0.0 else 1
        if order <= 4 and weight < 0.002 * float(varying.sum()):
            order = zones[-1][2] if zones else 0  # a plain ring; the pixel grid alone makes it look fourfold
        elif zones and not any(n for _, _, n in zones):
            zones = [(a, b, order) for a, b, _ in zones]
        zones.append((inner, outer, order))
    return [(a, b, n or 1) for a, b, n in zones]


def _thickened(material: np.ndarray, width_px: float) -> np.ndarray:
    """Bring hairlines, clearly thinner than `width_px`, to that width; everything else stays as it is."""
    solid = material > 0.5
    size = math.ceil(width_px / 2) + 1
    disc = np.hypot(*np.mgrid[-size : size + 1, -size : size + 1]) <= width_px / 2
    bold = ndimage.binary_opening(solid, disc)
    thin, count = ndimage.label(solid & ~bold, np.ones((3, 3)))
    if not count:
        return material
    index = np.arange(1, count + 1)
    inside = ndimage.distance_transform_edt(solid)
    widths = np.maximum(2.0 * ndimage.maximum(inside, thin, index) - 0.8, 1.0)
    areas = np.bincount(thin.ravel(), minlength=count + 1)[1:]
    # Short leftovers are the sharp corners of bold shapes, not lines
    lines = (areas > 2.0 * width_px * widths) & (widths < 0.7 * width_px)
    grown = np.zeros(material.shape, dtype=np.float32)
    for width in np.unique(np.round(widths[lines])):
        away = ndimage.distance_transform_edt(~np.isin(thin, index[lines & (np.round(widths) == width)]))
        grown = np.maximum(grown, np.clip((width_px - width) / 2 + 0.5 - away + 0.5, 0.0, 1.0))
    return np.maximum(material, grown)


def _mirror_angle(img: np.ndarray, centre: tuple[float, float], reach: float) -> float:
    """Angle of the best mirror line through the centre."""
    n = 1440
    theta = np.linspace(0, 2 * np.pi, n, endpoint=False)
    radius = np.linspace(0.08, 0.97, 90) * reach
    polar = ndimage.map_coordinates(
        ndimage.gaussian_filter(img, 2.0),
        [centre[1] + radius[:, None] * np.sin(theta), centre[0] + radius[:, None] * np.cos(theta)],
        order=1,
    )
    polar = (polar - polar.mean(axis=1, keepdims=True)) * np.sqrt(radius)[:, None]
    spectrum = np.fft.rfft(polar, axis=1)
    corr = np.fft.irfft((spectrum * spectrum).sum(axis=0), n)  # polar(theta) against polar(-theta)
    return math.pi * int(np.argmax(corr)) / n


def _rings_to_area(img: np.ndarray) -> Any:
    padded = np.pad(img, 2)
    ys, xs = (np.arange(n, dtype=np.float64) - 2 for n in padded.shape)
    rings = [pts for pts, closed in _marching_squares_contours(padded, xs, ys, [0.5], max_contours=20_000) if closed and len(pts) > 3]
    if not rings:
        return Polygon()
    faces = shapely.get_parts(shapely.polygonize([shapely.node(MultiLineString([[*r, r[0]] if r[0] != r[-1] else r for r in rings]))]))
    # Look up in the picture which faces are material. Counting rings would turn everything inside a damaged one around.
    inner = shapely.get_coordinates(shapely.point_on_surface(faces))
    return shapely.union_all(faces[ndimage.map_coordinates(img, [inner[:, 1], inner[:, 0]], order=1, mode="nearest") > 0.5])


def _averaged(img: np.ndarray, centre: tuple[float, float], order: int, outer: float = math.inf) -> np.ndarray:
    """Mean of all repeats. Beyond the radius `outer`, the result is empty."""
    left, top = (max(0, math.floor(c - outer - 4)) if math.isfinite(outer) else 0 for c in centre)
    if left or top:
        result = np.zeros_like(img)
        window = np.s_[top : math.ceil(centre[1] + outer + 5), left : math.ceil(centre[0] + outer + 5)]
        result[window] = _averaged(img[window], (centre[0] - left, centre[1] - top), order)
        return result
    total, weight = np.zeros_like(img), np.zeros_like(img)
    ones = np.ones_like(img)
    for k in sorted({round(i * order / min(order, 16)) % order for i in range(min(order, 16))}):
        angle = 2 * math.pi * k / order
        total += _turn(img, centre, angle) if k else img
        weight += _turn(ones, centre, angle) if k else ones
    return total / np.maximum(weight, 1e-6)


def _wedge(start: float, span: float, overlap: float = 0.004) -> Polygon:
    """Pie slice reaching slightly past both edges, so that neighbouring copies join without a gap."""
    arc = np.linspace(start - overlap, start + span + overlap, 64)
    return Polygon([(0.0, 0.0), *(4 * np.column_stack([np.cos(arc), np.sin(arc)]))])


def _stored_polygons(area: Any, half: float) -> list[list[list[int]]]:
    """Simplify a sector and write it in recipe units; specks too small to cut are dropped."""
    tolerance = 0.12 / half
    while True:
        thin = area.simplify(tolerance)
        if shapely.get_num_coordinates(thin) <= MAX_SECTOR_POINTS or tolerance > 8 / half:
            break
        tolerance *= 1.5
    smallest = (1.5 / half) ** 2
    polygons = []
    for part in shapely.get_parts(thin):
        if part.geom_type != "Polygon" or part.area < smallest:
            continue
        rings = [part.exterior, *(r for r in part.interiors if Polygon(r).area > smallest)]
        polygons.append([np.rint(np.asarray(r.coords)[:-1] * UNITS).astype(int).ravel().tolist() for r in rings])
    return polygons


def trace_sector(
    material: np.ndarray,
    envelope: np.ndarray,
    shape: str,
    rib: float,
    frame: float,
    has_frame: bool,
    source_px: float = 1.0,
    even_out: bool = False,
    crossings: np.ndarray | None = None,
    thinnest: float = 0.0,
) -> TracedSector | None:
    """Return the repeating sectors of a straightened design.

    `material` holds fractions 0..1 over the panel's bounding box. `rib` and `frame` are widths as fractions of
    half the panel width. The outer half of a solid frame is left out, so the frame controls stay useful.

    `source_px` is the size of one pixel of the original picture; edges are smoothed to what it could show.

    `crossings` marks the lines that show which band passes over the other, on the same grid as `material`.

    Lines clearly thinner than `thinnest`, a fraction of half the panel width, are brought to that width.

    With `even_out`, an irregular design is rebuilt from its most regular sector; returns None when the design
    repeats exactly already or does not repeat at all.
    """
    h, w = material.shape
    half, reach = w / 2, min(h, w) / 2
    smooth = min(max(0.9, 0.55 * source_px), 5.0)
    thickened = False
    if thinnest > 0.0:
        wider = _thickened(material, thinnest * half)
        thickened = float(wider.sum()) > 1.01 * float(material.sum())
        material = wider
    soft = ndimage.gaussian_filter(material, 2.0)
    centre, stretch, guess, likeness = _centre_of_symmetry(ndimage.gaussian_filter(material, 4.0), reach)
    original = material
    if stretch != 1.0 and shape == "circle":
        scale = np.array([stretch, 1.0])
        at = np.array([centre[1], centre[0]])
        material = ndimage.affine_transform(material, scale, offset=at - scale * at, order=1)
        if crossings is not None:
            crossings = ndimage.affine_transform(crossings, scale, offset=at - scale * at, order=1)
        soft = ndimage.gaussian_filter(material, 2.0)
    inside = ndimage.binary_erosion(envelope, iterations=3)
    ys, xs = np.indices(material.shape)
    away = np.hypot(xs - centre[0], ys - centre[1])
    limits = [0.0, *_zone_borders(material, centre, reach), 4.0 * half]
    outline = _rings_to_area(envelope.astype(np.float64))
    kept = outline.buffer(-0.5 * frame * half, join_style="mitre") if has_frame else None

    zones: list[tuple[float, float, int]] = []
    for i, (inner, outer) in enumerate(itertools.pairwise(limits)):
        last = i == len(limits) - 2
        where = inside & (away >= inner) & (away < outer)
        allowed = PANEL_ORDERS.get(shape) if last else None
        zones.append((inner, outer, _zone_repeats(soft, where, centre, inner, 0.97 * reach if last else outer, allowed)))
    known = _explained(soft, centre, reach, zones)
    if known < 0.995 and shape == "circle" and crossings is None:
        # Many narrow rings, each with its own number of repeats. Their circles show the centre better than the repeats do.
        rings = _centre_of_rings(ndimage.gaussian_filter(original, 2.0), ((w - 1) / 2, (h - 1) / 2), reach)
        if rings is not None:
            scale, at = np.array([rings[2], 1.0]), np.array([rings[1], rings[0]])
            turned = original if rings[2] == 1.0 else ndimage.affine_transform(original, scale, offset=at - scale * at, order=1)
            divided = _ring_zones(ndimage.gaussian_filter(turned, 1.0), rings[:2], reach)
            if _explained(ndimage.gaussian_filter(turned, 2.0), rings[:2], reach, divided) > max(0.6, known + min(0.02, 0.3 * (1.0 - known))):
                zones, centre, material = divided, rings[:2], turned
                away = np.hypot(xs - centre[0], ys - centre[1])
    if all(n == 1 for _, _, n in zones):
        if even_out and likeness >= EVENED and shape == "circle":
            return _evened_sector(material, centre, guess, rib, frame, kept, h / w, smooth)
        material, centre = original, ((w - 1) / 2, (h - 1) / 2)
        zones = [(0.0, 4.0 * half, 1)]
    if even_out:
        return None
    # Neighbouring zones that repeat alike belong together
    merged = [zones[0]]
    for inner, outer, n in zones[1:]:
        if n == merged[-1][2]:
            merged[-1] = (merged[-1][0], outer, n)
        else:
            merged.append((inner, outer, n))

    mirrored = True
    stored: list[dict[str, Any]] = []
    for inner, outer, order in merged:
        where = inside & (away >= inner) & (away < outer)
        mean = _averaged(material, centre, order, outer)
        axis = _mirror_angle(np.where(where, mean, 0.0), centre, reach)
        flipped = _turn(mean, centre, -2 * axis, mirror=True)
        if _alike(ndimage.gaussian_filter(mean, 2), ndimage.gaussian_filter(flipped, 2), where) > SAME_MIRRORED:
            mean = np.where(_turn(np.ones_like(mean), centre, -2 * axis, mirror=True) > 0.99, (mean + flipped) / 2, mean)
        else:
            mirrored = False
        # Averaged repeats are already smoother than a single one
        area = _rings_to_area(ndimage.gaussian_filter(mean, smooth if order < 3 else max(0.9, 0.6 * smooth)))
        if kept is not None:
            area = area.intersection(kept)
        if inner > 0 or outer < 2 * half:
            middle = Point(*centre)
            area = area.intersection(middle.buffer(outer + 0.5, quad_segs=90).difference(middle.buffer(max(inner - 0.5, 0.0), quad_segs=90)))
        area = shapely.transform(area, lambda xy: (xy - centre) / half)
        start = 0.0
        if order > 1:
            # Cut where the line from the inner to the outer edge of the zone crosses the least material
            angles = np.linspace(0, 2 * math.pi / order, 180, endpoint=False)
            radius = np.linspace(max(inner, 0.05 * reach), min(outer, 0.97 * reach), 300)
            rays = ndimage.map_coordinates(mean, [centre[1] + radius * np.sin(angles[:, None]), centre[0] + radius * np.cos(angles[:, None])], order=1)
            start = float(angles[int(np.argmin(rays.mean(axis=1)))])
            area = area.intersection(_wedge(start, 2 * math.pi / order))
        polygons = _stored_polygons(area, half)
        if polygons:
            stored.append({"order": order, "start": round(start, 6), "to": round(min(outer / half, 4.0), 5), "polygons": polygons})
    if not stored:
        return None
    # The zone that covers most of the panel gives the repeat count shown in the studio
    main = max(merged, key=lambda z: (z[2] <= 72, min(z[1], reach) ** 2 - z[0] ** 2))[2]
    data = {"order": main, "aspect": round(h / w, 5), "rib": round(rib, 6), "zones": stored}
    if has_frame:
        data["frame"] = round(frame, 6)
    if crossings is not None and (weave := _stored_crossings(crossings, centre, main, half)):
        data["weave"] = weave
    return TracedSector(
        data=data,
        orders=tuple(z["order"] for z in stored),
        mirrored=mirrored,
        thickened=thickened,
    )


def _stored_crossings(crossings: np.ndarray, centre: tuple[float, float], order: int, half: float) -> dict[str, Any] | None:
    """Crossing lines of one repeat. Over and under may repeat less often than the shapes do."""
    soft = ndimage.gaussian_filter(crossings, 4.0)
    everywhere = np.ones(soft.shape, dtype=bool)
    repeats = max((n for n in range(1, order + 1) if order % n == 0 and (n == 1 or _alike(soft, _turn(soft, centre, 2 * math.pi / n), everywhere) > 0.6)))
    found = [(ends - centre) / half for ends in trace_crossings(_averaged(crossings, centre, repeats))]
    if not found:
        return None
    # Start the repeat in the widest gap between lines, so none of them sits on its edge
    span = 2 * math.pi / repeats
    angles = np.array([math.atan2(*points.mean(axis=0)[::-1]) for points in found])
    within = np.sort(angles % span)
    gaps = np.diff(np.append(within, within[0] + span))
    start = float(within[int(np.argmax(gaps))] + gaps.max() / 2)
    lines = [
        np.rint(points * UNITS).astype(int).ravel().tolist()
        for points, angle in zip(found, angles, strict=True)
        if (angle - start) % (2 * math.pi) < span
    ]
    return {"order": repeats, "lines": lines} if lines else None


def _evened_sector(material: np.ndarray, centre: tuple[float, float], order: int, rib: float, frame: float, kept: Any, aspect: float, smooth: float) -> TracedSector | None:
    """Rebuild an uneven design from the petal that looks most like its own mirror image and its neighbours."""
    half, reach = material.shape[1] / 2, min(material.shape) / 2
    span = 2 * math.pi / order
    per_sector = 120
    polar = _polar(ndimage.gaussian_filter(material, 3.0), centre, 0.1 * reach, 0.98 * reach, 80, order * per_sector)
    typical = polar.reshape(80, order, per_sector).mean(axis=1)
    # Petal axis: the line around which the average sector mirrors best
    shifts = [float((typical * np.roll(typical[:, ::-1], s, axis=1)).sum()) for s in range(per_sector)]
    axis = (int(np.argmax(shifts)) - 1) / 2 * span / per_sector
    tips = [int(np.flatnonzero(typical[:, int(a / span * per_sector) % per_sector] > 0.3 * typical.max()).max(initial=0)) for a in (axis, axis + span / 2)]
    if tips[1] > tips[0]:
        axis += span / 2  # of the two mirror lines, use the one through the petal, not the gap

    best: tuple[float, float] | None = None
    for k in range(order):
        first = round((axis + k * span - span / 2) / span * per_sector)
        sector = np.take(polar, np.arange(first, first + per_sector), axis=1, mode="wrap")
        pair = np.stack([sector, sector[:, ::-1]])
        likeness = float(np.corrcoef(pair.reshape(2, -1))[0, 1]) + float(np.corrcoef(sector.ravel(), np.roll(typical, -first, axis=1).ravel())[0, 1])
        if best is None or likeness > best[0]:
            best = (likeness, axis + k * span)
    if best is None:
        return None
    middle = best[1]
    area = _rings_to_area(ndimage.gaussian_filter(material, smooth))
    if kept is not None:
        area = area.intersection(kept)
    area = shapely.transform(area, lambda xy: (xy - centre) / half)
    # One half of the petal, reflected, meets the next petal exactly
    c, d = math.cos(2 * middle), math.sin(2 * middle)
    halves = []
    for start in (middle, middle - span / 2):
        half_petal = area.intersection(_wedge(start, span / 2, HAIRLINE))
        mirror = shapely.transform(half_petal, lambda xy: np.column_stack([c * xy[:, 0] + d * xy[:, 1], d * xy[:, 0] - c * xy[:, 1]]))
        halves.append(shapely.union_all([half_petal, mirror]))
    # Use the half that leaves fewer loose parts
    area = min(halves, key=lambda g: len(shapely.get_parts(g)))
    polygons = _stored_polygons(area, half)
    if not polygons:
        return None
    # Petals differ in length; let the tip of the chosen one reach the frame
    tip = max(float(np.hypot(*np.reshape(p[0], (-1, 2)).T).max()) for p in polygons) / UNITS
    grow = min(max((1.0 - 0.4 * max(frame, 0.0)) / tip, 0.9), 1.12)
    scaled = [[[round(v * grow) for v in ring] for ring in p] for p in polygons]
    zone = {"order": order, "start": round(middle - span / 2, 6), "polygons": scaled}
    return TracedSector(
        data={"order": order, "aspect": round(aspect, 5), "rib": round(rib * grow, 6), "evened": True, "zones": [zone]}, orders=(order,), mirrored=True, evened=True
    )
