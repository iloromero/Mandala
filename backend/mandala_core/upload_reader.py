"""Turn an uploaded design (image, SVG, DXF, recipe JSON, or export ZIP) into a clean material mask.

The result is either an exact recipe (the upload was a Mandala Studio file) or one or more readings of
the picture: a boolean mask of retained material plus the outer panel shape fitted to it. A picture can be
ambiguous (cut lines or solid ribs, dark or light material), so more than one reading may be returned and
the matcher keeps the one the engine can explain best.

Uploads are untrusted: file sizes, pixel counts, and unpacked sizes are limited, and SVG files can never
load local files or network addresses.
"""

from __future__ import annotations

import io
import json
import math
import re
import warnings
import zipfile
from dataclasses import dataclass, field, replace
from typing import Any, Literal

import cairosvg
import ezdxf
import numpy as np
import shapely
from ezdxf import path as dxf_path
from ezdxf.disassemble import recursive_decompose
from PIL import Image, ImageDraw, ImageOps
from scipy import ndimage
from shapely.affinity import rotate, translate
from shapely.geometry import MultiPoint, Point, Polygon, box

from mandala_core.perspective import find_view, straighten
from mandala_core.scene_locator import (
    centred_symmetry,
    locate_design,
    rotational_symmetry,
    squeeze_of,
)
from mandala_core.weave import crossing_pixels

MAX_UPLOAD_BYTES = 25 * 1024 * 1024
MAX_IMAGE_PIXELS = 80_000_000
MAX_RECIPE_BYTES = 2 * 1024 * 1024
MAX_DXF_POINTS = 2_000_000
WORK_PX = 1400  # longest side used while reading the picture

ReadMode = Literal["auto", "dark", "light", "lines"]
IMAGE_FORMATS = ("PNG", "JPEG", "WEBP", "BMP", "GIF", "TIFF")
EIGHT = np.ones((3, 3), dtype=bool)
DXF_UNIT_MM = {1: 25.4, 2: 304.8, 4: 1.0, 5: 10.0, 6: 1000.0}


class UploadError(ValueError):
    """The upload cannot be read; the message is safe to show to the user."""


@dataclass(frozen=True)
class PanelFit:
    """Outer panel shape fitted to the silhouette, in working pixels."""

    shape: str
    orientation: str  # "flat_top" | "point_top"
    cx: float
    cy: float
    angle_deg: float  # rotation of the uploaded panel relative to the engine's upright panel
    width_px: float
    height_px: float
    overlap: float  # 0..1 agreement between the silhouette and the fitted shape
    framed: bool = True  # False when the design has a free-form edge instead of one of the panel shapes


@dataclass(frozen=True)
class Reading:
    """One interpretation of the upload."""

    kind: str  # "solid" | "reversed" | "lines" | "dark" | "light"
    material: np.ndarray
    panel: PanelFit
    width_mm: float | None = None  # physical panel width, when the file has one
    crossings: np.ndarray | None = None  # pixels that show which band passes over the other
    enlarged: float = 1.0  # working pixels per pixel of the original picture; edges are no finer than this


@dataclass
class Upload:
    """Parsed upload: an exact recipe, or one or more readings of a picture."""

    source: str
    recipe: dict[str, Any] | None = None
    readings: list[Reading] = field(default_factory=list)
    found_in_scene: bool = False  # the design was cut out of a larger picture
    tilt_deg: float | None = None  # camera tilt that was removed, or None when the photo was straight

    @property
    def has_size(self) -> bool:
        return any(r.width_mm for r in self.readings)


# ---------------------------------------------------------------------------
# File formats
# ---------------------------------------------------------------------------
def read_upload(data: bytes, filename: str = "", mode: ReadMode = "auto") -> Upload:
    """Parse upload bytes. The type is taken from the content, not from the file name."""
    if not data:
        raise UploadError("The file is empty.")
    if len(data) > MAX_UPLOAD_BYTES:
        raise UploadError(f"The file is larger than {MAX_UPLOAD_BYTES // (1024 * 1024)} MB.")

    if data[:4] == b"PK\x03\x04":
        return Upload(source="recipe", recipe=_recipe_from_zip(data))

    image = _open_image(data)
    if image is not None:
        return _read_image(image, mode)

    if data.startswith(b"AutoCAD Binary DXF"):
        raise UploadError("Binary DXF files are not supported. Save the drawing as ASCII DXF.")
    text = data.decode("utf-8-sig", errors="replace").lstrip()
    if text.startswith("{"):
        return Upload(source="recipe", recipe=_parse_recipe(text))
    if re.search(r"<svg[\s>]", text[:20_000], re.IGNORECASE):
        return _read_svg(data, text, mode)
    if filename.lower().endswith(".dxf") or re.match(r"(999\s|0\s+SECTION)", text):
        return _read_dxf(text)
    raise UploadError("This file type is not supported. Use PNG, JPG, WebP, SVG, DXF, or a Mandala Studio recipe or ZIP.")


