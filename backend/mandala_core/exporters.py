"""Verified vector & raster exporters: SVG, DXF (ezdxf), PNG (CairoSVG + Pillow tiling), and ZIP bundles."""

from __future__ import annotations

import hashlib
import io
import json
import math
import zipfile
from typing import Any, Sequence

import cairosvg
import ezdxf
from PIL import Image
from shapely.geometry import Polygon

from mandala_core.manifest import ENGINE_MANIFEST, ROUNDING_GRID_MM
from mandala_core.manufacturing import build_calibration_coupon
from mandala_core.primitives import ContourPath

WEAVE_COLOR = "#0000ff"
MAX_PNG_PIXELS = 64_000_000
Bounds = tuple[float, float, float, float]


class PngSizeError(ValueError):
    """The requested raster exceeds the per-image memory budget."""


def export_bounds(bounds: Bounds, contours: Sequence[ContourPath], stroke: float) -> Bounds:
    """Preserve the nominal page unless compensation pushes a cut outside it."""
    left, top, right, bottom = bounds
    for contour in contours:
        if not contour.is_exterior:
            continue
        if contour.exact_circle:
            x, y, radius = contour.exact_circle
            points = ((x - radius, y - radius), (x + radius, y + radius))
        else:
            points = contour.points
        for x, y in points:
            left, right = min(left, x), max(right, x)
            top, bottom = min(top, y), max(bottom, y)
    # Snapping vertices to the engine grid can move a nominal edge by half a grid cell.
    if all(abs(edge - nominal) <= ROUNDING_GRID_MM
           for edge, nominal in zip((left, top, right, bottom), bounds, strict=True)):
        return bounds
    pad = stroke / 2
    return left - pad, top - pad, right + pad, bottom + pad



def _contour_to_svg_path_d(c: ContourPath) -> str:
    if not c.points:
        return ""
    coords = " ".join(f"{x:.4f},{y:.4f}" for x, y in c.points)
    return f"M{coords}Z"


def export_svg(
    contours: Sequence[ContourPath],
    bounds_mm: tuple[float, float, float, float],
    stroke_width_mm: float = 0.2,
    diagnostic: bool = False,
    weave_lines: Sequence[Sequence[tuple[float, float]]] = (),
    weave_color: str = WEAVE_COLOR,
) -> str:
    """Export standalone laser-cut SVG in mm.

    - Physical width/height in mm, matching viewBox
    - Black #000000 contours, fill="none", transparent background
    - Exact <circle> elements where unmodified circular primitives exist
    - Inner contours first (<g id="Openings">), exterior last (<g id="Perimeter">)
    - Baked coordinates, zero raster/CSS/labels/hidden marks
    - Optional crossing lines in their own blue <g id="Weave"> group: marks to engrave, not cuts
    """
    minx, miny, maxx, maxy = export_bounds(bounds_mm, contours, stroke_width_mm)
    width = maxx - minx
    height = maxy - miny
    stroke_color = "#cc0000" if diagnostic else "#000000"

    inners = [c for c in contours if not c.is_exterior]
    outers = [c for c in contours if c.is_exterior]

    lines = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        (
            f'<svg xmlns="http://www.w3.org/2000/svg" '
            f'width="{width:.4f}mm" height="{height:.4f}mm" '
            f'viewBox="{minx:.4f} {miny:.4f} {width:.4f} {height:.4f}" '
            f'stroke="{stroke_color}" stroke-width="{stroke_width_mm:.4f}" '
            f'stroke-linejoin="round" stroke-linecap="round" fill="none">'
        ),
        '  <g id="Openings">',
    ]

    for c in inners:
        if c.exact_circle is not None:
            cx, cy, r = c.exact_circle
            lines.append(f'    <circle id="{c.contour_id}" cx="{cx:.4f}" cy="{cy:.4f}" r="{r:.4f}"/>')
        else:
            lines.append(f'    <path id="{c.contour_id}" d="{_contour_to_svg_path_d(c)}"/>')

    lines.append("  </g>")
    lines.append('  <g id="Perimeter">')
    for c in outers:
        if c.exact_circle is not None:
            cx, cy, r = c.exact_circle
            lines.append(f'    <circle id="{c.contour_id}" cx="{cx:.4f}" cy="{cy:.4f}" r="{r:.4f}"/>')
        else:
            lines.append(f'    <path id="{c.contour_id}" d="{_contour_to_svg_path_d(c)}"/>')

    lines.append("  </g>")
    if weave_lines:
        lines.append(f'  <g id="Weave" stroke="{weave_color}">')
        for line in weave_lines:
            lines.append(f'    <path d="M{" ".join(f"{x:.4f},{y:.4f}" for x, y in line)}"/>')
        lines.append("  </g>")
    lines.append("</svg>")
    return "\n".join(lines) + "\n"


