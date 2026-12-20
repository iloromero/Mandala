"""Shape the centre line of every rib before it gets its width: curve tension and rounded corners.

The pipeline switches a `RibStyle` on while a construction draws. `stroke_polyline` and `ring_band` ask for it, so the
settings work in every construction without each one knowing about them.
"""

from __future__ import annotations

import math
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, field

import numpy as np
from scipy.ndimage import gaussian_filter1d
from scipy.signal import find_peaks

NEUTRAL_TENSION = 0.5
HAIRLINE_MM = 0.05  # width of a rib while only its position matters
_CORNER_TURN = math.radians(25.0)  # a sharper turn between two segments is a corner, not a sampled curve
_CURVE_POINTS = 8  # fewer points than this are straight pieces


@dataclass
class RibStyle:
    tension: float = NEUTRAL_TENSION
    corner_mm: float = 0.0
    # None draws every rib at full width. Otherwise only ribs of a width in this range, as hairlines.
    hairlines: tuple[float, float] | None = None
    widths: set[float] = field(default_factory=set)
    has_curves: bool = False
    has_corners: bool = False

    def rib_width(self, width_mm: float) -> float | None:
        """Width to draw this rib with, or None to leave it out."""
        self.widths.add(round(width_mm, 3))
        if self.hairlines is None:
            return width_mm
        return HAIRLINE_MM if self.hairlines[0] <= round(width_mm, 3) <= self.hairlines[1] else None

    def shaped(self, points: Sequence[tuple[float, float]], closed: bool) -> Sequence[tuple[float, float]]:
        if len(points) < 3:
            return points
        curved = len(points) >= _CURVE_POINTS
        self.has_curves |= curved
        if not self.has_corners:
            self.has_corners = bool(np.any(_turns(_open_ring(points, closed), closed) > _CORNER_TURN))
        if curved and abs(self.tension - NEUTRAL_TENSION) > 1e-9:
            points = _with_tension(points, closed, self.tension)
        if self.corner_mm > 0.0:
            points = _with_round_corners(points, closed, self.corner_mm)
        return points


_STYLE: ContextVar[RibStyle | None] = ContextVar("rib_style", default=None)


def current_style() -> RibStyle | None:
    return _STYLE.get()


@contextmanager
def use_style(style: RibStyle) -> Iterator[RibStyle]:
    token = _STYLE.set(style)
    try:
        yield style
    finally:
        _STYLE.reset(token)


def _open_ring(points: Sequence[tuple[float, float]], closed: bool) -> np.ndarray:
    """Points as an array, without neighbours that coincide and without the repeated end of a closed line."""
    p = np.asarray(points, dtype=np.float64)
    keep = np.ones(len(p), dtype=bool)
    keep[1:] = np.hypot(*np.diff(p, axis=0).T) > 1e-7
    p = p[keep]
    if closed and len(p) > 1 and math.hypot(*(p[0] - p[-1])) <= 1e-7:
        p = p[:-1]
    return p


def _turns(p: np.ndarray, closed: bool) -> np.ndarray:
    """How far the line turns at every point, in radians; 0 at open ends."""
    if len(p) < 3:
        return np.zeros(len(p))
    a = p - np.roll(p, 1, axis=0)
    b = np.roll(p, -1, axis=0) - p
    turn = np.abs(np.arctan2(a[:, 0] * b[:, 1] - a[:, 1] * b[:, 0], (a * b).sum(axis=1)))
    if not closed:
        turn[[0, -1]] = 0.0
    return turn


def _fixed_points(p: np.ndarray, closed: bool) -> np.ndarray:
    """Points a tight line hangs from: its ends, corners, and the tips and valleys seen from its middle."""
    n = len(p)
    step = np.hypot(*(np.roll(p, -1, axis=0) - p).T)
    if not closed:
        step[-1] = 0.0
    weight = step + np.roll(step, 1)
    middle = (p * weight[:, None]).sum(axis=0) / max(weight.sum(), 1e-9)
    d = np.hypot(*(p - middle).T)
    found = set(np.flatnonzero(_turns(p, closed) > _CORNER_TURN).tolist())
    line = np.tile(d, 3) if closed else d
    for sign in (1.0, -1.0):
        peaks, _ = find_peaks(sign * line, prominence=0.04 * float(d.max()))
        found |= {int(i) - n for i in peaks if n <= i < 2 * n} if closed else {int(i) for i in peaks}
    if not closed:
        found |= {0, n - 1}
    elif len(found) < 2:
        # A round loop: eight evenly spaced points
        along = np.concatenate([[0.0], np.cumsum(step)])[:-1] / step.sum()
        found = {int(np.argmin(np.abs(along - k / 8.0))) for k in range(8)}
    return np.array(sorted(found))


def _spans(anchors: np.ndarray, n: int, closed: bool) -> list[np.ndarray]:
    ends = [*anchors[1:], anchors[0] + n] if closed else anchors[1:]
    return [np.arange(a, b + 1) for a, b in zip(anchors, ends) if b > a]