def _parse_recipe(text: str) -> dict[str, Any]:
    try:
        data = json.loads(text)
    except (ValueError, RecursionError) as exc:
        raise UploadError("The JSON file could not be read.") from exc
    if isinstance(data, dict) and isinstance(data.get("recipe"), dict):
        data = data["recipe"]
    if not isinstance(data, dict) or not isinstance(data.get("parameters"), dict):
        raise UploadError("The JSON file is not a Mandala Studio recipe.")
    return data


def _recipe_from_zip(data: bytes) -> dict[str, Any]:
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as zf:
            info = zf.getinfo("recipe.json")
            if info.file_size > MAX_RECIPE_BYTES:
                raise UploadError("The recipe inside the ZIP is too large.")
            with zf.open(info) as fh:
                raw = fh.read(MAX_RECIPE_BYTES + 1)
    except KeyError as exc:
        raise UploadError("The ZIP has no recipe.json. Upload the SVG, DXF, or PNG from inside it.") from exc
    except (zipfile.BadZipFile, RuntimeError, NotImplementedError, OSError) as exc:
        raise UploadError("The ZIP file could not be read.") from exc
    return _parse_recipe(raw.decode("utf-8", errors="replace"))


def _open_image(data: bytes) -> Image.Image | None:
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", Image.DecompressionBombWarning)
            img = Image.open(io.BytesIO(data), formats=IMAGE_FORMATS)
    except Image.DecompressionBombError as exc:
        raise UploadError("The image has too many pixels.") from exc
    except OSError:
        return None
    if img.width * img.height > MAX_IMAGE_PIXELS:
        raise UploadError(f"The image has more than {MAX_IMAGE_PIXELS // 1_000_000} million pixels.")
    if min(img.size) < 64:
        raise UploadError("The image is too small. Use one that is at least 64 pixels on each side.")
    try:
        img.draft("RGB", (WORK_PX, WORK_PX))
        img = ImageOps.exif_transpose(img).convert("RGBA")
    except (OSError, ValueError, SyntaxError) as exc:
        raise UploadError("The image is damaged and could not be read.") from exc
    return img


def _read_image(img: Image.Image, mode: ReadMode) -> Upload:
    """Read a picture of a design, or find the design first when the picture shows more than that."""
    direct: list[Reading] = []
    problem: UploadError | None = None
    page = _shrink(img)
    enlarged = page.width / img.width
    try:
        direct = _read_picture(page, mode, enlarged=enlarged)
    except UploadError as exc:
        problem = exc
    on_page = _even_border(page)
    plain = max((_symmetry_of(r, tilted=on_page) for r in direct), default=0.0)
    clean = any(r.kind != "reversed" and r.panel.framed and r.panel.overlap > 0.97 for r in direct) and (plain > 0.6 or (plain > 0.0 and on_page))
    if not clean and any(r.kind != "reversed" and r.panel.overlap > 0.9 for r in direct):
        upload = _untilted(page, direct, mode, False, enlarged, found_in_scene=False)
        if upload.tilt_deg is not None:
            return upload
    # A round drawing that is alone on its page is the design itself. Its rings may all repeat differently, so it can
    # look less regular than the flower in its middle.
    alone = on_page and any(r.kind != "reversed" and r.panel.shape not in ("square", "rectangle") and r.panel.overlap > 0.9 for r in direct)
    if plain < 0.9 and not clean and not alone:
        on_white = Image.new("RGBA", img.size, "white")
        on_white.alpha_composite(img)
        found = locate_design(on_white, WORK_PX)
        if found is not None and found.symmetry > plain + 0.1:
            try:
                readings = _read_picture(found.image.convert("RGBA"), mode, photo=True, enlarged=found.enlarged)
                return _untilted(found.image, readings, mode, True, found.enlarged, found_in_scene=True)
            except UploadError as exc:
                problem = problem or exc
    if problem is not None:
        raise problem
    return _untilted(page, direct, mode, False, enlarged, found_in_scene=False)


def _coverage(reading: Reading) -> float:
    """Share of the design's outline that is material."""
    outline, _ = _silhouette(reading.material)
    return float(reading.material.sum()) / outline.area


def _even_border(img: Image.Image) -> bool:
    """True for a drawing on a plain page; a photo of a room has many colours along its edge."""
    rgb = np.asarray(img.convert("RGB"), dtype=np.float32)
    c = max(2, round(min(rgb.shape[:2]) * 0.01))
    edge = np.vstack([rgb[:c].reshape(-1, 3), rgb[-c:].reshape(-1, 3), rgb[:, :c].reshape(-1, 3), rgb[:, -c:].reshape(-1, 3)])
    return bool((np.abs(edge - np.median(edge, axis=0)).max(axis=1) < 30).mean() > 0.95)