def export_material_svg(
    contours: Sequence[ContourPath],
    bounds_mm: tuple[float, float, float, float],
    fill_color: str = "#2f2433",
    pad_mm: float = 4.0,
) -> str:
    """Export filled retained-material preview SVG (even-odd fill rule)."""
    minx, miny, maxx, maxy = bounds_mm
    vx = minx - pad_mm
    vy = miny - pad_mm
    vw = (maxx - minx) + 2.0 * pad_mm
    vh = (maxy - miny) + 2.0 * pad_mm
    combined_d = "".join(_contour_to_svg_path_d(c) for c in contours)
    return (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{vw:.4f}mm" height="{vh:.4f}mm" '
        f'viewBox="{vx:.4f} {vy:.4f} {vw:.4f} {vh:.4f}">\n'
        f'  <path fill="{fill_color}" fill-rule="evenodd" d="{combined_d}"/>\n'
        "</svg>\n"
    )


def _is_hole(contour: ContourPath, hole: tuple[float, float, float]) -> bool:
    """True when a contour is the outline of this alignment hole."""
    x, y, r = hole
    return all(abs(math.hypot(px - x, py - y) - r) < 0.05 for px, py in contour.points)


def export_dxf(
    contours: Sequence[ContourPath],
    profile: str = "modern",
    registration_holes: Sequence[tuple[float, float, float]] | None = None,
    weave_lines: Sequence[Sequence[tuple[float, float]]] = (),
) -> bytes:
    """Export modern ASCII DXF in millimeters ($INSUNITS=4, 1:1 modelspace).

    Maps SVG Y-down to CAD Y-up exactly once (y_cad = -y_svg), preserving shared origin.
    Uses CUT_INNER, CUT_OUTER, and optional REGISTRATION and WEAVE layers. WEAVE holds marks to engrave, not cuts.
    """
    dxf_version = "R2010" if profile == "modern" else "R2000"
    doc = ezdxf.new(dxfversion=dxf_version)
    doc.header["$INSUNITS"] = 4  # Millimeters
    doc.header["$MEASUREMENT"] = 1  # Metric

    doc.layers.add("CUT_INNER", color=1)  # Red
    doc.layers.add("CUT_OUTER", color=7)  # White/Black
    if registration_holes:
        doc.layers.add("REGISTRATION", color=3)  # Green

    msp = doc.modelspace()

    for c in contours:
        if not c.is_exterior and any(_is_hole(c, hole) for hole in registration_holes or ()):
            continue  # drawn once, as a circle on the REGISTRATION layer
        layer = "CUT_OUTER" if c.is_exterior else "CUT_INNER"
        if profile == "modern" and c.exact_circle is not None:
            cx, cy, r = c.exact_circle
            msp.add_circle(center=(cx, -cy), radius=r, dxfattribs={"layer": layer})
        else:
            cad_pts = [(x, -y) for x, y in c.points]
            if len(cad_pts) >= 3:
                msp.add_lwpolyline(cad_pts, close=True, dxfattribs={"layer": layer})

    if registration_holes:
        for cx, cy, r in registration_holes:
            msp.add_circle(center=(cx, -cy), radius=r, dxfattribs={"layer": "REGISTRATION"})

    if weave_lines:
        doc.layers.add("WEAVE", color=5)  # Blue
        for line in weave_lines:
            msp.add_lwpolyline([(x, -y) for x, y in line], dxfattribs={"layer": "WEAVE"})

    buf = io.StringIO()
    doc.write(buf)
    return buf.getvalue().encode("utf-8")


