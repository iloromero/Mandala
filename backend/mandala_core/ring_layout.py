"""Move the rings of a pattern: spacing, growth, distribution, turn per ring, and random changes per ring.

The panel is divided into as many bands as the design has rings. Changing the width or the angle of the bands moves
every point of the pattern smoothly, so ribs that were joined stay joined. Only the centre lines of the ribs move;
afterwards each rib gets its own width back, because a stretched drawing would have thin ribs.
"""

from __future__ import annotations

import math
from collections.abc import Callable
from dataclasses import dataclass, replace
from typing import Any

import numpy as np
import shapely
from scipy.interpolate import PchipInterpolator
from shapely.geometry import MultiLineString, Polygon

from mandala_core.constructions.base import ConstructionOutput, safe_union
from mandala_core.prng import DeterministicRNG
from mandala_core.rib_style import HAIRLINE_MM, RibStyle, use_style

_NARROWEST, _WIDEST = 0.35, 3.0  # limits of a band, as a share of the average band


def _law(distribution: str, i: int) -> float:
    """Relative width of band i, counted from 1 at the centre."""
    if distribution == "geometric":
        return 1.35 ** (i - 1)
    if distribution == "logarithmic":
        return math.log((i + 1) / i)
    if distribution == "power_law":
        return i**1.6 - (i - 1) ** 1.6
    if distribution == "fibonacci":
        a, b = 1, 2
        for _ in range(i - 1):
            a, b = b, a + b
        return float(a)
    if distribution == "equal_area":
        return math.sqrt(i) - math.sqrt(i - 1)
    return 1.0


@dataclass
class RingLayout:
    radius_mm: float
    radii: np.ndarray  # new radius of every band edge, from the centre to the panel
    turns: np.ndarray  # turn of every band edge in radians; the outer edge stays
    outline: Polygon | None = None  # rings follow this outline instead of circles

    def __post_init__(self) -> None:
        edges = np.linspace(0.0, self.radius_mm, len(self.radii))
        self._radius = PchipInterpolator(edges, self.radii)
        self._turn = PchipInterpolator(edges, self.turns)
        self._fills_corners = False

    def look_at(self, pattern: Any) -> None:
        """Note whether the pattern already reaches into the corners; then only the rings inside change shape."""
        if self.outline is not None and not pattern.is_empty:
            xy = shapely.get_coordinates(pattern)
            self._fills_corners = bool(np.hypot(*xy.T).max() > 1.1 * self.radius_mm)

    def _to_outline(self, r: np.ndarray, angle: np.ndarray) -> np.ndarray:
        corners = np.asarray(self.outline.exterior.coords)
        if not self.outline.exterior.is_ccw:
            corners = corners[::-1]
        side = np.diff(corners, axis=0)
        side = side[np.hypot(*side.T) > 1e-9]
        start = corners[:-1][np.hypot(*np.diff(corners, axis=0).T) > 1e-9]
        normal = np.column_stack([side[:, 1], -side[:, 0]]) / np.hypot(*side.T)[:, None]
        away = (normal * start).sum(axis=1)
        edge = np.full(len(angle), np.inf)
        for (nx, ny), h in zip(normal, away):
            facing = nx * np.cos(angle) + ny * np.sin(angle)
            with np.errstate(divide="ignore"):
                edge = np.where(facing > 1e-6, np.minimum(edge, h / np.maximum(facing, 1e-9)), edge)
        longer = edge / self.radius_mm - 1.0
        if self._fills_corners:
            return r * (1.0 + np.clip(0.8 * longer, 0.0, 0.6) * np.clip(1.0 - r / edge, 0.0, 1.0))
        return r * (1.0 + longer * np.clip(r / self.radius_mm, 0.0, 1.0) ** 1.5)

    def _move(self, xy: np.ndarray) -> np.ndarray:
        r, angle = np.hypot(xy[:, 0], xy[:, 1]), np.arctan2(xy[:, 1], xy[:, 0])
        inside = np.minimum(r, self.radius_mm)
        moved = self._radius(inside) + (r - inside)
        angle = angle + self._turn(inside)
        if self.outline is not None:
            moved = self._to_outline(moved, angle)
        return np.column_stack([moved * np.cos(angle), moved * np.sin(angle)])

    def apply(self, geom: Any, draft: bool) -> Any:
        if geom.is_empty:
            return geom
        # Straight edges bend, so they need enough points; more when neighbouring rings turn a lot
        steepest = float(np.abs(np.diff(self.turns)).max()) * len(self.turns) / self.radius_mm
        step = max(0.4, (5.0 if draft else 2.0) / (1.0 + steepest * self.radius_mm / 3.0))
        return shapely.transform(shapely.segmentize(geom, step), self._move)