def _untilted(img: Image.Image, readings: list[Reading], mode: ReadMode, photo: bool, enlarged: float, found_in_scene: bool) -> Upload:
    """Remove a camera tilt that the design's own symmetry reveals, then read the picture again."""
    upload = Upload(source="image", readings=readings, found_in_scene=found_in_scene)
    # A picture filled by its own panel is read in reverse; it has no outline that could show a tilt
    drawn = next((r for r in readings if r.kind != "reversed"), None)
    if drawn is None or (drawn.panel.shape == "rectangle" and drawn.panel.overlap > 0.985):
        return upload
    try:
        outline, _ = _silhouette(drawn.material)
        view = find_view(drawn.material, outline)
        if view is None:
            return upload
        on_white = Image.new("RGBA", img.size, "white")
        on_white.alpha_composite(img.convert("RGBA"))
        again = _read_picture(straighten(on_white, view, outline).convert("RGBA"), mode, photo=photo, enlarged=enlarged)
    except UploadError:
        return upload
    same = next((r for r in again if r.kind == drawn.kind), None)
    if same is None or abs(_coverage(same) - _coverage(drawn)) > 0.1:
        return upload  # the design was read differently afterwards, so the first reading is the safer one
    upload.readings = again
    upload.tilt_deg = round(view.tilt_deg, 1)
    return upload


def _symmetry_of(reading: Reading, tilted: bool) -> float:
    """How clearly the design repeats around its centre; with `tilted`, also when it is seen at an angle."""
    p = reading.panel
    h, w = reading.material.shape
    left, top, right, bottom = _panel_polygon(p).bounds
    if left < -0.05 * w or top < -0.05 * h or right > 1.05 * w or bottom > 1.05 * h:
        return 0.0  # the fitted panel does not even fit in the picture
    soft = ndimage.gaussian_filter(reading.material.astype(np.float32), 0.004 * max(h, w))
    straight = rotational_symmetry(soft, p.cx, p.cy, min(right - left, bottom - top) / 2)
    if not tilted or straight > 0.9 or reading.kind == "reversed":
        return straight
    outline, _ = _silhouette(reading.material)
    step = 6
    ys, xs = np.mgrid[0:h:step, 0:w:step]
    mask = shapely.contains_xy(outline, xs, ys)
    if mask.sum() < 50:
        return straight
    inside = np.argwhere(mask) * step
    cy, cx = inside.mean(axis=0)
    radius = math.sqrt(outline.area / math.pi)
    return max(straight, centred_symmetry(soft, float(cx), float(cy), radius, squeeze_of(mask)))


def _shrink(img: Image.Image) -> Image.Image:
    longest = max(img.size)
    if longest <= WORK_PX:
        if longest >= 0.7 * WORK_PX:
            return img
        # Enlarging keeps the soft edges of a small picture, which say where the true edge lies
        k = WORK_PX / longest
        return img.resize((round(img.width * k), round(img.height * k)), Image.Resampling.LANCZOS)
    k = WORK_PX / longest
    size = (max(1, round(img.width * k)), max(1, round(img.height * k)))
    # Premultiplied alpha, so colours hidden under transparent pixels do not bleed into the edges
    return img.convert("RGBa").resize(size, Image.Resampling.BOX).convert("RGBA")


def _svg_length_mm(value: str | None) -> float | None:
    m = re.fullmatch(r"\s*([0-9.]+(?:e[-+]?\d+)?)\s*(mm|cm|in)\s*", value or "", re.IGNORECASE)
    if not m:
        return None
    try:
        return float(m.group(1)) * {"mm": 1.0, "cm": 10.0, "in": 25.4}[m.group(2).lower()]
    except ValueError:
        return None


def _svg_scale(tag: str, width_px: int, height_px: int) -> tuple[float | None, float]:
    """Millimetres per drawn pixel and the physical page width, from the size and viewBox in the svg tag."""

    def attribute(name: str) -> str | None:
        m = re.search(rf"\b{name}\s*=\s*[\"']([^\"']+)", tag)
        return m.group(1) if m else None

    width, height = _svg_length_mm(attribute("width")), _svg_length_mm(attribute("height"))
    try:
        _, _, box_w, box_h = (float(v) for v in re.split(r"[\s,]+", (attribute("viewBox") or "").strip()))
        if not (width or height) or box_w <= 0 or box_h <= 0:
            raise ValueError
    except ValueError:
        return (width / width_px, width) if width else (None, 0.0)
    # The drawing keeps its proportions, so the tighter side sets the scale
    mm_per_unit = min(size / units for size, units in ((width, box_w), (height, box_h)) if size)
    px_per_unit = min(width_px / box_w, height_px / box_h)
    return mm_per_unit / px_per_unit, mm_per_unit * box_w


def _snap(measured: float, nominal: float) -> float:
    """Use the size written in the file when the measured panel fills it to within one percent."""
    return nominal if abs(measured - nominal) <= 0.01 * nominal else measured


HAIRLINE_PX = 1.2  # thinner lines fade away when the drawing is turned into pixels


def _with_visible_hairlines(text: str, tag: str) -> str:
    """The same SVG with lines of at least `HAIRLINE_PX`. Laser files often use lines of 0.01 to 0.1 mm."""
    m = re.search(r"\bviewBox\s*=\s*[\"']([^\"']+)", tag)
    try:
        _, _, box_w, box_h = (float(v) for v in re.split(r"[\s,]+", m.group(1).strip())) if m else (0.0,) * 4
    except ValueError:
        return text
    if max(box_w, box_h) <= 0:
        return text
    thinnest = HAIRLINE_PX * max(box_w, box_h) / WORK_PX

    def widened(found: re.Match[str]) -> str:
        return f"{found.group(1)}{thinnest:.4f}" if 0 < float(found.group(2)) < thinnest else found.group(0)

    # As an attribute or in a style, in the units of the drawing
    return re.sub(r"(stroke-width\s*(?:=\s*[\"']|:)\s*)(\d*\.?\d+)(?![\d.]|\s*(?:mm|cm|in|pt|pc|em|ex|%|e))(?:px)?", widened, text)