def _with_tension(points: Sequence[tuple[float, float]], closed: bool, tension: float) -> list[tuple[float, float]]:
    """Above neutral a curve is pulled straight between its fixed points; below, it is smoothed."""
    p = _open_ring(points, closed)
    n = len(p)
    if n < _CURVE_POINTS:
        return list(points)
    anchors = _fixed_points(p, closed)
    if tension < NEUTRAL_TENSION:
        return _smoothed(p, closed, (NEUTRAL_TENSION - tension) / NEUTRAL_TENSION, len(anchors))

    # The widest bulge on each side of a span stays too, so a petal turns into a diamond instead of collapsing
    extra: set[int] = set()
    for span in _spans(anchors, n, closed):
        a, b = p[span[0] % n], p[span[-1] % n]
        chord = math.hypot(*(b - a))
        if chord < 1e-6 or len(span) < 3:
            continue
        off = ((b - a)[0] * (p[span % n] - a)[:, 1] - (b - a)[1] * (p[span % n] - a)[:, 0]) / chord
        extra |= {int(span[i]) % n for i in (int(off.argmax()), int(off.argmin())) if abs(off[i]) > 0.08 * chord}
    anchors = np.array(sorted(set(anchors.tolist()) | extra))

    pull = 0.85 * (tension - NEUTRAL_TENSION) / NEUTRAL_TENSION
    out = p.copy()
    for span in _spans(anchors, n, closed):
        q = p[span % n]
        along = np.concatenate([[0.0], np.cumsum(np.hypot(*np.diff(q, axis=0).T))])
        straight = q[0] + (q[-1] - q[0]) * (along / max(along[-1], 1e-9))[:, None]
        out[span[1:-1] % n] = (q + (straight - q) * pull)[1:-1]
    return [tuple(xy) for xy in out.tolist()]


def _smoothed(p: np.ndarray, closed: bool, amount: float, features: int) -> list[tuple[float, float]]:
    line = np.vstack([p, p[:1]]) if closed else p
    along = np.concatenate([[0.0], np.cumsum(np.hypot(*np.diff(line, axis=0).T))])
    count = max(160, len(p))
    at = np.linspace(0.0, along[-1], count, endpoint=not closed)
    q = np.column_stack([np.interp(at, along, line[:, k]) for k in (0, 1)])
    sigma = 0.30 * amount * count / max(features, 2)
    if closed:
        r = gaussian_filter1d(q, sigma, axis=0, mode="wrap")
        # Smoothing pulls the tips in; grow the loop back so it still reaches its neighbours
        middle = r.mean(axis=0)
        reach = np.hypot(*(r - middle).T).max()
        r = middle + (r - middle) * min(1.3, np.hypot(*(q - middle).T).max() / max(reach, 1e-9))
    else:
        # Mirrored through both ends, so the ends stay where they are
        padded = np.vstack([2 * q[0] - q[:0:-1], q, 2 * q[-1] - q[-2::-1]])
        r = gaussian_filter1d(padded, sigma, axis=0)[count - 1 : 2 * count - 1]
        r[0], r[-1] = q[0], q[-1]
    return [tuple(xy) for xy in r.tolist()]


def _with_round_corners(points: Sequence[tuple[float, float]], closed: bool, radius: float) -> Sequence[tuple[float, float]]:
    p = _open_ring(points, closed)
    n = len(p)
    if n < 3:
        return points
    turn = _turns(p, closed)
    corners = np.flatnonzero(turn > _CORNER_TURN)
    if not len(corners):
        return points
    line = np.vstack([p, p[:1]]) if closed else p
    along = np.concatenate([[0.0], np.cumsum(np.hypot(*np.diff(line, axis=0).T))])
    total = along[-1]

    def at(s: float) -> np.ndarray:
        s = s % total if closed else min(max(s, 0.0), total)
        return np.array([np.interp(s, along, line[:, 0]), np.interp(s, along, line[:, 1])])

    where = along[corners]
    if closed:
        before = np.diff(np.concatenate([[where[-1] - total], where]))
        after = np.roll(before, -1)
    else:
        before = np.diff(np.concatenate([[0.0], where]))
        after = np.diff(np.concatenate([where, [total]]))
    cut: list[tuple[float, float, np.ndarray]] = []
    for i, c in enumerate(corners):
        reach = min(radius * math.tan(min(turn[c], math.radians(160.0)) / 2.0), 0.45 * before[i], 0.45 * after[i])
        if reach > 0.02:
            cut.append((where[i] - reach, where[i] + reach, p[c]))
    out: list[np.ndarray] = []
    inside = np.zeros(n, dtype=bool)
    for a, b, _ in cut:
        inside |= (along[:n] > a) & (along[:n] < b)
        if closed:
            inside |= (along[:n] - total > a) | (along[:n] + total < b)
    pieces = [(along[i], [p[i]]) for i in range(n) if not inside[i]]
    for a, b, corner in cut:
        start, end = at(a), at(b)
        t = np.linspace(0.0, 1.0, 9)[:, None]
        pieces.append((0.5 * (a + b), list((1 - t) ** 2 * start + 2 * t * (1 - t) * corner + t**2 * end)))
    for _, group in sorted(pieces, key=lambda item: item[0]):
        out.extend(group)
    return [(float(x), float(y)) for x, y in out]