def audit_dxf_bytes(dxf_bytes: bytes) -> dict[str, Any]:
    """Independently reopen a DXF file, audit it, reconstruct closed loops, and return metrics."""
    stream = io.StringIO(dxf_bytes.decode("utf-8"))
    doc = ezdxf.read(stream)
    auditor = doc.audit()
    msp = doc.modelspace()

    insunits = int(doc.header.get("$INSUNITS", 0))
    inner_count = 0
    outer_count = 0
    reg_count = 0
    minx = float("inf")
    miny = float("inf")
    maxx = float("-inf")
    maxy = float("-inf")
    outer_area = 0.0
    inner_area = 0.0

    for entity in msp:
        layer = entity.dxf.layer
        etype = entity.dxftype()
        if etype == "CIRCLE":
            cx, cy = float(entity.dxf.center.x), float(entity.dxf.center.y)
            r = float(entity.dxf.radius)
            minx, maxx = min(minx, cx - r), max(maxx, cx + r)
            miny, maxy = min(miny, cy - r), max(maxy, cy + r)
            area = math.pi * r * r
        elif etype == "LWPOLYLINE":
            pts = [(float(p[0]), float(p[1])) for p in entity.get_points("xy")]
            if not entity.closed or len(pts) < 3:
                continue
            xs = [p[0] for p in pts]
            ys = [p[1] for p in pts]
            minx, maxx = min(minx, min(xs)), max(maxx, max(xs))
            miny, maxy = min(miny, min(ys)), max(maxy, max(ys))
            area = float(Polygon(pts).area)
        else:
            continue

        if layer == "CUT_OUTER":
            outer_count += 1
            outer_area += area
        elif layer == "CUT_INNER":
            inner_count += 1
            inner_area += area
        elif layer == "REGISTRATION":
            reg_count += 1

    return {
        "valid": not auditor.has_errors,
        "error_count": len(auditor.errors),
        "insunits": insunits,
        "inner_loops": inner_count,
        "outer_loops": outer_count,
        "registration_holes": reg_count,
        "bounds_mm": [round(minx, 4), round(miny, 4), round(maxx, 4), round(maxy, 4)]
        if minx < float("inf")
        else None,
        "width_mm": round(maxx - minx, 4) if minx < float("inf") else 0.0,
        "height_mm": round(maxy - miny, 4) if miny < float("inf") else 0.0,
        "retained_area_mm2": round(max(0.0, outer_area - inner_area), 3),
    }


def export_png(
    contours: Sequence[ContourPath],
    bounds_mm: tuple[float, float, float, float],
    mode: str = "material",  # "contour" | "material"
    dpi: int = 300,
    background: str = "transparent",  # "transparent" | "white" | "#rrggbb"
    fill_color: str = "#2f2433",
    custom_width_px: int | None = None,
    custom_height_px: int | None = None,
    stroke_width_mm: float = 0.25,
    weave_lines: Sequence[Sequence[tuple[float, float]]] = (),
) -> bytes:
    """Render PNG from approved geometry at exact physical DPI (e.g. 12 in @ 300 DPI = 3600 px)."""
    bounds_mm = export_bounds(bounds_mm, contours, stroke_width_mm)
    minx, miny, maxx, maxy = bounds_mm
    width_mm = maxx - minx
    height_mm = maxy - miny

    if custom_width_px and custom_height_px:
        out_w, out_h = int(custom_width_px), int(custom_height_px)
    else:
        out_w = max(16, int(round((width_mm / 25.4) * dpi)))
        out_h = max(16, int(round((height_mm / 25.4) * dpi)))

    if out_w <= 0 or out_h <= 0 or out_w * out_h > MAX_PNG_PIXELS:
        raise PngSizeError(
            f"Requested PNG is {out_w} × {out_h} pixels. Choose a lower DPI or smaller dimensions "
            f"to stay within {MAX_PNG_PIXELS:,} pixels."
        )

    if mode == "contour":
        svg_str = export_svg(contours, bounds_mm, stroke_width_mm=stroke_width_mm, weave_lines=weave_lines, weave_color="#000000")
    else:
        svg_str = export_material_svg(contours, bounds_mm, fill_color=fill_color, pad_mm=0.0)

    bg_color = None if background == "transparent" else ("#ffffff" if background == "white" else background)

    # Tiled rendering guard for very large outputs (> 4096 px per side) to cap peak RAM
    max_single_px = 4096
    if out_w <= max_single_px and out_h <= max_single_px:
        return cairosvg.svg2png(
            bytestring=svg_str.encode("utf-8"),
            output_width=out_w,
            output_height=out_h,
            background_color=bg_color,
        )

    # Map integer pixel edges to the page, including partial tiles at the far edges.
    canvas = Image.new("RGBA", (out_w, out_h), (0, 0, 0, 0))
    for py in range(0, out_h, max_single_px):
        for px in range(0, out_w, max_single_px):
            tile_w = min(max_single_px, out_w - px)
            tile_h = min(max_single_px, out_h - py)
            x0 = minx + px * width_mm / out_w
            y0 = miny + py * height_mm / out_h
            tw_mm = tile_w * width_mm / out_w
            th_mm = tile_h * height_mm / out_h
            tile_svg = svg_str.replace(
                f'viewBox="{minx:.4f} {miny:.4f} {width_mm:.4f} {height_mm:.4f}"',
                f'viewBox="{x0:.4f} {y0:.4f} {tw_mm:.4f} {th_mm:.4f}"',
            )
            tile_bytes = cairosvg.svg2png(
                bytestring=tile_svg.encode("utf-8"),
                output_width=tile_w,
                output_height=tile_h,
                background_color=bg_color,
            )
            tile_img = Image.open(io.BytesIO(tile_bytes)).convert("RGBA")
            canvas.paste(tile_img, (px, py))

    out_buf = io.BytesIO()
    canvas.save(out_buf, format="PNG")
    return out_buf.getvalue()