def _read_svg(data: bytes, text: str, mode: ReadMode) -> Upload:
    root = re.search(r"<svg\b[^>]*>", text, re.IGNORECASE)
    try:
        return _draw_and_read_svg(data, root, mode)
    except UploadError:
        wider = _with_visible_hairlines(text, root.group(0) if root else "")
        if wider == text:
            raise
        return _draw_and_read_svg(wider.encode(), root, mode)


def _draw_and_read_svg(data: bytes, root: re.Match[str] | None, mode: ReadMode) -> Upload:
    try:
        # unsafe=False: no entities, no local files, no network; linked resources are ignored
        size_probe = Image.open(io.BytesIO(cairosvg.svg2png(bytestring=data, unsafe=False)))
        k = WORK_PX / max(size_probe.size)
        png = cairosvg.svg2png(
            bytestring=data,
            unsafe=False,
            output_width=max(1, round(size_probe.width * k)),
            output_height=max(1, round(size_probe.height * k)),
        )
    except Exception as exc:  # cairosvg raises many unrelated types for malformed files
        raise UploadError("The SVG file could not be drawn.") from exc
    img = Image.open(io.BytesIO(png)).convert("RGBA")
    # A cut contour on the page edge would lose half its line, so leave a margin
    pad = 24
    page = Image.new("RGBA", (img.width + 2 * pad, img.height + 2 * pad), (0, 0, 0, 0))
    page.paste(img, (pad, pad))
    readings = _read_picture(page, mode, drawn=False)
    mm_per_px, page_mm = _svg_scale(root.group(0) if root else "", img.width, img.height)
    if mm_per_px:
        readings = [replace(r, width_mm=_snap(r.panel.width_px * mm_per_px, page_mm)) for r in readings]
    return Upload(source="vector", readings=readings)


def _read_dxf(text: str) -> Upload:
    try:
        doc = ezdxf.read(io.StringIO(text.replace("\r\n", "\n")))
        lines: list[np.ndarray] = []
        total = 0
        for entity in recursive_decompose(doc.modelspace()):
            if entity.dxf.get("layer", "") == "REGISTRATION":
                continue
            try:
                p = dxf_path.make_path(entity)
            except TypeError:
                continue  # text, dimensions, and other entities without an outline
            for part in p.sub_paths():
                pts = np.array([(v.x, v.y) for v in part.flattening(0.05)], dtype=np.float64)
                total += len(pts)
                if total > MAX_DXF_POINTS:
                    raise UploadError("The DXF drawing has too many points.")
                if len(pts) > 1 and np.isfinite(pts).all():
                    lines.append(pts)
    except UploadError:
        raise
    except Exception as exc:  # ezdxf raises many unrelated types for malformed files
        raise UploadError("The DXF file could not be read.") from exc
    if not lines:
        raise UploadError("The DXF file has no lines, arcs, circles, or polylines.")

    stacked = np.vstack(lines)
    lo, hi = stacked.min(axis=0), stacked.max(axis=0)
    span = float((hi - lo).max())
    if span <= 0:
        raise UploadError("The DXF drawing has no size.")
    pad = 24
    k = (WORK_PX - 2 * pad) / span
    img = Image.new("L", tuple(math.ceil(v * k) + 2 * pad for v in (hi - lo)), 0)
    draw = ImageDraw.Draw(img)
    for pts in lines:
        # CAD is Y-up; the engine and images are Y-down
        xy = np.column_stack([(pts[:, 0] - lo[0]) * k + pad, (hi[1] - pts[:, 1]) * k + pad])
        draw.line([tuple(v) for v in xy], fill=255, width=2)
    material = _material_from_lines(np.asarray(img) > 0)
    if material is None:
        raise UploadError("The DXF has no closed outline with openings inside it.")
    panel = fit_panel(material)
    unit = DXF_UNIT_MM.get(int(doc.header.get("$INSUNITS", 0)))
    width_mm = _snap(panel.width_px / k, float(hi[0] - lo[0])) * unit if unit else None
    return Upload(source="vector", readings=[Reading("lines", material, panel, width_mm)])


# ---------------------------------------------------------------------------
# Picture -> material mask
# ---------------------------------------------------------------------------
def _otsu(values: np.ndarray) -> float:
    hist, edges = np.histogram(values, bins=256)
    mids = (edges[:-1] + edges[1:]) / 2
    w0 = np.cumsum(hist)
    w1 = w0[-1] - w0
    m0 = np.cumsum(hist * mids)
    with np.errstate(divide="ignore", invalid="ignore"):
        between = w0 * w1 * (m0 / w0 - (m0[-1] - m0) / w1) ** 2
    between = np.nan_to_num(between)
    best = np.flatnonzero(between >= between.max() * (1 - 1e-9))
    return float(mids[int(best.mean())])