def ring_layout(p: dict[str, Any], radius_mm: float, inner_polygon: Polygon, seed: int) -> RingLayout | None:
    """The change of rings these settings ask for, or None when the pattern stays as the construction draws it."""
    spacing = float(p["layout.ring_spacing_mm"])
    growth = float(p["layout.ring_growth_ratio"])
    shift = float(p["layout.angular_shift_per_ring_deg"])
    distribution = str(p["layout.distribution"])
    scale_jitter = float(p["variation.scale_jitter"])
    turn_jitter = float(p["variation.rotation_jitter_deg"])
    follow = distribution == "edge_following" and len(inner_polygon.exterior.coords) < 24  # a circle has no corners
    laws = distribution not in ("uniform", "edge_following")
    if not (spacing or shift or follow or laws or scale_jitter or turn_jitter or abs(growth - 1.0) > 1e-9):
        return None

    bands = max(2, min(12, int(p["layout.ring_count"])))
    rng = DeterministicRNG.for_scope(seed, "ring_layout")
    widths = np.array([_law(distribution, i) * growth ** (i - 1) for i in range(1, bands + 1)])
    widths *= [1.0 + scale_jitter * rng.uniform(-1.0, 1.0) for _ in range(bands)]
    widths *= radius_mm / widths.sum()
    if spacing:
        # The inner bands get this width on average and the outermost takes what is left of the panel
        inner = min(spacing * (bands - 1), radius_mm * (1.0 - _NARROWEST / bands))
        widths[:-1] *= inner / widths[:-1].sum()
        widths[-1] = radius_mm - inner
    else:
        for _ in range(20):
            widths = np.clip(widths, _NARROWEST * radius_mm / bands, _WIDEST * radius_mm / bands)
            widths *= radius_mm / widths.sum()
    turns = np.array([-shift * (bands - i) for i in range(bands)] + [0.0])
    turns[:-1] += [turn_jitter * rng.uniform(-1.0, 1.0) for _ in range(bands)]
    return RingLayout(
        radius_mm, np.concatenate([[0.0], np.cumsum(widths)]), np.radians(turns), inner_polygon if follow else None
    )


def _width_groups(widths: set[float], count: int) -> list[tuple[float, float, float]]:
    """Put similar rib widths together: (narrowest, widest, width to draw)."""
    ordered = sorted(widths)
    groups = [g.tolist() for g in np.array_split(ordered, min(count, len(ordered))) if len(g)]
    return [(g[0], g[-1], sum(g) / len(g)) for g in groups]


def draw_with_layout(
    draw: Callable[[], ConstructionOutput], layout: RingLayout, style: RibStyle, draft: bool
) -> ConstructionOutput:
    """Draw a construction with moved rings while every rib keeps its width."""
    with use_style(replace(style, hairlines=(-1.0, -1.0), widths=set())) as survey:
        filled = draw()  # only the solid shapes, such as leaves; notes the rib widths on the way
    style.has_curves |= survey.has_curves
    style.has_corners |= survey.has_corners
    thin = []
    for low, high, width in _width_groups(survey.widths, 1 if draft else 4):
        with use_style(replace(style, hairlines=(low, high), widths=set())):
            lines = draw().solid
        if not filled.solid.is_empty:
            lines = lines.difference(filled.solid.buffer(0.01))
        thin.append((lines, width))
    layout.look_at(safe_union([filled.solid, *(lines for lines, _ in thin)]))
    solid = [shapely.make_valid(layout.apply(filled.solid, draft))]
    solid += [
        layout.apply(lines, draft).buffer((width - HAIRLINE_MM) / 2.0, quad_segs=3 if draft else 6) for lines, width in thin
    ]

    def moved(paths: list[list[tuple[float, float]]]) -> list[list[tuple[float, float]]]:
        kept = [path for path in paths if len(path) > 1]
        return [list(line.coords) for line in shapely.get_parts(layout.apply(MultiLineString(kept), draft))] if kept else []

    return replace(
        filled, solid=safe_union(solid), construction_lines=moved(filled.construction_lines), weave_lines=moved(filled.weave_lines)
    )
