"""Change how the repeats of a pattern relate to each other: mirrored or not, and every second one turned.

Both settings need to know how often a pattern really repeats, which is not always the number set by the user: some
patterns have a fixed symmetry. So the drawing itself is measured. Turning and curving move the centre lines of the
ribs, like the ring layout does, so joined ribs stay joined and keep their width. The edge of the pattern never moves.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any

import numpy as np
import shapely
from scipy.ndimage import gaussian_filter1d
from shapely.affinity import rotate, scale
from shapely.geometry import MultiLineString, Point, Polygon

from mandala_core.constructions.base import safe_union
from mandala_core.ring_layout import RingLayout

ANGLES = 1440
RADII = 28
ALIKE = 0.93  # correlation from which two turned or mirrored drawings count as the same
MOST_REPEATS = 72
CURVE_DEG = 18.0  # how far the middle of a repeat leans to one side when it must not be mirrored
STILL_IN_ORDER = 2.8  # a turn times the repeats, in radians, up to which neighbouring repeats do not fold over


@dataclass(frozen=True)
class Repeats:
    """What was measured around the centre of a drawing."""

    order: int  # 1 when nothing repeats
    axis: float  # angle of the best mirror line in radians
    mirrored: bool


def find_repeats(solid: Any, radius_mm: float) -> Repeats:
    """Measure how often a drawing repeats and where it can be mirrored, on circles around its centre."""
    theta = np.arange(ANGLES) * 2 * math.pi / ANGLES
    radius = np.linspace(0.1, 0.97, RADII)[:, None] * radius_mm
    shapely.prepare(solid)
    rings = shapely.contains_xy(solid, radius * np.cos(theta), radius * np.sin(theta)).astype(float)
    rings = gaussian_filter1d(rings, 3.0, axis=1, mode="wrap")  # thin ribs may be off by a fraction of a degree
    rings = (rings - rings.mean(axis=1, keepdims=True)) * np.sqrt(radius)
    waves = np.fft.rfft(rings, axis=1)
    total = float((rings**2).sum())
    if total < 1e-6 * ANGLES * radius_mm:
        return Repeats(1, 0.0, True)  # only circles
    turned = np.fft.irfft((np.abs(waves) ** 2).sum(axis=0), ANGLES) / total
    flipped = np.fft.irfft((waves**2).sum(axis=0), ANGLES) / total

    def after(share: float) -> float:
        return float(turned[round(ANGLES * share) % ANGLES])

    # A small turn changes little in any drawing, so a real repeat must also be better than half of it
    order = next((n for n in range(MOST_REPEATS, 1, -1) if after(1 / n) > ALIKE and after(1 / n) > after(0.5 / n) + 0.02), 1)
    best = float(flipped.max())
    lines = np.flatnonzero(flipped > best - 0.01) * math.pi / ANGLES  # the first one counts, near the first repeat
    return Repeats(order, float(lines[0]), best > ALIKE)


class SectorWarp:
    """Moves points around the centre, after the ring layout if there is one."""

    def __init__(self, rings: RingLayout | None, radius_mm: float, repeats: Repeats, turn_deg: float, curved: bool) -> None:
        self.rings, self.radius_mm, self.repeats = rings, radius_mm, repeats
        self.limit_deg = math.degrees(STILL_IN_ORDER / repeats.order) if repeats.order > 1 else 0.0
        self.turn = math.radians(max(-self.limit_deg, min(self.limit_deg, turn_deg)))
        self.curve = math.radians(CURVE_DEG) if curved else 0.0

    def look_at(self, pattern: Any) -> None:
        if self.rings is not None:
            self.rings.look_at(pattern)

    def _every_second(self, angle: np.ndarray) -> np.ndarray:
        """1 in the middle of every second repeat, 0 in the middle of the others. An odd number leaves two neighbours at 0."""
        n = self.repeats.order
        place = ((angle - self.repeats.axis) * n / (2 * math.pi)) % n
        first = np.floor(place).astype(int) % n
        ahead = (1.0 - np.cos(math.pi * (place - np.floor(place)))) / 2.0
        return (first % 2) * (1.0 - ahead) + ((first + 1) % n % 2) * ahead

    def _move(self, xy: np.ndarray) -> np.ndarray:
        r, angle = np.hypot(xy[:, 0], xy[:, 1]), np.arctan2(xy[:, 1], xy[:, 0])
        out = np.clip(r / self.radius_mm, 0.0, 1.0)
        moved = angle + self.curve * np.sin(math.pi * out) ** 2  # fades out gently, for the fine ornaments near the edge
        if self.turn:
            fade = np.clip((1.0 - out) / 0.4, 0.0, 1.0)  # full turn up to 60% of the way to the edge
            moved = moved + self.turn * fade * fade * (3.0 - 2.0 * fade) * self._every_second(angle)
        return np.column_stack([r * np.cos(moved), r * np.sin(moved)])

    def apply(self, geom: Any, draft: bool) -> Any:
        if self.rings is not None:
            geom = self.rings.apply(geom, draft)
        return geom if geom.is_empty else shapely.transform(shapely.segmentize(geom, 3.0 if draft else 1.2), self._move)


def _wedge(start: float, width: float, reach: float) -> Polygon:
    steps = max(2, math.ceil(width / 0.2))
    arc = [(reach * math.cos(start + width * i / steps), reach * math.sin(start + width * i / steps)) for i in range(steps + 1)]
    return Polygon([(0.0, 0.0), *arc])


def mirror_repeats(solid: Any, lines: Sequence[Any], repeats: Repeats, each: bool, radius_mm: float) -> tuple[Any, list[Any]]:
    """Build the drawing from one wedge and its mirror images. Whatever meets a mirror line meets its own image there.

    With `each`, every repeat is mirrored in itself. Otherwise neighbouring repeats are mirror images of each other; with an
    odd number, or without repeats, the two halves of the panel are.
    """
    n = repeats.order
    if each and n > 1:
        start, width = repeats.axis, math.pi / n
    elif n % 2 == 0:
        start, width = repeats.axis + math.pi / n, 2 * math.pi / n
    else:
        start, width = repeats.axis, math.pi
    copies = round(2 * math.pi / width)
    minx, miny, maxx, maxy = solid.bounds
    wedge = _wedge(start, width, 2.0 * math.hypot(max(-minx, maxx), max(-miny, maxy)))

    def whole(geom: Any, seam_mm: float) -> list[Any]:
        piece = geom.intersection(wedge.buffer(seam_mm, join_style="mitre") if seam_mm else wedge)
        about = math.degrees(start)
        image = rotate(scale(rotate(piece, -about, origin=(0, 0)), yfact=-1.0, origin=(0, 0)), about, origin=(0, 0))
        step = math.degrees(width)
        return [rotate(image if k % 2 else piece, (k + k % 2) * step, origin=(0, 0)) for k in range(copies)]

    inside = Point(0.0, 0.0).buffer(radius_mm, quad_segs=90)
    beyond = solid.difference(inside)  # the corners of a panel keep their own drawing
    if beyond.area > 0.5:
        solid, drawn = solid.intersection(inside), [beyond]
    else:
        drawn = []
    solid = safe_union([*drawn, *whole(solid, 0.01)])
    marks = [line for line in lines if len(line) > 1]
    if marks:
        parts = shapely.get_parts(shapely.union_all(whole(MultiLineString(marks), 0.0)))
        marks = [list(line.coords) for line in parts if line.geom_type == "LineString"]
    return solid, marks