def export_zip_bundle(
    project_slug: str,
    recipe_dict: dict[str, Any],
    layers_data: Sequence[dict[str, Any]],
    bounds_mm: tuple[float, float, float, float],
    validation_summary: dict[str, Any],
    stroke_width_mm: float = 0.2,
    dxf_profile: str = "modern",
    png_dpi: int = 150,
) -> bytes:
    """Create complete manufacturing ZIP bundle with per-format folders, checksums, and scale-check sample."""
    buf = io.BytesIO()
    checksums: dict[str, str] = {}
    bounds_mm = export_bounds(bounds_mm, [c for layer in layers_data for c in layer["contours"]], stroke_width_mm)

    def _add_file(zf: zipfile.ZipFile, arcname: str, data: bytes) -> None:
        zf.writestr(arcname, data)
        checksums[arcname] = hashlib.sha256(data).hexdigest()

    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for idx, layer in enumerate(layers_data, start=1):
            contours: Sequence[ContourPath] = layer["contours"]
            reg_holes = layer.get("registration_holes")
            fill_color = layer.get("color", "#2f2433")
            prefix = f"layer-{idx:02d}-{project_slug}"

            weave = layer.get("weave_lines", ())
            svg_bytes = export_svg(contours, bounds_mm, stroke_width_mm=stroke_width_mm, weave_lines=weave).encode("utf-8")
            dxf_bytes = export_dxf(contours, profile=dxf_profile, registration_holes=reg_holes, weave_lines=weave)
            png_bytes = export_png(contours, bounds_mm, mode="material", dpi=png_dpi, fill_color=fill_color)

            _add_file(zf, f"svg/{prefix}.svg", svg_bytes)
            _add_file(zf, f"dxf/{prefix}.dxf", dxf_bytes)
            _add_file(zf, f"png/{prefix}-preview.png", png_bytes)

        # Separate scale-check sample (50 x 30 mm rectangle with 20 x 10 mm hole)
        coupon_poly, coupon_contours = build_calibration_coupon()
        coupon_svg = export_svg(coupon_contours, coupon_poly.bounds, stroke_width_mm=0.2).encode("utf-8")
        _add_file(zf, "calibration/scale-check-50x30mm.svg", coupon_svg)

        _add_file(zf, "recipe.json", json.dumps(recipe_dict, indent=2).encode("utf-8"))
        _add_file(zf, "manifest.json", json.dumps(ENGINE_MANIFEST, indent=2).encode("utf-8"))
        _add_file(zf, "validation_report.json", json.dumps(validation_summary, indent=2).encode("utf-8"))

        cam_readme = (
            f"Mandala Studio Export Bundle — {project_slug}\n"
            "====================================================\n"
            f"Units: Millimeters (mm) — DXF $INSUNITS=4, 1:1 scale\n"
            f"Origin: Shared (0, 0) across all {len(layers_data)} layer(s)\n"
            f"Kerf Compensation Mode: {recipe_dict.get('parameters', {}).get('mfg.kerf_compensation', 'external_cam')}\n"
            f"Measured Full Kerf: {recipe_dict.get('parameters', {}).get('mfg.kerf_mm', 0.0)} mm\n\n"
            "IMPORTANT CAM & FABRICATION NOTES:\n"
            "1. Confirm physical scale using calibration/scale-check-50x30mm.svg before cutting.\n"
            "2. CAM software may reorder cut paths; verify CUT_INNER cuts before CUT_OUTER.\n"
            "3. Avoid duplicate kerf compensation: if kerf_compensation is 'internal_engine', disable kerf offset in CAM.\n"
            "4. All layers share identical coordinates; do NOT auto-center individual layers.\n"
        ).encode("utf-8")
        _add_file(zf, "CAM-README.txt", cam_readme)

        checksum_lines = "\n".join(f"{digest}  {name}" for name, digest in sorted(checksums.items())) + "\n"
        zf.writestr("checksums.sha256", checksum_lines.encode("utf-8"))

    return buf.getvalue()
