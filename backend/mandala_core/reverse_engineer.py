"""Recreate an uploaded design with the engine's own constructions and parameters.

The panel shape, size, frame width, rib width, and rotational symmetry are measured from the picture. The
construction and its remaining parameters are found by search: every registered construction is drawn with
the measured values, compared with the upload, and the best ones are refined one parameter at a time.

The comparison is a correlation of material inside the frame, so 0 means "no better than chance" and 1 means
identical. It is reported as it is: a design the engine has no construction for gets a low score.

Manufacturing limits (`mfg.*`) are never changed here. The caller's values are copied as they are.
"""

from __future__ import annotations

import math
import multiprocessing
import os
import time
from collections.abc import Callable, Iterable
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass, field, replace
from functools import lru_cache
from typing import Any

import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage

from mandala_core.constructions import ensure_constructions_loaded, list_constructions
from mandala_core.constructions.base import CONSTRUCTION_REGISTRY
from mandala_core.envelopes import EnvelopeResult, build_envelope
from mandala_core.pipeline import (
    PipelineResult,
    _apply_corner_treatment,
    _build_border_ornament,
    build_pattern,
    run_pipeline,
)
from mandala_core.presets import CURATED_PRESETS
from mandala_core.recipe import DesignRecipe
from mandala_core.registry import (
    PARAMETER_MAP,
    UPLOADED_CONSTRUCTION,
    get_default_envelope_options,
    get_default_parameters,
)
from mandala_core.sector_trace import TRACE_PX, TracedSector, trace_sector
from mandala_core.upload_reader import (
    PanelFit,
    Reading,
    Upload,
    UploadError,
    panel_mask,
    stroke_width_px,
)

GRID = 288  # comparison raster, longest side
FINE = 1152  # raster used to measure frame and rib widths
BLUR_PX = ((1.0, 0.4), (2.5, 0.35), (5.0, 0.25))  # (sigma, weight)
SEARCH_CHORD_MM = 0.15
PRESET_WIDTH_MM = 304.8
MIN_GAIN = 0.002
TIME_BUDGET_S = 45.0
CLOSE_SCORE = 0.85  # from here on a construction is taken to explain the upload

COUNT_KEYS = ("symmetry.order", "motif.petal_count", "motif.star_points", "motif.polygon_sides", "layout.motifs_per_ring")
# Parameters the pipeline itself applies, whatever the construction is
SHARED_KEYS = (
    "frame.material_width_mm",
    "frame.corner_treatment",
    "frame.treatment",
    "frame.band_count",
    "frame.spacing_mm",
    "frame.border_ornament",
    "interconnect.bridge_count",
    "interconnect.bridge_width_mm",
    "layout.central_opening_mm",
    "global.rotation_deg",
)
NEVER_TUNED = ("variation.seed", "global.base_shape", "global.width_mm", "global.height_mm", "global.aspect_ratio")

Progress = Callable[[str, float], None]


class MatchCancelled(Exception):
    """The caller asked for the search to stop."""


# ---------------------------------------------------------------------------
# Measured target
# ---------------------------------------------------------------------------
@dataclass
class Target:
    """The upload on the comparison grid, with everything that could be measured directly."""

    kind: str
    panel: PanelFit
    width_mm: float
    height_mm: float
    frame_mm: float
    has_frame: bool
    rib_mm: float
    orders: list[int]
    symmetry_order: int
    material: np.ndarray
    inside: np.ndarray
    layers: list[tuple[float, float, np.ndarray]] = field(default_factory=list)  # sigma, weight, standardised blur

    @property
    def scale_mm(self) -> float:
        return max(self.width_mm, self.height_mm) / GRID


def _resample(reading: Reading, longest: int) -> np.ndarray:
    """Straighten the panel and sample its bounding box onto a grid; values are material fractions 0..1."""
    p = reading.panel
    w_px, h_px = _bounds_px(p)
    k = max(w_px, h_px) / longest  # source pixels per grid pixel
    ss = max(1, min(6, math.ceil(k)))
    out = (round(w_px / k) * ss, round(h_px / k) * ss)
    step = k / ss
    a = math.radians(p.angle_deg)
    ca, sa = math.cos(a) * step, math.sin(a) * step
    ox, oy = out[0] / 2, out[1] / 2
    src = Image.fromarray((reading.material * 255).astype(np.uint8))
    coeffs = (ca, -sa, p.cx - ca * ox + sa * oy, sa, ca, p.cy - sa * ox - ca * oy)
    img = src.transform(out, Image.Transform.AFFINE, coeffs, resample=Image.Resampling.BILINEAR)
    return np.asarray(img.reduce(ss) if ss > 1 else img, dtype=np.float32) / 255.0


def _bounds_px(p: PanelFit) -> tuple[float, float]:
    """Width and height of the upright panel's bounding box."""
    if p.shape == "hexagon":
        ratio = math.sqrt(3) / 2 if p.orientation == "flat_top" else 2 / math.sqrt(3)
        return p.width_px, p.width_px * ratio
    return p.width_px, p.height_px


def _standardise(img: np.ndarray, inside: np.ndarray) -> np.ndarray:
    v = img[inside]
    v = v - v.mean()
    norm = float(np.sqrt((v * v).sum()))
    return v / norm if norm > 1e-6 else np.zeros_like(v)


