"""Undo the camera tilt in a photo of a mandala.

Seen at an angle, a round design looks squeezed, and its nearer side looks larger. Its own symmetry shows by how
much: the petals match each other best when the tilt is removed exactly. Six numbers describe the view (centre,
squeeze and its direction, and the change of size in both directions). They are searched for directly.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np
import shapely
from PIL import Image
from scipy import ndimage, optimize
from shapely.geometry import Polygon

SEARCH_PX = 420  # size of the design while searching
MAX_SQUEEZE = 0.16  # about 40 degrees of tilt
MAX_TAPER = 0.22
MIN_GAIN = 0.025


@dataclass(frozen=True)
class View:
    """How the picture shows the upright design: unit-disc point (u, v) to picture pixel."""

    cx: float
    cy: float
    radius: float
    stretch: float = 0.0
    skew: float = 0.0
    taper_x: float = 0.0
    taper_y: float = 0.0

    def to_picture(self, u: np.ndarray, v: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        depth = 1.0 + self.taper_x * u + self.taper_y * v
        x = self.cx + self.radius * ((1 + self.stretch) * u + self.skew * v) / depth
        y = self.cy + self.radius * (self.skew * u + (1 - self.stretch) * v) / depth
        return x, y

    def to_design(self, x: np.ndarray, y: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        """Inverse of `to_picture`."""
        dx, dy = (np.asarray(x) - self.cx) / self.radius, (np.asarray(y) - self.cy) / self.radius
        a, b = 1 + self.stretch - dx * self.taper_x, self.skew - dx * self.taper_y
        c, d = self.skew - dy * self.taper_x, 1 - self.stretch - dy * self.taper_y
        det = a * d - b * c
        return (d * dx - b * dy) / det, (a * dy - c * dx) / det

    @property
    def tilt_deg(self) -> float:
        squeeze = math.hypot(self.stretch, self.skew)
        return math.degrees(math.acos(min(1.0, (1 - squeeze) / (1 + squeeze))))


class _Symmetry:
    """Scores how well the repeats match for a given view; every band of rings may repeat differently."""

    def __init__(self, strength: np.ndarray) -> None:
        self.strength = strength
        theta = np.linspace(0, 2 * np.pi, 360, endpoint=False)
        ring = np.linspace(0.14, 0.96, 32)[:, None]
        self.u, self.v = ring * np.cos(theta), ring * np.sin(theta)
        self.weight = np.sqrt(ring)
        k = np.arange(1, 181)
        self.turns = np.cos(2 * np.pi * k[:, None] / np.arange(3, 49))

    def __call__(self, view: View) -> float:
        x, y = view.to_picture(self.u, self.v)
        polar = ndimage.map_coordinates(self.strength, [y, x], order=1) * self.weight
        power = np.abs(np.fft.rfft(polar - polar.mean(axis=1, keepdims=True), axis=1)) ** 2
        bands = power.reshape(4, 8, -1).sum(axis=1)[:, 1:]
        return float((bands @ self.turns).max(axis=1).sum() / max(float(bands.sum()), 1e-9))


def find_view(material: np.ndarray, outline: Polygon) -> View | None:
    """Return the tilted view that explains the picture clearly better than a straight one, or None.

    `outline` is the convex outline of the design in the picture.
    """
    k = min(1.0, SEARCH_PX / max(outline.bounds[2] - outline.bounds[0], outline.bounds[3] - outline.bounds[1]))
    small = ndimage.zoom(material.astype(np.float32), k, order=1) if k < 1 else material.astype(np.float32)
    ys, xs = np.mgrid[0 : small.shape[0], 0 : small.shape[1]]
    inside = shapely.contains_xy(outline, (xs + 0.5) / k, (ys + 0.5) / k)
    if inside.sum() < 400:
        return None
    ys, xs = ys[inside], xs[inside]
    cx, cy = float(xs.mean()), float(ys.mean())
    # The outline's own ellipse is a good first guess for the squeeze
    values, vectors = np.linalg.eigh(np.cov(np.stack([xs, ys])))
    root = vectors @ np.diag(np.sqrt(values)) @ vectors.T
    mean = (root[0, 0] + root[1, 1]) / 2
    radius = 2.0 * mean
    guess = ((root[0, 0] - root[1, 1]) / (2 * mean), root[0, 1] / mean)

    def view(p: np.ndarray) -> View:
        return View(cx + p[0] * radius, cy + p[1] * radius, radius, p[2], p[3], p[4], p[5])

    def search(score: _Symmetry, start: np.ndarray, size: float, free: int, steps: int) -> np.ndarray:
        def loss(q: np.ndarray) -> float:
            p = np.concatenate([q, np.zeros(6 - free)])
            over = max(0.0, math.hypot(p[2], p[3]) - MAX_SQUEEZE) + max(0.0, math.hypot(p[4], p[5]) - MAX_TAPER)
            return -score(view(p)) + 20 * over + 0.02 * float((p[2:] ** 2).sum())

        first = start[:free]
        simplex = np.vstack([first, first + np.eye(free) * size])
        found = optimize.minimize(loss, first, method="Nelder-Mead", options={"initial_simplex": simplex, "maxiter": steps, "xatol": 2e-4, "fatol": 1e-5})
        return np.concatenate([found.x, np.zeros(6 - free)])

    coarse, fine = _Symmetry(ndimage.gaussian_filter(small, 4.0)), _Symmetry(ndimage.gaussian_filter(small, 1.6))
    straight = search(fine, search(coarse, np.zeros(6), 0.03, 2, 60), 0.01, 2, 60)
    if fine(view(straight)) > 0.985:
        return None
    # The camera tilts along the short side of that ellipse; try how strongly the size changes that way
    short = vectors[:, 0]
    tapers = [t * short for t in np.linspace(-0.18, 0.18, 13)]
    starts = [np.array([*t, *guess, *t]) for t in tapers]  # a taper also moves the true centre by the same share
    starts.sort(key=lambda p: -coarse(view(p)) - fine(view(p)))
    best: np.ndarray | None = None
    for start in (np.zeros(6), *starts[:2]):
        p = search(fine, search(coarse, start, 0.04, 6, 260), 0.012, 6, 320)
        if best is None or fine(view(p)) > fine(view(best)):
            best = p
    if best is None:
        return None
    before, after = fine(view(straight)), fine(view(best))
    # Regular designs end up nearly perfect; an uneven one needs a much clearer sign that the camera is to blame
    much_better = after - before > (MIN_GAIN if after > 0.6 else 0.15)
    nearly_perfect = after > 0.97 and 1 - after < 0.5 * (1 - before)
    if after < 0.45 or not (much_better or nearly_perfect):
        return None
    found = view(best)
    if math.hypot(found.stretch, found.skew) > 0.97 * MAX_SQUEEZE or math.hypot(found.taper_x, found.taper_y) > 0.97 * MAX_TAPER:
        return None  # ran into the limits: this is not a tilted mandala
    return View(found.cx / k, found.cy / k, found.radius / k, found.stretch, found.skew, found.taper_x, found.taper_y)


def straighten(img: Image.Image, view: View, outline: Polygon) -> Image.Image:
    """Redraw the picture as seen from straight ahead, with a margin around the design."""
    u, v = view.to_design(*np.asarray(outline.exterior.coords).T)
    reach = 1.08 * float(max(np.abs(u).max(), np.abs(v).max()))
    size = max(64, round(2 * reach * view.radius))
    axis = ((np.arange(size) + 0.5) / size * 2 - 1) * reach
    x, y = view.to_picture(*np.meshgrid(axis, axis))
    source = np.asarray(img.convert("RGB"), dtype=np.float32)
    # Beyond the picture's edge there is only more of the page or wall that surrounds the design
    rows, columns = np.mgrid[0 : source.shape[0] : 3, 0 : source.shape[1] : 3]
    around = ~shapely.contains_xy(outline.buffer(6), columns, rows)
    page = np.median(source[::3, ::3][around], axis=0) if around.sum() > 50 else np.median(source.reshape(-1, 3), axis=0)
    bands = [ndimage.map_coordinates(source[..., i], [y, x], order=1, mode="constant", cval=float(page[i])) for i in range(3)]
    return Image.fromarray(np.clip(np.stack(bands, axis=-1), 0, 255).astype(np.uint8))