def stroke_width_px(mask: np.ndarray) -> float:
    """Median width of the solid parts of a mask, measured along their centre lines."""
    dist = ndimage.distance_transform_edt(np.pad(mask, 1))
    ridge = (dist > 0) & (dist == ndimage.maximum_filter(dist, 3))
    return float(np.median(2.0 * dist[ridge] - 0.8)) if ridge.any() else 0.0


def _has_bold_parts(ink: np.ndarray, width_px: float) -> bool:
    """True when much of the ink is far thicker than its typical line, as in a drawing with filled shapes."""
    bold = ndimage.binary_opening(ink, iterations=math.ceil(1.5 * width_px))
    return float(bold.sum()) > 0.2 * float(ink.sum())


def _keeps_ink(filled: np.ndarray, ink: np.ndarray) -> bool:
    """True when nearly all ink lies on the edges of the filled shapes, so that no part of the drawing got lost."""
    near = ndimage.binary_dilation(filled, EIGHT, iterations=4) & ~ndimage.binary_erosion(filled, EIGHT, iterations=4)
    return float((ink & near).sum()) > 0.9 * float(ink.sum())


def _is_ribbon(mask: np.ndarray, lines: np.ndarray) -> bool:
    """True when the lines outline one connected band of even width, such as a knot, and nothing else."""
    if ndimage.label(_drop_specks(mask, 50), EIGHT)[1] != 1:
        return False
    dist = ndimage.distance_transform_edt(np.pad(mask, 1))
    widths = 2.0 * dist[(dist > 1) & (dist == ndimage.maximum_filter(dist, 5))]
    if not widths.size:
        return False
    typical = float(np.median(widths))
    thin, wide = np.percentile(widths, [10, 90])
    if not (thin > 0.88 * typical and wide < 1.2 * typical and typical < 0.1 * max(mask.shape)):
        return False
    near = ndimage.binary_dilation(mask, EIGHT, iterations=math.ceil(stroke_width_px(lines)) + 2)
    return float((lines & near).sum()) > 0.97 * float(lines.sum())


def _drop_specks(mask: np.ndarray, min_px: int) -> np.ndarray:
    labels, n = ndimage.label(mask, EIGHT)
    if n == 0:
        return mask
    sizes = np.bincount(labels.ravel())
    sizes[0] = 0
    return (sizes >= min_px)[labels]


