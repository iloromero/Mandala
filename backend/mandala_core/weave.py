"""Lines that show which band passes over the other where two bands cross.

A cut panel is one piece, so at a crossing the two bands are merged and their order is lost. When the uploaded
drawing shows it, the place and direction of the upper band's edges are stored next to the motif. Each line is
then drawn from the finished outline: it leaves one corner of the crossing in the direction the outline had, and
arrives at the opposite corner the same way. So it always meets the outline, whatever the band width is.
"""

from __future__ import annotations

import math
from typing import Any

import numpy as np
import shapely
from scipy import ndimage
from shapely.geometry import Polygon
from shapely.geometry.polygon import orient

EIGHT = np.ones((3, 3), dtype=bool)
MAX_LINES = 4000
STEP_MM = 0.4


def crossing_pixels(lines: np.ndarray, material: np.ndarray, line_width: float) -> np.ndarray:
    """Pixels of a line drawing that lie inside the filled bands, away from the bands' own edges."""
    inside = ndimage.distance_transform_edt(np.pad(material, 1))[1:-1, 1:-1]
    return lines & (inside > 1.3 * line_width + 1.0)


def trace_crossings(mean: np.ndarray) -> list[np.ndarray]:
    """Return both ends of every crossing line, as [[x, y], [x, y]] in pixels."""
    labels, count = ndimage.label(mean > 0.25, EIGHT)
    if not 0 < count <= MAX_LINES:
        return []
    found = []
    for i, where in enumerate(ndimage.find_objects(labels), start=1):
        ys, xs = np.nonzero(labels[where] == i)
        if len(ys) < 12:
            continue
        ys, xs = ys + where[0].start, xs + where[1].start
        points, strength = np.column_stack([xs, ys]).astype(np.float64), mean[ys, xs] ** 2
        centre = np.average(points, axis=0, weights=strength)
        values, vectors = np.linalg.eigh(np.cov(points.T, aweights=strength))
        if values[1] < 1.8 * values[0]:
            continue  # a dot or a corner, not a line
        along = (points - centre) @ vectors[:, 1]
        found.append(centre + np.outer([along.min(), along.max()], vectors[:, 1]))
    return found


class CrossingPainter:
    """Draws crossing lines on finished bands."""

    def __init__(self, solid: Any, band: float) -> None:
        self.band = band
        self.corners: list[tuple[np.ndarray, list[tuple[np.ndarray, np.ndarray]]]] = []
        for poly in shapely.get_parts(solid):
            poly = orient(poly)  # material lies left of every ring
            for ring in (poly.exterior, *poly.interiors):
                self._add_corners(ring)
        self.places = np.array([place for place, _ in self.corners]).reshape(-1, 2)

    def _add_corners(self, ring: Any) -> None:
        n = max(16, round(ring.length / STEP_MM))
        step = ring.length / n
        points = shapely.get_coordinates(shapely.line_interpolate_point(ring, np.arange(n) * step))
        reach = max(1, round(0.14 * self.band / step))
        before, after = points - np.roll(points, reach, axis=0), np.roll(points, -reach, axis=0) - points
        turn = np.arctan2(before[:, 0] * after[:, 1] - before[:, 1] * after[:, 0], (before * after).sum(axis=1))
        sharp = -turn  # a right turn is a corner that points into the material
        peak = (sharp > math.radians(22)) & (sharp >= ndimage.maximum_filter1d(sharp, 2 * reach + 1, mode="wrap"))
        near, far = max(1, round(0.15 * self.band / step)), max(4, round(0.75 * self.band / step))
        if n < 2 * far:
            return
        offsets = np.arange(near, far + 1)
        for i in np.flatnonzero(peak):
            branches = []
            for direction in (1, -1):
                # Follow the outline away from the corner and carry its direction back to the corner
                path = points[(i + direction * offsets) % n]
                fit = np.polyfit(offsets * step, path, 2)
                heading = fit[1] / max(float(np.hypot(*fit[1])), 1e-9)
                branches.append((fit[2], heading))
            self.corners.append((points[i], branches))

    def sharpened(self, solid: Any) -> Any:
        """Give the openings their true corners back; a picture always shows them a little rounded."""
        cuts = []
        for place, ((p1, h1), (p2, h2)) in self.corners:
            spread = h1[0] * h2[1] - h1[1] * h2[0]
            if abs(spread) < 0.2:
                continue
            gap = p2 - p1
            tip = p1 + h1 * (gap[0] * h2[1] - gap[1] * h2[0]) / spread
            if np.hypot(*(tip - place)) < 0.35 * self.band:
                reach = 0.15 * self.band
                cuts.append(Polygon([tip, p1 + h1 * reach, p2 + h2 * reach]))
        return solid.difference(shapely.union_all([c for c in cuts if c.is_valid])) if cuts else solid

    def draw(self, ends: np.ndarray) -> list[tuple[float, float]] | None:
        """Join the two corners that a stored crossing line points at."""
        if not len(self.places):
            return None
        middle, axis = ends.mean(axis=0), ends[1] - ends[0]
        axis = axis / max(float(np.hypot(*axis)), 1e-9)
        offset = self.places - middle
        along, across = offset @ axis, np.abs(offset @ np.array([-axis[1], axis[0]]))
        chosen = []
        for sign in (-1, 1):
            # `outward` is how the outline leaves the crossing on this side
            ahead = (sign * along > 0.1 * self.band) & (sign * along < 1.8 * self.band) & (across < 0.6 * self.band)
            best: tuple[float, np.ndarray, np.ndarray] | None = None
            for i in np.flatnonzero(ahead):
                for _, heading in self.corners[i][1]:
                    agree = float(sign * (heading @ axis))
                    cost = across[i] / self.band + 0.5 * abs(along[i]) / self.band + 2.0 * (1.0 - agree)
                    if agree > 0.6 and (best is None or cost < best[0]):
                        best = (cost, self.places[i], heading)
            if best is None:
                return None
            chosen.append(best)
        (_, start, back), (_, end, forth) = chosen
        length = float(np.hypot(*(end - start)))
        if length < 0.1 * self.band:
            return None
        t = np.linspace(0, 1, max(6, min(40, math.ceil(length / 0.6))))[:, None]
        curve = (
            (2 * t**3 - 3 * t**2 + 1) * start
            + (t**3 - 2 * t**2 + t) * (-back * length)
            + (-2 * t**3 + 3 * t**2) * end
            + (t**3 - t**2) * (forth * length)
        )
        return [(float(x), float(y)) for x, y in curve]
