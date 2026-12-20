"""Find a mandala inside a larger picture, such as a product photo of a room or a book cover.

A wall piece or a printed motif is an object surrounded by a fairly even colour. Each common colour in the
picture is tried as that surrounding. Objects standing free on it are then compared by how well they map onto
themselves when turned around their centre, which separates a mandala from lamps, plants, cushions, and text.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np
from PIL import Image
from scipy import ndimage, optimize
from scipy.cluster.vq import kmeans2

SEARCH_PX = 560  # longest side while searching
COLOURS = 8
MIN_SIZE = 0.12  # smallest design, as a fraction of the picture's shorter side
MIN_SYMMETRY = 0.45
LINK = 4  # half the width, in search pixels, of links that are cut
EIGHT = np.ones((3, 3), dtype=bool)


@dataclass(frozen=True)
class Located:
    """A design cut out of a larger picture."""

    image: Image.Image  # even lighting, and nothing but the design on its background colour
    box: tuple[float, float, float, float]  # left, top, right, bottom as fractions of the picture
    symmetry: float
    enlarged: float  # pixels of `image` per pixel of the original picture


def rotational_symmetry(strength: np.ndarray, cx: float, cy: float, radius: float, squeeze: np.ndarray | None = None) -> float:
    """Best correlation (0..1) of a disc with itself when turned by 1/3 to 1/24 of a full turn.

    `squeeze` is a 2x2 matrix from the true disc to the picture, for designs seen at an angle.
    """
    n = 720
    theta = np.linspace(0, 2 * np.pi, n, endpoint=False)
    rings = np.linspace(0.12, 0.98, 48) * radius
    x, y = rings[:, None] * np.cos(theta), rings[:, None] * np.sin(theta)
    if squeeze is not None:
        x, y = squeeze[0, 0] * x + squeeze[0, 1] * y, squeeze[1, 0] * x + squeeze[1, 1] * y
    polar = ndimage.map_coordinates(strength, [cy + y, cx + x], order=1)
    polar = (polar - polar.mean()) * np.sqrt(rings)[:, None]
    # Plain rings (a plate, a lamp shade) look the same at every angle, so only variation along the rings counts
    varying = polar - polar.mean(axis=1, keepdims=True)
    share = float((varying**2).sum() / max((polar**2).sum(), 1e-9))
    power = (np.abs(np.fft.rfft(varying, axis=1)) ** 2).sum(axis=0)
    if power[1:].sum() <= 1e-9:
        return 0.0
    k = np.arange(1, len(power))
    best = max(float((power[1:] * np.cos(2 * np.pi * k / order)).sum() / power[1:].sum()) for order in range(3, 25))
    return max(0.0, best) * min(1.0, share / 0.25)


def squeeze_of(outline: np.ndarray) -> np.ndarray:
    """How the outline's ellipse differs from a circle."""
    values, vectors = np.linalg.eigh(np.cov(np.argwhere(outline)[:, ::-1].T))
    root = vectors @ np.diag(np.sqrt(values)) @ vectors.T
    return root * 2 / (root[0, 0] + root[1, 1])


def centred_symmetry(strength: np.ndarray, cx: float, cy: float, radius: float, squeeze: np.ndarray | None = None) -> float:
    """Symmetry around the best centre near (cx, cy); shadows and uneven petals pull the first guess off."""
    first = rotational_symmetry(strength, cx, cy, radius, squeeze)
    if first < 0.2:
        return first
    reach = 0.04 * radius
    found = optimize.minimize(
        lambda c: -rotational_symmetry(strength, c[0], c[1], radius, squeeze),
        (cx, cy),
        method="Nelder-Mead",
        options={"initial_simplex": [[cx, cy], [cx + reach, cy], [cx, cy + reach]], "maxiter": 30, "xatol": 0.1, "fatol": 1e-3},
    )
    return max(first, -float(found.fun))