def _read_picture(img: Image.Image, mode: ReadMode, photo: bool = False, enlarged: float = 1.0, drawn: bool = True) -> list[Reading]:
    """Return the sensible readings of a picture, the likeliest first.

    `photo` allows for light and shade on the material itself. `drawn` is False for a vector file, whose thin lines are cuts.
    """
    rgba = np.asarray(img, dtype=np.float32)
    alpha = rgba[..., 3] / 255.0
    rgb = rgba[..., :3]
    if enlarged > 1.5:
        rgb = ndimage.gaussian_filter(rgb, (0.3 * enlarged, 0.3 * enlarged, 0))  # level out compression noise
    opaque = alpha > 0.5
    flat_ink = False
    if (~opaque).mean() > 0.01 and (alpha > 0.1).any():
        lum = rgb[alpha > 0.1].mean(axis=1)
        flat_ink = float(np.percentile(lum, 95) - np.percentile(lum, 5)) < 60
    rgb = rgb * alpha[..., None] + 255.0 * (1.0 - alpha[..., None])

    if flat_ink:
        strength = alpha  # one colour on a transparent page: the alpha channel is the drawing
    else:
        h, w = alpha.shape
        c = max(2, round(min(h, w) * 0.02))
        corners = np.vstack([rgb[ys, xs].reshape(-1, 3) for ys in (slice(0, c), slice(-c, None)) for xs in (slice(0, c), slice(-c, None))])
        page = np.median(corners, axis=0)
        difference = rgb - page
        distance = np.sqrt((difference**2).sum(axis=-1))
        if photo:
            # A light design casts a shadow darker than its wall: only count change towards the material's colour
            strong = distance > 0.5 * np.percentile(distance, 99)
            towards = difference[strong].mean(axis=0)
            length = float(np.linalg.norm(towards))
            if length > 0.7 * float(distance[strong].mean()):
                distance = np.maximum(difference @ (towards / length), 0.0)
        top = float(np.percentile(distance, 99.5))
        if top < 40:
            top = float(distance.max())  # hairlines can cover less than 0.5% of the picture
        if top < 40:
            raise UploadError("No design was found. The picture needs clear contrast between material and openings.")
        strength = np.clip(distance / top, 0.0, 1.0)
        plain_strength = strength
        if photo:
            # Compare every spot with the strongest material near it, so a shaded part of a rim is not lost
            size = max(5, round(0.045 * max(h, w)))
            nearby = ndimage.gaussian_filter(ndimage.maximum_filter(ndimage.gaussian_filter(strength, 1.5), size), size / 2)
            strength = np.clip(strength / np.maximum(nearby, 0.3), 0.0, 1.0)

    specks = max(6, round(alpha.size * 1.5e-5))
    solid = _drop_specks(strength > (0.5 if flat_ink else _otsu(strength)), specks)
    if photo and not flat_ink:
        # Faint guide lines and reflections away from the design never reach the strength of the material
        labels, count = ndimage.label(solid, EIGHT)
        if count > 1:
            reached = ndimage.maximum(plain_strength, labels, np.arange(count + 1))
            solid = solid & (reached > 0.5)[labels]
    masks: list[tuple[str, np.ndarray | None]] = []
    crossings: np.ndarray | None = None
    if mode in ("dark", "light"):
        lum = rgb.mean(axis=-1)
        dark = lum < _otsu(lum)
        masks.append((mode, _drop_specks(dark if mode == "dark" else ~dark, specks)))
    elif mode == "lines":
        masks.append(("lines", _material_from_lines(strength > 0.15)))
    else:
        labels, count = ndimage.label(solid, EIGHT)
        sizes = np.bincount(labels.ravel())[1:] if count else np.array([0])
        scattered = count >= 4 and sizes.max() < 0.6 * max(sizes.sum(), 1)
        ink_width = stroke_width_px(strength > 0.15 if flat_ink else solid) / max(alpha.shape)
        # Filled shapes next to hairlines are a drawing in black and white, not the path of a cut
        drawing = _has_bold_parts(solid, ink_width * max(alpha.shape))
        filled = _material_from_lines(strength > 0.15) if ink_width < 0.012 and not drawing else None
        if filled is not None and drawn and scattered and not _keeps_ink(filled, solid):
            filled = None
        if scattered:
            # Separate thin loops are cut lines; hair-thin ones can be nothing else
            if filled is not None:
                masks.append(("lines", filled))
            if not flat_ink and not photo and _in_one_piece(~solid):
                # The page colour itself may be the connected material, as in a panel that fills the picture.
                # A transparent page never is, and neither is a page that the drawing cuts into rings.
                masks.append(("reversed", _drop_specks(~solid, specks)))
            if drawn and filled is not None and ink_width > 0.0012:
                masks.insert(0, ("solid", solid))  # people expect to get the lines they see
            elif not masks or filled is None or ink_width > 0.003:
                masks.append(("solid", solid))
        else:
            masks.append(("solid", solid))
            # Joined thin lines are normally the material itself, unless pairs of them outline a ribbon.
            # The first try follows bands under their crossings; the last one leaves out pale fills and guide lines.
            pale = strength > 0.15
            tries = ((solid, _material_from_bands), (pale, _material_from_lines), (solid, _material_from_lines))
            for drawn, fill in tries if ink_width < 0.012 else ():
                outlined = fill(drawn)
                if outlined is not None and _is_ribbon(outlined, drawn):
                    masks.append(("lines", outlined))
                    crossings = crossing_pixels(solid, outlined, ink_width * max(alpha.shape))
                    break

    readings: list[Reading] = []
    for kind, mask in masks:
        if mask is None or not mask.any() or mask.mean() > 0.985:
            continue
        try:
            panel = fit_panel(mask)
        except UploadError:
            continue  # one reading that makes no sense must not spoil the others
        if _has_openings(mask, panel):
            shown = crossings if kind == "lines" else None
            readings.append(Reading(kind, mask, panel, crossings=shown, enlarged=max(1.0, enlarged)))
    largest = max((r.panel.width_px * r.panel.height_px for r in readings), default=0.0)
    readings = [r for r in readings if r.panel.width_px * r.panel.height_px > 0.3 * largest]
    if not readings:
        raise UploadError("No openings were found inside an outline. Try another 'Read as' option or a cleaner picture.")
    return readings


def _in_one_piece(mask: np.ndarray) -> bool:
    """True when nearly all of a mask hangs together."""
    labels, count = ndimage.label(mask)
    return count > 0 and float(np.bincount(labels.ravel())[1:].max()) > 0.9 * float(mask.sum())


def _has_openings(mask: np.ndarray, panel: PanelFit) -> bool:
    inside = panel_mask(panel, mask.shape)
    return bool(inside.any()) and 0.02 < float(mask[inside].mean()) < 0.97