def _measure_frame(material: np.ndarray, envelope: np.ndarray) -> float | None:
    """Depth in pixels of the solid band along the panel edge, or None when the edge is open."""
    depth = ndimage.distance_transform_edt(np.pad(envelope, 1))[1:-1, 1:-1]
    bins = np.clip(depth, 0, 0.2 * max(material.shape)).astype(int)
    ring = depth > 0
    count = np.maximum(np.bincount(bins[ring]), 1)
    solid = np.bincount(bins[ring], weights=material[ring]) / count
    if len(solid) < 12 or solid[3:6].max() < 0.8:
        return None
    start = 3 + int(np.argmax(solid[3:6] >= 0.8))
    # The band ends where the edge falls halfway to the typical fill of the pattern inside it
    limit = (1.0 + min(0.8, float(np.median(solid[start:])))) / 2
    below = np.flatnonzero(solid[start:] < limit)
    if not len(below):
        return None
    i = start + int(below[0])
    prev, cur = solid[i - 1], solid[i]
    return i - 0.5 + (prev - limit) / max(prev - cur, 1e-6)


def _symmetry(material: np.ndarray, inner_px: float) -> tuple[int, list[int]]:
    """Return the rotational order and the repeat counts worth trying, strongest first."""
    h, w = material.shape
    n_theta, n_r = 1440, 72
    theta = np.linspace(0, 2 * np.pi, n_theta, endpoint=False)
    radius = np.linspace(0.06, 0.97, n_r) * inner_px
    blurred = ndimage.gaussian_filter(material, max(material.shape) * 0.004)
    ys = h / 2 - 0.5 + radius[:, None] * np.sin(theta)
    xs = w / 2 - 0.5 + radius[:, None] * np.cos(theta)
    polar = ndimage.map_coordinates(blurred, [ys, xs], order=1)
    polar = (polar - polar.mean(axis=1, keepdims=True)) * np.sqrt(radius)[:, None]
    power = (np.abs(np.fft.rfft(polar, axis=1)) ** 2).sum(axis=0)
    total = float(power[1:].sum())
    if total <= 1e-9:
        return 1, [8, 12, 6]
    k = np.arange(len(power))
    agreement = {n: float((power[1:] * np.cos(2 * np.pi * k[1:] / n)).sum() / total) for n in range(2, 49)}
    best = max(agreement.values())
    order = 1
    if best > 0.55:
        order = max(n for n, v in agreement.items() if v > 0.75 * best)
    waves = power[3:49].copy()
    strongest = [int(i) + 3 for i in np.argsort(-waves)[:6]]
    if order == 1:
        return 1, [8, 6, 10, 12, 5, 7]  # nothing to go by, so try the usual ones
    picks = [order, *strongest, order * 2, order // 2, 8, 12, 6]
    return order, [n for n in dict.fromkeys(picks) if 3 <= n <= 48][:6]


def _tidy(mm: float) -> float:
    """Drop the hundredths that only come from coordinates rounded in the file."""
    return round(mm, 1) if abs(mm - round(mm, 1)) < 0.025 else round(mm, 2)


def width_for_bed(panel: PanelFit, bed_mm: tuple[float, float]) -> float:
    """Largest finished width at which a panel fits the laser bed, lying or standing."""
    w_px, h_px = _bounds_px(panel)
    limit = float(PARAMETER_MAP["global.width_mm"].max_value)
    # Whole tenths, rounded down, so that later rounding never makes the panel a hair larger than the bed
    short, long = (math.floor(min(side, limit) * 10 + 1e-6) / 10 for side in sorted(bed_mm))
    mm_per_px = min(short / min(w_px, h_px), long / max(w_px, h_px))
    return math.floor(w_px * mm_per_px * 10 + 1e-6) / 10


def _finished_width(reading: Reading, width_mm: float | None, bed_mm: tuple[float, float] | None, fallback_mm: float) -> float:
    if width_mm:
        return width_mm
    if bed_mm is None:
        return reading.width_mm or fallback_mm
    largest = width_for_bed(reading.panel, bed_mm)
    return min(reading.width_mm, largest) if reading.width_mm else largest


def build_target(reading: Reading, width_mm: float) -> Target:
    """Measure one reading of the upload at the given finished width."""
    panel = reading.panel
    w_px, h_px = _bounds_px(panel)
    spec = PARAMETER_MAP["global.width_mm"]
    width = min(max(width_mm, float(spec.min_value)), float(spec.max_value))
    height = width * h_px / w_px
    if panel.shape == "rectangle" and not (float(spec.min_value) <= height <= float(spec.max_value)):
        height = min(max(height, float(spec.min_value)), float(spec.max_value))
        width = height * w_px / h_px
        if not float(spec.min_value) <= width <= float(spec.max_value):
            raise UploadError("This panel is too long and narrow for the engine (limit 1200 mm by 50 mm).")

    fine = _resample(reading, FINE)
    fh, fw = fine.shape
    upright = replace(panel, cx=fw / 2, cy=fh / 2, angle_deg=0.0, width_px=float(fw), height_px=float(fh))
    envelope = panel_mask(upright, fine.shape)
    mm = max(width, height) / FINE
    band = _measure_frame(fine, envelope)
    short = min(width, height)
    limits = PARAMETER_MAP["frame.material_width_mm"]
    frame = min(max((band or 0.0) * mm, float(limits.min_value)), float(limits.max_value), short * 0.3)

    inner = ndimage.distance_transform_edt(np.pad(envelope, 1))[1:-1, 1:-1] > frame / mm
    ribs = stroke_width_px((fine > 0.5) & inner) * mm
    inner_px = (short / 2 - frame) / mm
    order, orders = _symmetry(fine, inner_px)

    material = _resample(reading, GRID)
    gh, gw = material.shape
    small = panel_mask(replace(upright, cx=gw / 2, cy=gh / 2, width_px=float(gw), height_px=float(gh)), material.shape)
    inside = ndimage.distance_transform_edt(np.pad(small, 1))[1:-1, 1:-1]
    # Part of the frame band counts too, otherwise a frame that is too thin would not be noticed
    inside = inside > 0.4 * frame / (max(width, height) / GRID) + 0.5
    target = Target(
        kind=reading.kind,
        panel=panel,
        width_mm=_tidy(width),
        height_mm=_tidy(height),
        frame_mm=round(frame, 2),
        has_frame=band is not None,
        rib_mm=round(ribs, 2),
        orders=orders,
        symmetry_order=order,
        material=material,
        inside=inside,
    )
    for sigma, weight in BLUR_PX:
        target.layers.append((sigma, weight, _standardise(ndimage.gaussian_filter(material, sigma), inside)))
    return target


# ---------------------------------------------------------------------------
# Engine raster and score
# ---------------------------------------------------------------------------
def _draw(geom: Any, shape: tuple[int, int], px_per_mm: float) -> np.ndarray:
    """Draw polygons centred on a grid and return material fractions 0..1.

    Pillow paints every pixel a polygon's edge touches, which makes shapes half a pixel too large. Drawing
    once that way and once with the edge painted back, then averaging, removes the bias.
    """
    h, w = shape
    k = px_per_mm * 2
    polys = [g for g in getattr(geom, "geoms", [geom]) if g.geom_type == "Polygon" and not g.is_empty]
    # Larger pieces first, so a piece lying inside another one's opening is not erased
    polys.sort(key=lambda g: -g.envelope.area)
    rings = [
        (int(i == 0), (np.asarray(ring.coords)[:, :2] * k + (w - 0.5, h - 0.5)).ravel().tolist())
        for poly in polys
        for i, ring in enumerate((poly.exterior, *poly.interiors))
    ]
    total = np.zeros(shape, dtype=np.float32)
    for trim in (False, True):
        img = Image.new("L", (w * 2, h * 2), 0)
        draw = ImageDraw.Draw(img)
        for solid, xy in rings:
            draw.polygon(xy, fill=255 * solid, outline=255 * (1 - solid) if trim else None)
        total += np.asarray(img.reduce(2), dtype=np.float32)
    return total / 510.0


def score_raster(raster: np.ndarray, target: Target) -> float:
    """Correlation with the upload inside the frame, averaged over three levels of detail."""
    total = 0.0
    for sigma, weight, wanted in target.layers:
        total += weight * float(wanted @ _standardise(ndimage.gaussian_filter(raster, sigma), target.inside))
    return total


@lru_cache(maxsize=256)
def _envelope(*args: Any) -> EnvelopeResult:
    return build_envelope(*args)


class _Recorder(dict):
    """Dictionary that remembers which keys a construction reads."""

    def __init__(self, data: dict[str, Any], seen: set[str]) -> None:
        super().__init__(data)
        self.seen = seen

    def __getitem__(self, key: str) -> Any:
        self.seen.add(key)
        return super().__getitem__(key)

    def get(self, key: str, default: Any = None) -> Any:
        self.seen.add(key)
        return super().get(key, default)


def raster_for(recipe: DesignRecipe, shape: tuple[int, int]) -> np.ndarray:
    """Draw a recipe's material without the slow cutting checks, bridging, and rounding."""
    p = recipe.parameters
    env = _envelope(
        p["global.base_shape"], p["global.width_mm"], p["global.height_mm"], p["frame.material_width_mm"],
        p["frame.treatment"], p["frame.band_count"], p["frame.spacing_mm"],
        recipe.envelope_options.get("polygon_orientation", "flat_top"),
    )
    pattern, *_ = build_pattern(recipe, env, draft=False, chord_err=SEARCH_CHORD_MM)
    k = max(shape) / max(env.width_mm, env.height_mm)
    raster = _draw(pattern, shape, k)
    for extra in (env.frame_solid, _build_border_ornament(env, p, False), _apply_corner_treatment(env, p)):
        if not extra.is_empty:
            raster = np.maximum(raster, _draw(extra, shape, k))
    opening = float(p["layout.central_opening_mm"])
    if opening > 0.5 and raster[shape[0] // 2, shape[1] // 2] > 0.5:
        ys, xs = np.indices(shape)
        away = np.hypot(xs - (shape[1] - 1) / 2, ys - (shape[0] - 1) / 2) - opening * 0.5 * k
        raster = np.minimum(raster, np.clip(away + 0.5, 0.0, 1.0))
    return raster


# ---------------------------------------------------------------------------
# Candidates
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class Candidate:
    """A construction with the parameter values that differ from the measured base design."""

    reading: int
    construction: str
    variant: str | None
    values: tuple[tuple[str, Any], ...] = ()
    coefficients: tuple[tuple[str, Any], ...] = ()

    def get(self, key: str, default: Any) -> Any:
        return dict(self.values).get(key, default)

    def having(self, changes: dict[str, Any]) -> Candidate:
        return replace(self, values=tuple(sorted({**dict(self.values), **changes}.items())))


@dataclass(frozen=True)
class Measured:
    """Result of drawing one candidate."""

    score: float
    rotation_deg: float = 0.0
    rotated_score: float = -1.0
    keys: frozenset[str] = frozenset()
    reads_variant: bool = False
    seconds: float = 0.0


_WORKER: dict[str, Any] = {}


def _init_worker(targets: list[Target], base: dict[str, Any]) -> None:
    os.nice(5)  # previews and edits in the studio come first
    ensure_constructions_loaded()
    _WORKER.update(targets=targets, base=base)


def _base_parameters(target: Target, base: dict[str, Any]) -> dict[str, Any]:
    params = get_default_parameters()
    rib = PARAMETER_MAP["layout.ring_material_width_mm"]
    params.update(
        {
            "global.base_shape": target.panel.shape,
            "global.width_mm": target.width_mm,
            "global.height_mm": target.height_mm if target.panel.shape == "rectangle" else target.width_mm,
            "frame.material_width_mm": target.frame_mm,
            "frame.corner_treatment": "sharp",
            "layout.ring_material_width_mm": min(max(target.rib_mm, float(rib.min_value)), float(rib.max_value)),
            "layout.central_opening_mm": 0.0,
            "interconnect.bridge_count": 0,
        }
    )
    # Lengths follow the size of the panel, so a small panel starts with the same proportions as a large one
    k = min(target.width_mm, target.height_mm) / PRESET_WIDTH_MM
    for key in ("recursion.min_child_extent_mm", "layout.ring_spacing_mm", "curvature.wave_amplitude_mm", "frame.spacing_mm"):
        params[key] = _legal(key, float(params[key]) * k)
    params.update({key: value for key, value in base.get("parameters", {}).items() if key.startswith("mfg.") and key in params})
    return params


def _recipe_for(cand: Candidate, target: Target, base: dict[str, Any], name: str = "Recreated design") -> DesignRecipe:
    params = _base_parameters(target, base)
    params.update(dict(cand.values))
    params["motif.primary"] = cand.construction
    options = get_default_envelope_options()
    options["polygon_orientation"] = target.panel.orientation
    coefficients = dict(cand.coefficients)
    if cand.variant:
        coefficients["variant"] = cand.variant
    carried = {key: dict(base[key]) for key in ("material_profile", "export_profile") if base.get(key)}
    return DesignRecipe(
        name=name,
        preset_id=None,
        parameters=params,
        envelope_options=options,
        algorithm_coefficients=coefficients,
        **carried,
    ).normalize_and_validate()


def _best_rotation(raster: np.ndarray, target: Target) -> tuple[float, float]:
    """Rotation of the pattern that fits the upload best, judged on rings around the centre."""
    h, w = raster.shape
    reach = min(h, w) / 2 - target.frame_mm / target.scale_mm - 1
    n = 720
    theta = np.linspace(0, 2 * np.pi, n, endpoint=False)
    radius = np.linspace(0.08, 1.0, 40) * reach
    at = [h / 2 - 0.5 + radius[:, None] * np.sin(theta), w / 2 - 0.5 + radius[:, None] * np.cos(theta)]
    weight = np.sqrt(radius)[:, None]

    def rings(img: np.ndarray) -> np.ndarray:
        polar = ndimage.map_coordinates(ndimage.gaussian_filter(img, 1.8), at, order=1)
        polar = (polar - polar.mean()) * weight
        return polar / max(float(np.sqrt((polar**2).sum())), 1e-6)

    a, b = np.fft.rfft(rings(target.material), axis=1), np.fft.rfft(rings(raster), axis=1)
    corr = np.fft.irfft((a * np.conj(b)).sum(axis=0), n)
    best = int(np.flatnonzero(corr >= corr.max() - 0.004)[0])  # the smallest of equal rotations
    return best * 360.0 / n, float(corr[best] - corr[0])


def _measure(task: tuple[Candidate, bool]) -> Measured:
    """Worker: draw a candidate and score it; optionally also look for a better pattern rotation."""
    cand, explore = task
    began = time.perf_counter()
    target: Target = _WORKER["targets"][cand.reading]
    seen: set[str] = set()
    coefficient_reads: set[str] = set()
    try:
        recipe = _recipe_for(cand, target, _WORKER["base"])
        if explore:
            recipe.parameters = _Recorder(recipe.parameters, seen)
            recipe.algorithm_coefficients = _Recorder(recipe.algorithm_coefficients, coefficient_reads)
        raster = raster_for(recipe, target.material.shape)
        score = score_raster(raster, target)
        rotation, rotated = 0.0, -1.0
        if explore:
            angle, gain = _best_rotation(raster, target)
            if angle and gain > 0.02:
                turned = _recipe_for(cand.having({"global.rotation_deg": round(angle, 1)}), target, _WORKER["base"])
                rotation, rotated = round(angle, 1), score_raster(raster_for(turned, target.material.shape), target)
    except Exception:  # an odd parameter mix may break a generator; it is simply not a match
        return Measured(-1.0)
    return Measured(score, rotation, rotated, frozenset(seen), "variant" in coefficient_reads, time.perf_counter() - began)


def _legal(key: str, value: float) -> Any:
    spec = PARAMETER_MAP[key]
    value = min(max(value, float(spec.min_value)), float(spec.max_value))
    return round(value) if spec.param_type == "int" else round(value, 3)


# ---------------------------------------------------------------------------
# Search
# ---------------------------------------------------------------------------
@dataclass
class Lineage:
    """One construction being refined."""

    cand: Candidate
    score: float
    keys: frozenset[str]
    step: float = 0.5
    done: bool = False


class _Search:
    def __init__(self, pool: ProcessPoolExecutor, targets: list[Target], base: dict[str, Any], cancelled: Callable[[], bool], deadline: float) -> None:
        self.pool = pool
        self.targets = targets
        self.base = base
        self.cancelled = cancelled
        self.deadline = deadline
        self.seen: dict[Candidate, Measured] = {}
        self.cost: dict[str, float] = {}

    def late(self) -> bool:
        return time.monotonic() > self.deadline

    def measure(self, cands: Iterable[Candidate], explore: bool = False) -> dict[Candidate, Measured]:
        wanted = list(dict.fromkeys(cands))
        todo = [c for c in wanted if explore or c not in self.seen]
        # Slow constructions first, so no worker is left with a long one at the end of a round
        todo.sort(key=lambda c: -self.cost.get(c.construction, 0.0))
        for cand, result in zip(todo, self.pool.map(_measure, [(c, explore) for c in todo]), strict=True):
            if self.cancelled():
                self.pool.shutdown(wait=False, cancel_futures=True)
                raise MatchCancelled
            self.seen[cand] = result
            self.cost[cand.construction] = result.seconds
        return {c: self.seen[c] for c in wanted}

    def neighbours(self, line: Lineage, keys: frozenset[str]) -> list[tuple[dict[str, Any], Candidate]]:
        """Single-parameter changes around a candidate."""
        target = self.targets[line.cand.reading]
        params = _base_parameters(target, self.base) | dict(line.cand.values)
        shrink = min(target.width_mm, target.height_mm) / PRESET_WIDTH_MM
        out: list[tuple[dict[str, Any], Candidate]] = []
        for key in sorted(keys):
            spec, current = PARAMETER_MAP[key], params[key]
            options: list[Any]
            if spec.param_type == "enum":
                # A shape choice is settled in the coarse rounds
                options = list(spec.options) if line.step >= 0.25 else []
            elif spec.param_type == "int":
                near = [-2, -1, 1, 2] if line.step >= 0.25 else [-1, 1]
                options = [current + d for d in near]
                if key in COUNT_KEYS and line.step >= 0.25:
                    options += target.orders
            elif key == "global.rotation_deg":
                span = 30.0 * line.step
                options = [(current + d) % 360.0 for d in (-span, -span / 4, span / 4, span)]
            else:
                low, high = spec.random_range or (spec.min_value, spec.max_value)
                span = (float(high) - float(low)) * line.step * (shrink if spec.units == "mm" else 1.0)
                options = [current - span, current - span / 3, current + span / 3, current + span]
            for value in options:
                value = value if spec.param_type == "enum" else _legal(key, float(value))
                if value != current:
                    out.append(({key: value}, line.cand.having({key: value})))
        return out

    def refine(self, lines: list[Lineage], own_keys_only: bool = False) -> None:
        """One round: try every single change on every line in parallel, then the best changes together.

        The first rounds look only at what the construction itself reacts to, plus the frame and rotation.
        """
        active = [line for line in lines if not line.done]
        late_keys = set(SHARED_KEYS) - {"frame.material_width_mm", "global.rotation_deg"} if own_keys_only else set()
        options = {id(line): self.neighbours(line, line.keys - late_keys) for line in active}
        results = self.measure(c for pairs in options.values() for _, c in pairs)
        combined: dict[int, list[Candidate]] = {}
        for line in active:
            best_per_key: dict[str, tuple[float, Any]] = {}
            for change, cand in options[id(line)]:
                (key, value), score = next(iter(change.items())), results[cand].score
                if score > line.score + MIN_GAIN and score > best_per_key.get(key, (0.0, None))[0]:
                    best_per_key[key] = (score, value)
            ranked = sorted(best_per_key.items(), key=lambda kv: -kv[1][0])
            combined[id(line)] = [line.cand.having({k: v for k, (_, v) in ranked[:n]}) for n in (1, 2, 3, 5, 8) if n == 1 and ranked or len(ranked) >= n]
        results = self.measure(c for cands in combined.values() for c in cands)
        for line in active:
            best = max(combined[id(line)], key=lambda c: results[c].score, default=None)
            if best is not None and results[best].score > line.score + MIN_GAIN:
                line.cand, line.score = best, results[best].score
            elif line.step > 0.03:
                line.step /= 2.5
            else:
                line.done = True


    def polish(self, cands: list[Candidate]) -> list[Candidate]:
        """Fit the widths on the finished geometry (bridged and rounded), then prefer round numbers."""
        widths = ("layout.ring_material_width_mm", "frame.material_width_mm", "interconnect.junction_rounding_mm")
        scores = dict(zip(cands, self.pool.map(_exact_score, cands), strict=True))
        current = list(cands)
        for step in (0.6, 0.3, 0.15):
            if self.cancelled():
                raise MatchCancelled
            if self.late():
                break
            tries: dict[int, list[Candidate]] = {}
            for i, cand in enumerate(current):
                target = self.targets[cand.reading]
                params = _base_parameters(target, self.base) | dict(cand.values)
                mm = step * max(0.4, min(target.width_mm, target.height_mm) / PRESET_WIDTH_MM)
                tries[i] = [cand.having({k: _legal(k, float(params[k]) + d)}) for k in widths for d in (-mm, mm)]
                rib = widths[0]
                tries[i] += [cand.having({rib: _legal(rib, float(params[rib]) + d), widths[1]: _legal(widths[1], float(params[widths[1]]) + d)}) for d in (-mm, mm)]
            fresh = [c for c in dict.fromkeys(c for group in tries.values() for c in group) if c not in scores]
            scores.update(zip(fresh, self.pool.map(_exact_score, fresh), strict=True))
            current = [max([cand, *tries[i]], key=lambda c: scores[c]) for i, cand in enumerate(current)]
        round_ones = [_snapped(c, _base_parameters(self.targets[c.reading], self.base) | dict(c.values)) for c in current]
        fresh = [c for c in dict.fromkeys(round_ones) if c not in scores]
        scores.update(zip(fresh, self.pool.map(_exact_score, fresh), strict=True))
        return [r if scores[r] >= scores[c] - 0.004 else c for c, r in zip(current, round_ones, strict=True)]


def _seeds(targets: list[Target]) -> list[Candidate]:
    """The plain version of every construction plus the curated presets, for each reading."""
    out: list[Candidate] = []
    for i, target in enumerate(targets):
        k = min(target.width_mm, target.height_mm) / PRESET_WIDTH_MM
        for spec in list_constructions():
            out.append(Candidate(i, spec["id"], None))
        for preset in CURATED_PRESETS:
            values = {}
            for key, value in preset.recipe_overrides.items():
                if key.startswith(("mfg.", "global.", "frame.material")) or key == "motif.primary":
                    continue
                values[key] = _legal(key, float(value) * k) if PARAMETER_MAP[key].units == "mm" else value
            values.pop("layout.ring_material_width_mm", None)
            coefficients = dict(preset.algorithm_coefficients)
            variant = coefficients.pop("variant", None)
            out.append(
                Candidate(i, preset.recipe_overrides["motif.primary"], variant, tuple(sorted(values.items())), tuple(sorted(coefficients.items())))
            )
    return out


def _grid(target: Target, reading: int, construction: str, variant: str | None, keys: frozenset[str]) -> list[Candidate]:
    """Coarse grid over the parameters that change the structure of a construction."""
    grid: list[dict[str, Any]] = [{}]

    def expand(key: str, values: list[Any]) -> None:
        nonlocal grid
        legal = list(dict.fromkeys(_legal(key, v) for v in values))
        grid = [{**g, key: v} for g in grid for v in legal]

    counts = [key for key in COUNT_KEYS[:4] if key in keys]
    if counts:
        expand(counts[0], target.orders[:5] if target.symmetry_order > 1 else target.orders)
        for key in counts[1:]:
            grid = [{**g, key: g[counts[0]]} for g in grid] + [{**g, key: 8 if key != "motif.polygon_sides" else 6} for g in grid]
    if "layout.ring_count" in keys:
        expand("layout.ring_count", [2, 3, 5])
    if "recursion.max_depth" in keys:
        expand("recursion.max_depth", [1, 2, 3, 4])
    return [Candidate(reading, construction, variant).having(g) for g in grid]


def _tunable(seen: Iterable[str]) -> frozenset[str]:
    """Design parameters a construction reacts to; manufacturing limits are never included."""
    used = {k for k in seen if k in PARAMETER_MAP and not k.startswith(("mfg.", "global.", "motif.primary", "motif.secondary"))}
    used -= {"symmetry.reflection", "symmetry.alternating_rotation_deg", "interconnect.bridge_orientation", "interconnect.required_connections", "interconnect.island_handling"}
    return frozenset((used | set(SHARED_KEYS)) - set(NEVER_TUNED))


def _exact(cand: Candidate, ignore_kerf: bool = False) -> tuple[float, PipelineResult | None, DesignRecipe | None]:
    """Run the full pipeline and score the geometry that would really be cut."""
    target: Target = _WORKER["targets"][cand.reading]
    try:
        recipe = _recipe_for(cand, target, _WORKER["base"])
        if ignore_kerf:  # the laser's kerf must not change which widths fit the drawing
            recipe.parameters["mfg.kerf_mm"] = 0.0
        result = run_pipeline(recipe, draft=False, use_cache=False)
    except Exception:  # keep the other candidates
        return -1.0, None, None
    raster = _draw(result.retained_geometry, target.material.shape, 1.0 / target.scale_mm)
    return max(0.0, score_raster(raster, target)), result, recipe


def _exact_score(cand: Candidate) -> float:
    return _exact(cand, ignore_kerf=True)[0]


def _finish(cand: Candidate) -> dict[str, Any] | None:
    score, result, recipe = _exact(cand)
    if result is None or recipe is None:
        return None
    return {"score": score, "recipe": recipe.to_dict(), "preview": result.to_preview_dict()}


def _finish_copy(task: tuple[int, dict[str, Any], int]) -> dict[str, Any] | None:
    """Worker: build the design that repeats the uploaded motif itself."""
    reading, motif, order = task
    params = {"symmetry.order": order, "interconnect.junction_rounding_mm": 0.2}
    cand = Candidate(reading, UPLOADED_CONSTRUCTION, None, tuple(params.items()), (("uploaded", motif),))
    return _finish(cand)


def _copy_task(task: tuple[int, Reading, bool, dict[str, Any]]) -> TracedSector | None:
    """Worker: copy the motif of one reading."""
    i, reading, even_out, base = task
    return _copy_motif(_WORKER["targets"][i], reading, even_out, base)


def _copy_motif(target: Target, reading: Reading, even_out: bool = False, base: dict[str, Any] | None = None) -> TracedSector | None:
    material = _resample(reading, TRACE_PX)
    h, w = material.shape
    upright = replace(target.panel, cx=w / 2, cy=h / 2, angle_deg=0.0, width_px=float(w), height_px=float(h))
    crossings = None if reading.crossings is None else _resample(replace(reading, material=reading.crossings), TRACE_PX)
    half = target.width_mm / 2
    rib = _base_parameters(target, {})["layout.ring_material_width_mm"]
    return trace_sector(
        material, panel_mask(upright, material.shape), target.panel.shape, rib / half, target.frame_mm / half, target.has_frame, reading.enlarged * max(w, h) / max(_bounds_px(reading.panel)), even_out, crossings,
        thinnest=1.1 * float(_base_parameters(target, base or {})["mfg.min_bridge_width_mm"]) / half,
    )


def _snapped(cand: Candidate, params: dict[str, Any]) -> Candidate:
    """Round the fitted values to the step each control uses in the studio."""
    changes: dict[str, Any] = {}
    for key, value in dict(cand.values).items():
        spec = PARAMETER_MAP[key]
        if spec.param_type == "float" and spec.step:
            changes[key] = _legal(key, round(float(value) / float(spec.step)) * float(spec.step))
    for key in ("layout.ring_material_width_mm", "frame.material_width_mm"):
        step = float(PARAMETER_MAP[key].step or 0.1)
        changes[key] = _legal(key, round(float(params[key]) / step) * step)
    return cand.having(changes)


def match_upload(
    upload: Upload,
    width_mm: float | None = None,
    base: dict[str, Any] | None = None,
    fallback_width_mm: float = PRESET_WIDTH_MM,
    name: str = "Recreated design",
    progress: Progress | None = None,
    cancelled: Callable[[], bool] = lambda: False,
    workers: int | None = None,
    time_budget_s: float = TIME_BUDGET_S,
    alternatives: int = 3,
    bed_mm: tuple[float, float] | None = None,
) -> dict[str, Any]:
    """Find the engine recipe whose geometry is closest to the upload.

    Without `width_mm` the size stored in the file is used, or else `fallback_width_mm`. With `bed_mm`, the laser bed,
    a picture becomes as large as the bed allows, and a file's own size is only reduced when the bed is too small for it.
    `base` is the recipe whose `mfg.*` limits, material profile, and export profile are carried over.

    Returns the measured targets, the cleaned upload raster per reading, and the matches, best first. A match
    is either a construction with fitted parameters or a copy of the uploaded motif (`copy`), which comes first
    when no construction is close. Each holds a full recipe, its validated preview, and its score (0..1).
    """
    report = progress or (lambda _stage, _done: None)
    started = time.monotonic()
    report("Measuring the design", 0.05)
    targets = [build_target(r, _finished_width(r, width_mm, bed_mm, fallback_width_mm)) for r in upload.readings]
    base = base or {}
    constructions = [spec["id"] for spec in list_constructions()]
    count = workers or max(1, min(24, (os.cpu_count() or 2) - 2))

    with ProcessPoolExecutor(
        count, mp_context=multiprocessing.get_context("spawn"), initializer=_init_worker, initargs=(targets, base)
    ) as pool:
        search = _Search(pool, targets, base, cancelled, started + time_budget_s)

        # 1. Every construction as it is: shows which parameters each one reacts to
        report(f"Comparing {len(constructions)} constructions", 0.1)
        first = search.measure(_seeds(targets), explore=True)
        keys: dict[tuple[str, str | None], set[str]] = {}
        variants: dict[str, list[str | None]] = {}
        for cand, m in first.items():
            keys.setdefault((cand.construction, cand.variant), set()).update(m.keys)
            if m.reads_variant:
                variants[cand.construction] = [None, *CONSTRUCTION_REGISTRY[cand.construction].variants]

        # Keep the reading the engine explains best; two close readings both go on
        tops = [max(m.score for c, m in first.items() if c.reading == i) for i in range(len(targets))]
        keep = [i for i, top in enumerate(tops) if top >= max(tops) - 0.08]

        # 2. Coarse grid over repeat counts, rings, and depth
        report("Trying repeat counts, rings, and depth", 0.2)
        grid: list[Candidate] = []
        for construction in constructions:
            for variant in variants.get(construction, [None]):
                known = keys.get((construction, variant)) or keys.get((construction, None)) or set()
                keys.setdefault((construction, variant), set()).update(known)
                for i in keep:
                    grid += _grid(targets[i], i, construction, variant, frozenset(known))
        first = {c: m for c, m in first.items() if c.reading in keep}
        pool_results = {**first, **search.measure(grid, explore=True)}
        ranked: list[tuple[float, Candidate, Measured]] = []
        for cand, m in pool_results.items():
            ranked.append((m.score, cand, m))
            if m.rotated_score > m.score + 0.01:
                ranked.append((m.rotated_score, cand.having({"global.rotation_deg": m.rotation_deg}), m))
        ranked.sort(key=lambda r: -r[0])

        # 3. Refine the best constructions, dropping the weaker ones as the steps get finer
        lines: list[Lineage] = []
        per_kind: dict[tuple[str, str | None], int] = {}
        for score, cand, _ in ranked:
            kind = (cand.construction, cand.variant)
            if per_kind.get(kind, 0) < 2 and len(lines) < 18:
                per_kind[kind] = per_kind.get(kind, 0) + 1
                lines.append(Lineage(cand, score, _tunable(keys[kind])))
        rounds = (18, 14, 10, 8, 6, 6, 5, 5, 4, 4, 4, 4)
        for r, width in enumerate(rounds):
            if search.late() or all(line.done for line in lines):
                break
            report("Fitting parameters", 0.3 + 0.4 * r / len(rounds))
            lines = sorted(lines, key=lambda line: -line.score)[:width]
            if r >= 2:  # a clear winner does not need rivals far behind it
                lines = [line for line in lines if line.score > lines[0].score - 0.3]
            search.refine(lines, own_keys_only=r < 3)

        # 4. A second motif in the centre, when it explains something the first one does not
        lines.sort(key=lambda line: -line.score)
        if not search.late():
            report("Trying a second motif", 0.72)
            extra: list[Lineage] = []
            tries = {
                (line_no, sec, phase): line.cand.having({"motif.secondary": sec, "symmetry.phase_deg": phase})
                for line_no, line in enumerate(lines[:2])
                for sec in constructions
                for phase in (0.0, 22.5)
            }
            found = search.measure(tries.values())
            for line_no, line in enumerate(lines[:2]):
                options = [(found[c].score, sec, c) for (n, sec, _), c in tries.items() if n == line_no]
                for score, sec, cand in sorted(options, key=lambda o: -o[0])[:2]:
                    if score > line.score + 0.03:
                        both = line.keys | _tunable(keys.get((sec, None), set())) | {"symmetry.phase_deg"}
                        extra.append(Lineage(cand, score, both, step=0.25))
            lines += extra

        # 5. Finish with small steps
        lines = sorted(lines, key=lambda line: -line.score)[:5]
        for line in lines:
            line.done, line.step = False, min(line.step, 0.1)
        for r in range(10):
            if search.late() or all(line.done for line in lines):
                break
            report("Fine tuning", 0.78 + 0.14 * r / 10)
            search.refine(lines)

        report("Checking the recreated design", 0.94)
        lines.sort(key=lambda line: -line.score)
        finalists: list[Candidate] = []
        # The best line of each construction, then weaker coarse matches to fill the list
        for cand in [line.cand for line in lines] + [c for _, c, _ in ranked]:
            if cand.construction not in {f.construction for f in finalists}:
                finalists.append(cand)
            if len(finalists) >= alternatives + 1:
                break
        finalists = search.polish(finalists)
        done = [{**r, "reading": c.reading, "copy": False} for c, r in zip(finalists, pool.map(_finish, finalists), strict=True) if r]

        # 6. A copy of the motif itself, for designs no construction can draw
        report("Copying the motif", 0.97)
        if cancelled():
            raise MatchCancelled
        tasks = [(i, upload.readings[i], even, base) for i in range(len(targets)) for even in (False, True)]
        traced = [(task[0], t) for task, t in zip(tasks, pool.map(_copy_task, tasks), strict=True) if t]
        # Lines too thin to cut are offered after the solid version of the same design
        thinnest = float(_base_parameters(targets[0], base)["mfg.min_bridge_width_mm"])
        traced.sort(key=lambda item: targets[item[0]].rib_mm < thinnest)
        copies = [
            {**r, "reading": i, "copy": True, "repeats": t.orders, "evened": t.evened, "thickened": t.thickened}
            for (i, t), r in zip(traced, pool.map(_finish_copy, [(i, t.data, t.order) for i, t in traced]), strict=True)
            if r
        ]

    if not done and not copies:
        raise UploadError("The engine could not recreate this design.")
    # A design that cannot be exported is only offered first when it is clearly closer
    done.sort(key=lambda r: -(r["score"] - 0.05 * bool(r["preview"]["validation"]["hard_error_count"])))
    done = [r for r in done[:alternatives] if r["score"] > done[0]["score"] - 0.2]
    if done and done[0]["score"] >= CLOSE_SCORE:
        # The construction explains the upload, so copies of other readings would only confuse
        matches = done + [c for c in copies if c["reading"] == done[0]["reading"]]
    else:
        matches = copies + done[: 1 if copies else alternatives]
    for match in matches:
        match["recipe"]["name"] = name
    report("Done", 1.0)
    return {
        "found_in_scene": upload.found_in_scene,
        "tilt_deg": upload.tilt_deg,
        "targets": targets,
        "cleaned": {i: _resample(upload.readings[i], GRID * 2) for i in {m["reading"] for m in matches}},
        "matches": matches,
        "evaluated": len(search.seen),
        "elapsed_s": round(time.monotonic() - started, 1),
    }