def _surroundings(rgb: np.ndarray) -> list[np.ndarray]:
    """Masks of the picture's common colours, largest first."""
    h, w, _ = rgb.shape
    flat = ndimage.gaussian_filter(rgb, (1.2, 1.2, 0)).reshape(-1, 3)
    sample = flat[:: max(1, len(flat) // 20_000)]
    if len(np.unique(sample.round(-1), axis=0)) < 2 * COLOURS:
        return []  # a plain drawing or an empty picture, not a scene
    centres, _ = kmeans2(sample, COLOURS, minit="++", seed=7, iter=25)
    labels = np.argmin(((flat[:, None, :] - centres[None]) ** 2).sum(axis=2), axis=1).reshape(h, w)
    # Light falling across a wall splits it into neighbouring shades; join those too
    groups = [{i} for i in range(COLOURS)]
    for i in range(COLOURS):
        for j in range(i + 1, COLOURS):
            if np.linalg.norm(centres[i] - centres[j]) < 48:
                groups.append({i, j})
    masks = [np.isin(labels, list(g)) for g in groups]
    return sorted((m for m in masks if m.mean() > 0.06), key=lambda m: -m.sum())


def _local_colour(rgb: np.ndarray, where: np.ndarray, sigma: float) -> np.ndarray:
    """Colour of the surroundings at every pixel, carried across the objects standing on it."""
    weight = ndimage.gaussian_filter(where.astype(np.float32), sigma) + 1e-4
    mean = rgb[where].mean(axis=0)
    local = [ndimage.gaussian_filter(np.where(where, rgb[..., c] - mean[c], 0.0), sigma) / weight + mean[c] for c in range(3)]
    return np.stack(local, axis=-1)


def locate_design(img: Image.Image, output_px: int) -> Located | None:
    """Return the most mandala-like free-standing object, or None when nothing is clearly symmetric."""
    full = np.asarray(img.convert("RGB"), dtype=np.float32)
    k = min(1.0, SEARCH_PX / max(img.size))
    small_img = img.convert("RGB").resize((max(1, round(img.width * k)), max(1, round(img.height * k))), Image.Resampling.BOX)
    rgb = np.asarray(small_img, dtype=np.float32)
    h, w, _ = rgb.shape
    best: tuple[float, float, np.ndarray, np.ndarray] | None = None

    for surround in _surroundings(rgb):
        core = ndimage.binary_erosion(surround, iterations=1)
        if core.mean() < 0.02:
            continue  # scattered specks of colour, not a wall or page
        local = _local_colour(rgb, core, 0.05 * max(h, w))
        distance = np.sqrt(((rgb - local) ** 2).sum(axis=-1))
        for threshold in (28.0, 55.0):
            objects = distance > threshold
            # Parts of one design may be separated by hairline gaps
            joined = ndimage.binary_dilation(objects, EIGHT, iterations=1)
            parts = [ndimage.label(joined, EIGHT)]
            # Something else, such as a leaf, may touch the design; thin links between solid shapes are cut
            cores, found = ndimage.label(ndimage.binary_erosion(ndimage.binary_fill_holes(joined), EIGHT, iterations=LINK))
            if found:
                parts.append((ndimage.grey_dilation(cores, size=2 * LINK + 1) * joined, found))
            for labels, i, where in ((lab, i, w) for lab, n in parts if n <= 4000 for i, w in enumerate(ndimage.find_objects(lab), start=1)):
                if where is None:
                    continue
                ys, xs = where
                tall, wide = ys.stop - ys.start, xs.stop - xs.start
                if min(tall, wide) < MIN_SIZE * min(h, w) or max(tall, wide) > 1.5 * min(tall, wide):
                    continue
                if ys.start <= 1 or xs.start <= 1 or ys.stop >= h - 1 or xs.stop >= w - 1:
                    continue  # cut off by the edge of the picture
                part = labels[where] == i
                outline = ndimage.binary_fill_holes(part)
                openings = 1.0 - (objects[where] & part).sum() / max(outline.sum(), 1)
                if openings < 0.12 or outline.mean() < 0.45:
                    continue
                cy, cx = ndimage.center_of_mass(outline)
                edge = np.argwhere(outline & ~ndimage.binary_erosion(outline))
                radius = float(np.percentile(np.hypot(edge[:, 0] - cy, edge[:, 1] - cx), 90))
                soft = ndimage.gaussian_filter(np.minimum(distance, 2 * threshold), 1.0)
                symmetry = centred_symmetry(soft, xs.start + cx, ys.start + cy, radius)
                if symmetry < 0.9:
                    squeeze = squeeze_of(outline)
                    if abs(squeeze[0, 0] - squeeze[1, 1]) + abs(squeeze[0, 1]) > 0.02:
                        symmetry = max(symmetry, centred_symmetry(soft, xs.start + cx, ys.start + cy, radius, squeeze))
                score = symmetry * (min(tall, wide) / min(h, w)) ** 0.5  # a whole design beats the flower in its middle
                if symmetry >= MIN_SYMMETRY and (best is None or score > best[0]):
                    keep = np.zeros((h, w), dtype=bool)
                    keep[where] = outline
                    best = (score, symmetry, keep, surround)
    if best is None:
        return None

    _, symmetry, keep, surround = best
    ys, xs = np.nonzero(keep)
    margin = 0.08 * max(np.ptp(ys), np.ptp(xs)) + 3
    left, top = max(0.0, xs.min() - margin) / w, max(0.0, ys.min() - margin) / h
    right, bottom = min(float(w), xs.max() + 1 + margin) / w, min(float(h), ys.max() + 1 + margin) / h
    box = (float(left), float(top), float(right), float(bottom))

    # Back to the original pixels: even out the light and paint over everything that is not the design
    fh, fw, _ = full.shape
    x0, y0, x1, y1 = round(left * fw), round(top * fh), round(right * fw), round(bottom * fh)
    scale = output_px / max(x1 - x0, y1 - y0)
    size = (max(1, round((x1 - x0) * scale)), max(1, round((y1 - y0) * scale)))
    crop = np.asarray(Image.fromarray(full[y0:y1, x0:x1].astype(np.uint8)).resize(size, Image.Resampling.LANCZOS), dtype=np.float32)

    def enlarge(values: np.ndarray) -> np.ndarray:
        area = Image.fromarray(values.astype(np.float32)).crop((left * w, top * h, right * w, bottom * h))
        return np.asarray(area.resize(size, Image.Resampling.BILINEAR))

    # Only the wall just around the design counts: darker parts of the design may share the wall's colour
    size_px = max(np.ptp(ys), np.ptp(xs))
    clear = ~ndimage.binary_dilation(keep, EIGHT, iterations=4)
    near = ndimage.distance_transform_edt(~keep) < 0.35 * size_px
    around = ndimage.binary_erosion(surround, iterations=1) & clear & near
    if around.sum() < 50:
        around = surround
    wall = np.median(rgb[around], axis=0)
    around &= np.sqrt(((rgb - wall) ** 2).sum(axis=-1)) < 60
    local = _local_colour(rgb, around, 0.18 * size_px)
    even = crop - np.stack([enlarge(local[..., c]) for c in range(3)], axis=-1) + wall
    reach = max(2, math.ceil(0.006 * max(h, w)))
    inside = enlarge(ndimage.gaussian_filter(ndimage.binary_dilation(keep, EIGHT, iterations=reach).astype(np.float32), 0.8))
    even = even * inside[..., None] + wall * (1.0 - inside[..., None])
    return Located(Image.fromarray(np.clip(even, 0, 255).astype(np.uint8)), box, round(symmetry, 3), scale)