def _line_depths(lines: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Label the regions between lines and count how many lines separate each one from the page."""
    reach = max(2, math.ceil(stroke_width_px(lines)) + 1)
    labels, n = ndimage.label(~lines)
    depth = np.full(n + 1, -1)
    frontier = labels == labels[0, 0]
    depth[labels[0, 0]] = 0
    for level in range(1, 12):
        near = np.unique(labels[ndimage.binary_dilation(frontier, EIGHT, iterations=reach)])
        fresh = [i for i in near if i and depth[i] < 0]
        if not fresh:
            break
        depth[fresh] = level
        frontier = np.isin(labels, fresh)
    return labels, depth


def _material_from_lines(lines: np.ndarray) -> np.ndarray | None:
    """Fill a cut-line drawing: regions an odd number of lines away from the page are material."""
    lines = np.pad(lines, 3)
    labels, depth = _line_depths(lines)
    odd = (depth % 2 == 1) & (depth > 0)
    if not odd.any():
        return None
    return _split_lines(lines, odd[labels])[3:-3, 3:-3]


def _material_from_bands(lines: np.ndarray) -> np.ndarray | None:
    """Fill outlined bands that pass over and under each other, recognised by their constant width.

    Counting lines from the page goes wrong where a band disappears under another one. A piece of band is as wide
    at its ends as in its middle, while the openings between bands taper.
    """
    lines = np.pad(lines, 3)
    labels, depth = _line_depths(lines)
    count = len(depth)
    areas = np.bincount(labels.ravel(), minlength=count).astype(np.float64)
    inside = ndimage.distance_transform_edt(~lines)
    widths = 2.0 * ndimage.maximum(inside, labels, np.arange(count))
    ridge = (inside > 1) & (inside == ndimage.maximum_filter(inside, 5))
    owner, across = labels[ridge], 2.0 * inside[ridge]
    on_ridge = np.unique(owner)
    typical, steady = np.zeros(count), np.zeros(count)
    typical[on_ridge] = ndimage.median(across, owner, on_ridge)
    # Share of the centre line where the piece has its typical width; pointed tips are a small exception
    steady[on_ridge] = ndimage.mean(np.abs(across - typical[owner]) < 0.12 * typical[owner], owner, on_ridge)
    page = labels[0, 0]
    candidates = [i for i in range(1, count) if i != page and areas[i] > 30]
    even = {i for i in candidates if steady[i] > 0.65 and areas[i] > 2.0 * typical[i] ** 2}
    if not even:
        return None

    def alike(width: float) -> list[int]:
        return [i for i in candidates if 0.86 * width < (typical[i] if i in even else widths[i]) < 1.14 * width]

    # Try the widths that elongated pieces share, the one covering most area first
    order = sorted(even, key=lambda i: -sum(areas[j] for j in alike(typical[i]) if j in even))
    tried: list[float] = []
    for first in order:
        width = float(typical[first])
        if len(tried) >= 6 or any(abs(width - w) < 0.1 * w for w in tried):
            continue
        tried.append(width)
        chosen = np.zeros(count, dtype=bool)
        for i in alike(width):
            # Short pieces between two crossings have no clear length; for those the number of lines decides
            chosen[i] = i in even or (areas[i] < 2.5 * width**2 and depth[i] % 2 == 1)
        mask = _split_lines(lines, chosen[labels])[3:-3, 3:-3]
        if _is_ribbon(mask, lines[3:-3, 3:-3]):
            return mask
    return None


def _split_lines(lines: np.ndarray, material: np.ndarray) -> np.ndarray:
    """Split every line along its middle: each line pixel joins the side it is closer to."""
    region = material & ~lines
    other = ~region & ~lines
    to_region = ndimage.distance_transform_edt(~region)
    to_other = ndimage.distance_transform_edt(~other)
    checker = np.indices(lines.shape).sum(axis=0) % 2 == 0
    middle = np.isclose(to_region, to_other) & checker
    return region | (lines & ((to_region < to_other - 1e-6) | middle))


# ---------------------------------------------------------------------------
# Outer panel shape
# ---------------------------------------------------------------------------
def _panel_polygon(panel: PanelFit) -> Polygon:
    w, h = panel.width_px, panel.height_px
    if panel.shape == "circle":
        poly = Point(0, 0).buffer(w / 2, quad_segs=48)
    elif panel.shape in ("square", "rectangle"):
        poly = box(-w / 2, -h / 2, w / 2, h / 2)
    else:
        n = 6 if panel.shape == "hexagon" else 8
        vertex_first = panel.orientation == ("flat_top" if n == 6 else "point_top")
        radius = w / 2 if vertex_first else w / 2 / math.cos(math.pi / n)
        start = 0.0 if vertex_first else math.pi / n
        poly = Polygon([(radius * math.cos(start + 2 * math.pi * i / n), radius * math.sin(start + 2 * math.pi * i / n)) for i in range(n)])
    return translate(rotate(poly, panel.angle_deg, origin=(0, 0)), panel.cx, panel.cy)


def panel_mask(panel: PanelFit, shape: tuple[int, int]) -> np.ndarray:
    img = Image.new("L", (shape[1], shape[0]), 0)
    ImageDraw.Draw(img).polygon([tuple(v) for v in _panel_polygon(panel).exterior.coords], fill=1)
    return np.asarray(img) > 0


def _silhouette(material: np.ndarray) -> tuple[Polygon, float]:
    """Convex outline of the design and how much of it is filled; captions beside the design are ignored."""
    filled = ndimage.binary_fill_holes(np.pad(material, 1))[1:-1, 1:-1]
    labels, n = ndimage.label(filled, EIGHT)
    if n == 0:
        raise UploadError("No design was found in the file.")
    sizes = np.bincount(labels.ravel())
    sizes[0] = 0

    def hull(mask: np.ndarray) -> Any:
        edge = mask & ~ndimage.binary_erosion(mask)
        ys, xs = np.nonzero(edge)
        corners = np.concatenate([np.column_stack([xs + dx, ys + dy]) for dx in (0, 1) for dy in (0, 1)])
        return MultiPoint(corners).convex_hull

    outline, area = hull(labels == int(sizes.argmax())), float(sizes.max())
    whole = hull(filled)
    # One connected design wins; loose petals without a frame need the hull of everything
    # Loose petals all around the design belong to it; a caption below it would move the centre
    (x0, y0, x1, y1), (x2, y2, x3, y3) = outline.bounds, whole.bounds
    off = math.hypot(x0 + x1 - x2 - x3, y0 + y1 - y2 - y3) / 2 / math.sqrt(whole.area)
    round_whole = 4 * math.pi * whole.area > 0.97 * whole.length**2
    if off < 0.02 and round_whole and outline.area < 0.97 * whole.area:
        outline, area = whole, float(filled.sum())
    elif area < 0.55 * whole.area and (area < 0.75 * outline.area or outline.area < 0.4 * whole.area):
        outline, area = whole, float(filled.sum())
    if not isinstance(outline, Polygon) or outline.area < 400:
        raise UploadError("No design was found in the file.")
    return outline, area / outline.area


def _fold(angle: float, period: float) -> float:
    """Fold an angle into (-period/2, period/2], and read less than one degree as level."""
    folded = (angle + period / 2) % period - period / 2
    return 0.0 if abs(folded) < 1.0 else round(folded, 2)


def fit_panel(material: np.ndarray) -> PanelFit:
    """Fit the five supported panel shapes, at any rotation, and return the best one."""
    hull, filled = _silhouette(material)
    cx, cy = hull.centroid.x, hull.centroid.y
    framed = filled > 0.93
    fits: list[PanelFit] = []

    def add(shape: str, orientation: str, x: float, y: float, angle: float, w: float, h: float) -> None:
        panel = PanelFit(shape, orientation, x, y, angle, w, h, 0.0)
        poly = _panel_polygon(panel)
        overlap = poly.intersection(hull).area / poly.union(hull).area
        fits.append(PanelFit(shape, orientation, x, y, angle, w, h, round(overlap, 4), framed))

    diameter = 2.0 * math.sqrt(hull.area / math.pi)
    add("circle", "flat_top", cx, cy, 0.0, diameter, diameter)

    rect = shapely.oriented_envelope(hull)
    if isinstance(rect, Polygon):
        pts = list(rect.exterior.coords)
        a = (pts[1][0] - pts[0][0], pts[1][1] - pts[0][1])
        b = (pts[2][0] - pts[1][0], pts[2][1] - pts[1][1])
        if abs(a[0]) * math.hypot(*b) < abs(b[0]) * math.hypot(*a):
            a, b = b, a  # a is the side closest to horizontal
        w, h = math.hypot(*a), math.hypot(*b)
        rx, ry = rect.centroid.x, rect.centroid.y
        tilt = math.degrees(math.atan2(a[1], a[0]))
        if max(w, h) / min(w, h) < 1.03:
            side = math.sqrt(w * h)
            add("square", "flat_top", rx, ry, _fold(tilt, 90.0), side, side)
        else:
            add("rectangle", "flat_top", rx, ry, _fold(tilt, 180.0), w, h)

    edge = np.array([hull.exterior.interpolate(t, normalized=True).coords[0] for t in np.linspace(0, 1, 1440, endpoint=False)])
    theta = np.arctan2(edge[:, 1] - cy, edge[:, 0] - cx)
    radius = np.hypot(edge[:, 0] - cx, edge[:, 1] - cy)
    for shape, n in (("hexagon", 6), ("octagon", 8)):
        phase = np.angle(np.sum(radius * np.exp(1j * n * theta)))
        vertex = math.degrees(phase) / n  # direction of one corner
        circum = math.sqrt(hull.area / (0.5 * n * math.sin(2 * math.pi / n)))
        step = 360.0 / n
        at_zero, at_half = _fold(vertex, step), _fold(vertex - step / 2, step)
        on_axis = abs(at_zero) <= abs(at_half)
        orientation = "flat_top" if on_axis == (n == 6) else "point_top"
        width = 2 * circum if on_axis else 2 * circum * math.cos(math.pi / n)
        add(shape, orientation, cx, cy, at_zero if on_axis else at_half, width, width)

    best = max(fits, key=lambda f: f.overlap)
    if filled < 0.985 and (best.shape == "circle" or best.overlap < 0.985):
        framed = False  # lobes or petals around the edge, not a rim; a tight panel would cut into them
    minx, miny, maxx, maxy = hull.bounds
    if not framed and max(maxx - minx, maxy - miny) < 1.15 * min(maxx - minx, maxy - miny):
        # A flower-shaped edge: the engine's closest panel is the circle through its tips
        tips = shapely.minimum_bounding_circle(hull)
        fits.clear()
        add("circle", "flat_top", tips.centroid.x, tips.centroid.y, 0.0, tips.bounds[2] - tips.bounds[0], tips.bounds[2] - tips.bounds[0])
    return max(fits, key=lambda f: f.overlap)
