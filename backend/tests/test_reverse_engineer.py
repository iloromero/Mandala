"""Uploading a design: reading files safely, measuring them, and recreating them as engine parameters."""

from __future__ import annotations

import io
import json
import math
import time
import zipfile

import numpy as np
import pytest
from fastapi.testclient import TestClient
from PIL import Image, ImageDraw
from scipy import ndimage
from shapely.geometry import Point

import mandala_api.main as api_main
from mandala_api.ai_adapter import _verified_alert_repair
from mandala_api.main import app
from mandala_api.match_jobs import MatchJobs, QueueFull
from mandala_api.routers.reverse_engineer import _size_note, _width_source
from mandala_api.storage import ProjectStore
from mandala_core.envelopes import build_envelope
from mandala_core.exporters import audit_dxf_bytes, export_dxf, export_png, export_svg
from mandala_core.multilayer import build_multilayer_stack
from mandala_core.pipeline import PipelineResult, run_pipeline
from mandala_core.presets import get_preset_recipe
from mandala_core.recipe import DesignRecipe, RecipeValidationError
from mandala_core.registry import PARAMETER_MAP
from mandala_core.reverse_engineer import (
    _WORKER,
    _copy_motif,
    _finish_copy,
    _finished_width,
    _init_worker,
    _tunable,
    build_target,
    raster_for,
    score_raster,
)
from mandala_core.upload_reader import UploadError, read_upload


def _design(preset_id: str) -> tuple[DesignRecipe, PipelineResult]:
    recipe = get_preset_recipe(preset_id)
    return recipe, run_pipeline(recipe, draft=False)


def _as_file(result: PipelineResult, fmt: str) -> bytes:
    bounds = result.envelope.bounding_box_mm
    if fmt == "png":
        return export_png(result.contours, bounds, dpi=100, background="white")
    if fmt == "svg":
        return export_svg(result.contours, bounds).encode()
    return export_dxf(result.contours)


# ---------------------------------------------------------------------------
# Reading and measuring
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("preset_id", ["stella", "compass_12", "rect_botanical_2to1", "hex_honeycomb_snowflake", "oct_star_lattice"])
@pytest.mark.parametrize("fmt", ["png", "svg", "dxf"])
def test_upload_measurements_match_the_design(preset_id: str, fmt: str):
    recipe, result = _design(preset_id)
    upload = read_upload(_as_file(result, fmt), f"design.{fmt}")
    width = recipe.parameters["global.width_mm"]
    assert upload.has_size == (fmt != "png")  # pictures carry no physical size
    # A picture can be read in more than one way; the search keeps the reading that explains it best
    targets = [build_target(r, r.width_mm or width) for r in upload.readings]
    target = max(targets, key=lambda t: score_raster(raster_for(recipe, t.material.shape), t) if t.panel.shape == recipe.parameters["global.base_shape"] else -1)
    assert target.panel.shape == recipe.parameters["global.base_shape"]
    assert target.panel.angle_deg == 0.0
    assert target.width_mm == pytest.approx(width, abs=0.1)
    assert target.height_mm == pytest.approx(result.envelope.height_mm, rel=0.005)
    solid = target.material.sum() * target.scale_mm**2 / result.envelope.outer_polygon.area
    true = result.retained_geometry.area / result.envelope.outer_polygon.area
    assert solid == pytest.approx(true, abs=0.01)
    # The recipe that made the design must score as a near-perfect match of its own export
    assert score_raster(raster_for(recipe, target.material.shape), target) > 0.95


@pytest.mark.parametrize(("width", "line"), [(304.8, 0.05), (304.8, 0.01), (800.0, 0.2)])
@pytest.mark.parametrize("as_style", [False, True])
def test_svg_with_hairlines_is_read(width: float, line: float, as_style: bool):
    """Laser files use lines that are thinner than a pixel of the drawing; a large panel makes them thinner still."""
    recipe, _ = _design("compass_12")
    recipe.parameters["global.width_mm"] = width
    result = run_pipeline(recipe.normalize_and_validate(), draft=False)
    svg = export_svg(result.contours, result.envelope.bounding_box_mm, stroke_width_mm=line)
    if as_style:
        svg = svg.replace(f'stroke-width="{line:.4f}"', f'style="stroke-width:{line}px;fill:none"')
        assert "stroke-width:" in svg
    reading = read_upload(svg.encode(), "hairlines.svg").readings[0]
    assert (reading.kind, reading.panel.shape) == ("lines", "circle")
    assert reading.width_mm == pytest.approx(width, rel=0.005)
    target = build_target(reading, reading.width_mm)
    assert score_raster(raster_for(recipe, target.material.shape), target) > 0.95


def test_turned_light_design_on_dark_page_is_straightened():
    _, result = _design("stella")
    png = Image.open(io.BytesIO(export_png(result.contours, result.envelope.bounding_box_mm, dpi=80)))
    turned = png.getchannel("A").rotate(-8, expand=True, resample=Image.Resampling.BICUBIC)
    page = Image.new("L", (turned.width + 80, turned.height + 80), 0)
    page.paste(turned, (40, 40))
    buf = io.BytesIO()
    page.save(buf, "PNG")
    panel = read_upload(buf.getvalue(), "x.png").readings[0].panel
    assert panel.shape == "square"
    assert panel.angle_deg == pytest.approx(8.0, abs=0.3)


def test_unusable_uploads_are_refused_with_a_clear_message():
    blank = io.BytesIO()
    Image.new("RGB", (300, 300), "white").save(blank, "PNG")
    tiny = io.BytesIO()
    Image.new("RGB", (20, 20), "white").save(tiny, "PNG")
    empty_zip = io.BytesIO()
    with zipfile.ZipFile(empty_zip, "w") as zf:
        zf.writestr("other.txt", "x")
    bad = [b"", b"hello", b"%PDF-1.4", blank.getvalue(), tiny.getvalue(), empty_zip.getvalue(), b"PK\x03\x04broken", b'{"a": 1}', b"{broken", b"<svg", b"0\nSECTION\n2\nENTITIES\nbroken"]
    for data in bad:
        with pytest.raises(UploadError) as err:
            read_upload(data, "file")
        assert str(err.value)


def test_svg_cannot_read_local_files(tmp_path):
    secret = tmp_path / "secret.png"
    noise = np.random.default_rng(1).integers(0, 2, (200, 200), dtype=np.uint8) * 255
    Image.fromarray(noise).save(secret)
    svg = f'<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" width="200" height="200"><image width="200" height="200" xlink:href="file://{secret}"/></svg>'
    with pytest.raises(UploadError):
        read_upload(svg.encode(), "x.svg")
    entity = f'<!DOCTYPE svg [<!ENTITY x SYSTEM "file://{secret}">]><svg xmlns="http://www.w3.org/2000/svg" width="9" height="9"><text>&x;</text></svg>'
    with pytest.raises(UploadError):
        read_upload(entity.encode(), "x.svg")


KNOT = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="-110 -110 220 220" width="220mm">
<g fill="none" stroke="#111" stroke-width="5"><circle r="100"/><circle r="22"/>{petals}</g></svg>"""


def _petals(n: int) -> str:
    return "".join(f'<g transform="rotate({360 * k / n})"><path d="M20 0 Q60 -45 100 0 Q70 10 20 0 M60 -20 L60 4"/></g>' for k in range(n))


def test_motif_no_construction_draws_is_copied_and_stays_adjustable():
    upload = read_upload(KNOT.format(petals=_petals(7)).encode(), "seven.svg")
    assert upload.readings[0].width_mm == pytest.approx(205, abs=1)  # the height is missing in this file
    target = build_target(upload.readings[0], upload.readings[0].width_mm)
    traced = _copy_motif(target, upload.readings[0])
    assert traced is not None
    assert traced.order == 7
    _WORKER.update(targets=[target], base={})
    done = _finish_copy((0, traced.data, traced.order))
    assert done is not None
    assert done["score"] > 0.95
    assert _copy_motif(target, upload.readings[0], even_out=True) is None  # already regular

    def solid(**changes: float) -> PipelineResult:
        recipe = DesignRecipe.from_dict(done["recipe"])
        recipe.parameters.update({k.replace("__", "."): v for k, v in changes.items()})
        return run_pipeline(recipe)

    plain, wide, ten = solid(), solid(layout__ring_material_width_mm=target.rib_mm + 1), solid(symmetry__order=10)
    assert wide.retained_geometry.area > 1.05 * plain.retained_geometry.area
    assert ten.validation.opening_count > plain.validation.opening_count
    assert solid(global__width_mm=110.0).envelope.width_mm == pytest.approx(110.0)


def test_rings_keep_their_own_number_of_repeats():
    def beads(n: int, radius: float, size: float) -> str:
        return "".join(f'<circle r="{size}" cx="{radius * math.cos(2 * math.pi * k / n):.4f}" cy="{radius * math.sin(2 * math.pi * k / n):.4f}"/>' for k in range(n))

    drawing = '<circle r="98"/><circle r="70"/>' + beads(5, 35, 34) + beads(23, 84, 12)
    svg = f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="-105 -105 210 210" width="210mm" height="210mm"><g fill="none" stroke="#000" stroke-width="4">{drawing}</g></svg>'
    reading = read_upload(svg.encode(), "rings.svg").readings[0]
    target = build_target(reading, 210)
    traced = _copy_motif(target, reading)
    assert traced is not None
    assert traced.orders == (5, 23)
    _WORKER.update(targets=[target], base={})
    done = _finish_copy((0, traced.data, traced.order))
    assert done is not None
    assert done["score"] > 0.95


def _ring_mandala(orders: list[int]) -> Image.Image:
    """A drawing in ink: plain rings, and between them bold or hair-thin petals that repeat differently in each band."""
    size, radii = 1000, np.linspace(70, 470, len(orders) + 1)
    img = Image.new("RGB", (3 * size, 3 * size), "white")
    draw = ImageDraw.Draw(img)
    middle = 1.5 * size
    draw.ellipse([middle - 90, middle - 90, middle + 90, middle + 90], fill="black")
    for r in radii[:-1]:
        draw.ellipse([middle - 3 * r, middle - 3 * r, middle + 3 * r, middle + 3 * r], outline="black", width=15)
    for band, (order, inner, outer) in enumerate(zip(orders, radii, radii[1:], strict=False)):
        half = 0.35 * 2 * math.pi / order
        for k in range(order):
            a = 2 * math.pi * k / order
            petal = [(inner + 1, a - half), (0.5 * (inner + outer), a - 0.8 * half), (outer - 12, a), (0.5 * (inner + outer), a + 0.8 * half), (inner + 1, a + half)]
            points = [(middle + 3 * r * math.cos(t), middle + 3 * r * math.sin(t)) for r, t in petal]
            if band % 2:
                draw.line([*points, points[0]], fill="black", width=4)
            else:
                draw.polygon(points, fill="black")
    return img.resize((size, size), Image.Resampling.LANCZOS)


def test_drawing_with_many_different_rings_is_read_and_copied_whole():
    orders = [9, 26, 34, 41, 54, 85]
    buf = io.BytesIO()
    _ring_mandala(orders).save(buf, "PNG")
    upload = read_upload(buf.getvalue(), "rings.png")
    assert not upload.found_in_scene  # not just the flower in its middle
    reading = upload.readings[0]
    assert reading.kind == "solid"
    assert reading.panel.width_px == pytest.approx(2 * 458, rel=0.03)
    target = build_target(reading, 400.0)
    traced = _copy_motif(target, reading)
    assert traced is not None and [n for n in traced.orders if n > 2] == orders
    assert traced.thickened
    assert _copy_motif(target, reading, even_out=True) is None
    _init_worker([target], {})
    copy = _finish_copy((0, traced.data, traced.order))
    assert copy is not None and copy["score"] > 0.85
    report = copy["preview"]["validation"]
    assert report["export_allowed"] and report["piece_count"] == 1


def test_alert_fix_keeps_the_repeats_of_an_uploaded_motif():
    reading = read_upload(KNOT.format(petals=_petals(7)).replace('stroke-width="5"', 'stroke-width="1.4"').encode(), "thin.svg").readings[0]
    target = build_target(reading, reading.width_mm)
    traced = _copy_motif(target, reading)
    assert traced is not None
    _WORKER.update(targets=[target], base={})
    done = _finish_copy((0, traced.data, traced.order))
    assert done is not None
    changes, _ = _verified_alert_repair(DesignRecipe.from_dict(done["recipe"]))
    assert changes
    assert "symmetry.order" not in {c["key"] for c in changes}


def test_uneven_design_gets_an_evened_out_version():
    def petal(k: int) -> str:
        """A petal between a hub that sits too low and a tip on the outer circle."""
        c, d = math.cos(2 * math.pi * k / 8 - math.pi / 2), math.sin(2 * math.pi * k / 8 - math.pi / 2)
        hx, hy, tx, ty = 18 * c, 9 + 18 * d, 98 * c, 98 * d
        mx, my, nx, ny = (hx + tx) / 2, (hy + ty) / 2, -34 * d, 34 * c
        return f'<path d="M{hx} {hy} Q{mx + nx} {my + ny} {tx} {ty} Q{mx - nx} {my - ny} {hx} {hy} M{(hx + mx) / 2} {(hy + my) / 2} L{(mx + tx) / 2} {(my + ty) / 2}"/>'

    drawing = "".join(petal(k) for k in range(8)) + '<circle r="18" cy="9"/>'
    svg = f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="-110 -110 220 220" width="220mm" height="220mm"><g fill="none" stroke="#000" stroke-width="5">{drawing}</g></svg>'
    reading = read_upload(svg.encode(), "uneven.svg").readings[0]
    target = build_target(reading, 200)
    copied, evened = _copy_motif(target, reading), _copy_motif(target, reading, even_out=True)
    assert copied is not None
    assert copied.order == 1
    assert evened is not None
    assert evened.evened
    assert evened.order == 8
    _WORKER.update(targets=[target], base={})
    for traced in (copied, evened):
        done = _finish_copy((0, traced.data, traced.order))
        assert done is not None
        assert done["preview"]["validation"]["piece_count"] == 1
        # Eight loose veins, each held by two bridges: none of them may go missing
        assert len(done["preview"]["bridges_added"]) == 16


def _room_photo(design: Image.Image) -> bytes:
    """A wall with uneven light, the design with its shadow, and other things around it."""
    rng = np.random.default_rng(5)
    h, w = 700, 900
    ys, xs = np.mgrid[0:h, 0:w]
    room = np.array([70, 74, 92]) * (0.75 + 0.35 * xs / w)[..., None]
    mask = np.zeros((h, w))
    d = np.asarray(design.resize((300, 300), Image.Resampling.LANCZOS), dtype=float) / 255
    mask[60:360, 420:720] = d
    shadow = ndimage.gaussian_filter(np.roll(mask, (5, 6), (0, 1)), 3)
    room = room * (1 - 0.4 * shadow)[..., None]
    gold = np.array([205, 170, 95]) * (0.7 + 0.5 * ys / 400)[..., None]
    room = room * (1 - mask[..., None]) + gold * mask[..., None]
    picture = Image.fromarray(np.clip(room + rng.normal(0, 4, room.shape), 0, 255).astype(np.uint8))
    draw = ImageDraw.Draw(picture)
    draw.rectangle((0, 520, 900, 700), fill=(90, 60, 45))  # sofa
    draw.ellipse((90, 120, 250, 280), fill=(240, 225, 190))  # round lamp
    for k in range(9):
        draw.ellipse((40 + 70 * k, 480, 100 + 70 * k, 560), fill=(40, 90 + 12 * k, 50))  # plants
    buf = io.BytesIO()
    picture.save(buf, "JPEG", quality=85)
    return buf.getvalue()


def test_design_is_found_in_a_room_photo():
    recipe, result = _design("compass_12")
    alpha = Image.open(io.BytesIO(export_png(result.contours, result.envelope.bounding_box_mm, dpi=100))).getchannel("A")
    upload = read_upload(_room_photo(alpha), "room.jpg")
    assert upload.found_in_scene
    target = build_target(upload.readings[0], recipe.parameters["global.width_mm"])
    assert target.panel.shape == "circle"
    assert target.symmetry_order == 12
    assert score_raster(raster_for(recipe, target.material.shape), target) > 0.9


def _seen_at_an_angle(picture: Image.Image, tilt_deg: float, direction_deg: float, distance: float = 3.0) -> Image.Image:
    """The picture as a camera sees it that stands `distance` picture widths away and looks at it from the side."""
    source = np.asarray(picture.convert("RGB"), dtype=np.float32)
    h, w = source.shape[:2]
    size, tilt, turn = max(h, w), math.radians(tilt_deg), math.radians(direction_deg)
    ys, xs = np.mgrid[0:h, 0:w]
    x, y = (xs - w / 2) / size, (ys - h / 2) / size
    along, across = x * math.cos(turn) + y * math.sin(turn), -x * math.sin(turn) + y * math.cos(turn)
    p = along / (math.cos(tilt) - along / distance * math.sin(tilt))
    q = across * (1 + p * math.sin(tilt) / distance)
    u, v = p * math.cos(turn) - q * math.sin(turn), p * math.sin(turn) + q * math.cos(turn)
    at = [v * size + h / 2, u * size + w / 2]
    return Image.fromarray(np.stack([ndimage.map_coordinates(source[..., c], at, order=1, mode="nearest") for c in range(3)], axis=-1).astype(np.uint8))


def _page_with(result: PipelineResult) -> Image.Image:
    drawing = Image.open(io.BytesIO(export_png(result.contours, result.envelope.bounding_box_mm, dpi=60, background="white"))).convert("RGB")
    page = Image.new("RGB", (drawing.width + 240, drawing.height + 240), "white")
    page.paste(drawing, (120, 120))
    return page


@pytest.mark.parametrize(("preset_id", "tilt", "direction"), [("compass_12", 20, 35), ("stella", 15, 200), ("luna", 25, 90)])
def test_photo_taken_at_an_angle_is_straightened(preset_id: str, tilt: int, direction: int):
    recipe, result = _design(preset_id)
    page = _page_with(result)

    def closeness(picture: Image.Image) -> tuple[float, float | None]:
        buf = io.BytesIO()
        picture.save(buf, "JPEG", quality=90)
        upload = read_upload(buf.getvalue(), "photo.jpg")
        target = build_target(upload.readings[0], recipe.parameters["global.width_mm"])
        assert target.panel.shape == recipe.parameters["global.base_shape"]
        return score_raster(raster_for(recipe, target.material.shape), target), upload.tilt_deg

    score, found = closeness(_seen_at_an_angle(page, tilt, direction))
    assert found == pytest.approx(tilt, abs=1.5)
    assert score > 0.93
    straight, none = closeness(page)
    assert none is None  # a straight photo is left alone
    assert straight > 0.93


BANDS = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="-110 -110 220 220" width="220mm" height="220mm">
<g fill="none" stroke="#111" stroke-width="1.5">{arcs}</g></svg>"""


def _woven_rings(n: int) -> str:
    """Rings in a circle, each passing over the next one and under the one before."""
    inner, outer, away = 34.0, 44.0, 62.0
    centres = [(away * math.cos(2 * math.pi * k / n), away * math.sin(2 * math.pi * k / n)) for k in range(n)]
    arcs = []
    for k, (x, y) in enumerate(centres):
        px, py = centres[k - 1]
        for r in (inner, outer):
            points = [(x + r * math.cos(a), y + r * math.sin(a)) for a in np.linspace(0, 2 * math.pi, 1441)]
            run: list[str] = []
            for qx, qy in points:
                if inner < math.hypot(qx - px, qy - py) < outer:  # hidden under the ring before
                    if len(run) > 1:
                        arcs.append(f'<path d="M{" ".join(run)}"/>')
                    run = []
                else:
                    run.append(f"{qx:.3f},{qy:.3f}")
            arcs.append(f'<path d="M{" ".join(run)}"/>')
    return BANDS.format(arcs="".join(arcs))


def test_crossings_of_woven_bands_are_kept_and_follow_the_band_width():
    reading = next(r for r in read_upload(_woven_rings(6).encode(), "rings.svg").readings if r.kind == "lines")
    target = build_target(reading, 200)
    traced = _copy_motif(target, reading)
    assert traced is not None
    assert traced.order == 6
    _WORKER.update(targets=[target], base={})
    done = _finish_copy((0, traced.data, traced.order))
    assert done is not None
    for rib_change, order in ((0.0, 6), (-2.5, 6), (0.0, 8)):
        recipe = DesignRecipe.from_dict(done["recipe"])
        recipe.envelope_options["outer_shape"] = "off"
        recipe.parameters["layout.ring_material_width_mm"] += rib_change
        recipe.parameters["symmetry.order"] = order
        result = run_pipeline(recipe)
        # Neighbouring rings cross twice, and each crossing shows two edges of the upper ring
        assert len(result.weave_lines) == 4 * order
        edge = result.retained_geometry.boundary
        for line in result.weave_lines:
            assert max(edge.distance(Point(line[0])), edge.distance(Point(line[-1]))) < 0.6


@pytest.mark.parametrize("preset_id", ["stella", "compass_12", "hex_honeycomb_snowflake", "stella_7_layer"])
def test_outer_shape_can_be_left_out_without_changing_the_rest(preset_id: str):
    recipe = get_preset_recipe(preset_id)
    # Corner ornaments and stubs to the frame belong to the frame and disappear with it
    recipe.parameters.update({"frame.corner_treatment": "sharp", "interconnect.bridge_count": 0})
    framed = run_pipeline(recipe)
    old_hash = recipe.recipe_hash()
    recipe.envelope_options["outer_shape"] = "on"
    assert recipe.recipe_hash() == old_hash  # designs saved before the option keep their hash
    recipe.envelope_options["outer_shape"] = "off"
    assert recipe.recipe_hash() != old_hash
    bare = run_pipeline(recipe)
    assert bare.validation.export_allowed
    assert not any(c.exact_circle and c.is_exterior for c in bare.contours if preset_id == "compass_12")
    frame = framed.envelope.frame_solid.buffer(1.5)
    inside, outside = framed.retained_geometry.difference(frame), bare.retained_geometry.difference(frame)
    assert inside.symmetric_difference(outside).area < 0.02 * inside.area
    assert bare.retained_geometry.area < framed.retained_geometry.area
    stack = build_multilayer_stack(recipe)
    assert stack.stack_valid
    if len(stack.layers) > 1:
        assert stack.layers[-1].retained_geometry.area < framed.envelope.outer_polygon.area


def test_crossings_are_exported_on_their_own_layer_only_when_asked():
    client = TestClient(app)
    reading = next(r for r in read_upload(_woven_rings(6).encode(), "rings.svg").readings if r.kind == "lines")
    target = build_target(reading, 200)
    traced = _copy_motif(target, reading)
    assert traced is not None
    _WORKER.update(targets=[target], base={})
    done = _finish_copy((0, traced.data, traced.order))
    assert done is not None
    recipe = done["recipe"]
    recipe["envelope_options"]["outer_shape"] = "off"
    for wanted in (False, True):
        recipe["export_profile"]["contour_lines"] = wanted
        svg = client.post("/api/export", json={"recipe": recipe, "format": "svg"}).text
        dxf = client.post("/api/export", json={"recipe": recipe, "format": "dxf"}).content
        bundle = zipfile.ZipFile(io.BytesIO(client.post("/api/export", json={"recipe": recipe, "format": "zip"}).content))
        zipped = bundle.read(next(n for n in bundle.namelist() if n.startswith("svg/"))).decode()
        assert ('id="Weave"' in svg) == wanted
        assert ('id="Weave"' in zipped) == wanted
        assert (b"WEAVE" in dxf) == wanted
        assert audit_dxf_bytes(dxf)["valid"]
    assert client.post("/api/export", json={"recipe": recipe, "format": "png", "png_mode": "contour", "png_dpi": 72}).status_code == 200


def test_outline_options_survive_saving(tmp_path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(api_main, "STORE", ProjectStore(tmp_path / "projects.db"))  # never the real project list
    client = TestClient(app)
    recipe = get_preset_recipe("stella").to_dict()
    recipe["envelope_options"]["outer_shape"] = "off"
    recipe["export_profile"]["contour_lines"] = True
    saved = client.post("/api/projects", json={"name": "Bare outline", "recipe": recipe}).json()["project"]
    loaded = client.get(f"/api/projects/{saved['id']}").json()["project"]["recipe"]
    assert loaded["envelope_options"]["outer_shape"] == "off"
    assert loaded["export_profile"]["contour_lines"] is True


def test_one_senseless_reading_does_not_spoil_the_others(monkeypatch: pytest.MonkeyPatch):
    speck = np.zeros((4000, 4000), dtype=bool)

    def ribbon(lines: np.ndarray) -> np.ndarray:
        mask = speck[: lines.shape[0], : lines.shape[1]].copy()
        mask[50:56, 50:56] = True
        return mask

    monkeypatch.setattr("mandala_core.upload_reader._material_from_lines", ribbon)
    monkeypatch.setattr("mandala_core.upload_reader._material_from_bands", ribbon)
    monkeypatch.setattr("mandala_core.upload_reader._is_ribbon", lambda mask, lines: True)
    monkeypatch.setattr("mandala_core.upload_reader.stroke_width_px", lambda mask: 5.0)
    _, result = _design("compass_12")
    readings = read_upload(_as_file(result, "png"), "x.png").readings
    assert [r.kind for r in readings] == ["solid"]


def test_plain_pictures_are_not_searched_for_a_design():
    for preset_id in ("stella", "luna"):
        _, result = _design(preset_id)
        assert not read_upload(_as_file(result, "png"), "x.png").found_in_scene


def test_uploaded_motif_needs_valid_data():
    recipe = get_preset_recipe("stella")
    recipe.parameters["motif.primary"] = "uploaded_motif"
    for data in (None, {}, {"order": 4, "aspect": 1, "rib": 0.02, "polygons": [[[1, 2]]]}, {"order": 4, "aspect": 1, "rib": 0.02, "polygons": [[[1, 2, 3, 4, 5, "x"]]]}, {"order": 4, "aspect": 1, "rib": 0.02, "zones": [{"order": 150, "start": 0, "polygons": [[[0, 0, 9, 0, 9, 9]]]}]}, {"order": 4, "aspect": 1, "rib": 0.02, "zones": [7]}):
        recipe.algorithm_coefficients = {"uploaded": data}
        with pytest.raises(RecipeValidationError):
            recipe.normalize_and_validate()


def test_flower_of_life_lattice_has_one_petal_per_lattice_edge():
    recipe = get_preset_recipe("stella")
    recipe.parameters.update({"global.base_shape": "circle", "motif.primary": "compass_rosette", "layout.ring_count": 3, "layout.ring_material_width_mm": 2.0, "frame.corner_treatment": "sharp"})
    recipe.algorithm_coefficients = {"variant": "flower_of_life_lattice"}
    result = run_pipeline(recipe)
    # 90 petals, 54 triangles between them, and 6 gaps along the round border
    assert result.validation.opening_count == 90 + 54 + 6
    assert result.validation.piece_count == 1


def test_manufacturing_limits_are_never_search_parameters():
    tuned = _tunable(PARAMETER_MAP)
    assert tuned
    assert not [key for key in tuned if key.startswith("mfg.") or key == "variation.seed"]


BEDS = [(400, 415), (358, 268), (600, 400), (305, 305), (400.25, 415.17), (3000, 1500)]


def _fits(width: float, height: float, bed: tuple[float, float]) -> bool:
    """The same check as the EXCEEDS_BED alert of the studio."""
    return min(width, height) <= min(bed) and max(width, height) <= max(bed)


@pytest.mark.parametrize("preset_id", ["stella", "compass_12", "rect_botanical_2to1", "hex_honeycomb_snowflake", "oct_star_lattice"])
@pytest.mark.parametrize("fmt", ["png", "svg"])
def test_uploads_are_sized_to_the_laser_bed(preset_id: str, fmt: str):
    _, result = _design(preset_id)
    env = result.envelope
    for reading in read_upload(_as_file(result, fmt), f"design.{fmt}").readings:
        for bed in BEDS:
            target = build_target(reading, _finished_width(reading, None, bed, 304.8))
            cut = build_envelope(target.panel.shape, target.width_mm, target.height_mm, 6.0, polygon_orientation=target.panel.orientation)
            assert _fits(cut.width_mm, cut.height_mm, bed), (bed, cut.width_mm, cut.height_mm)
            if fmt == "svg" and _fits(env.width_mm, env.height_mm, bed):
                assert target.width_mm == pytest.approx(env.width_mm, abs=0.1)  # a real size that fits is kept
            else:  # as large as possible: one side reaches the bed or the engine's limit
                sides, limits = sorted((cut.width_mm, cut.height_mm)), sorted(min(b, 1200) for b in bed)
                assert min(limits[0] - sides[0], limits[1] - sides[1]) < 0.4


@pytest.mark.parametrize(
    ("fmt", "bed", "typed", "width", "source", "note"),
    [
        ("png", (400, 415), None, 400.0, "laser_bed", "as large as the bed allows (400 × 415 mm)"),
        ("svg", (200, 150), None, 150.0, "laser_bed", "The size in the file (304.8 mm wide) is larger"),
        ("svg", (400, 415), None, 304.8, "file", None),
        ("png", (400, 415), 500.0, 500.0, "request", "larger than your laser bed (400 × 415 mm)"),
        ("png", (400, 415), 300.0, 300.0, "request", None),
        ("png", None, None, 250.0, "current_design", "current design's width was used (250 mm)"),
    ],
)
def test_size_of_an_upload_is_explained(fmt: str, bed: tuple | None, typed: float | None, width: float, source: str, note: str | None):
    _, result = _design("compass_12")
    reading = read_upload(_as_file(result, fmt), f"c.{fmt}").readings[0]
    target = build_target(reading, _finished_width(reading, typed, bed, 250.0))
    assert target.width_mm == width
    assert _width_source(typed, reading.width_mm, target, bed) == source
    said = _size_note(source, reading.width_mm, target, bed)
    assert (note in said) if note else said is None


# ---------------------------------------------------------------------------
# API
# ---------------------------------------------------------------------------
def _wait(client: TestClient, job_id: str, seconds: float = 150.0) -> dict:
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        job = client.get(f"/api/reverse-engineer/{job_id}").json()
        if job["state"] not in ("queued", "running"):
            return job
        time.sleep(0.2)
    raise AssertionError("job did not finish")


def test_upload_recreates_design_and_keeps_manufacturing_settings():
    client = TestClient(app)
    recipe, result = _design("compass_12")
    current = get_preset_recipe("stella").to_dict()
    current["parameters"].update({"mfg.min_bridge_width_mm": 1.7, "mfg.kerf_mm": 0.14})
    current["material_profile"]["kerf_calibrated"] = True
    started = client.post(
        "/api/reverse-engineer",
        files={"file": ("my compass.png", _as_file(result, "png"), "image/png")},
        data={"current_recipe": json.dumps(current), "width_mm": "200"},
    )
    assert started.status_code == 202, started.text
    job = _wait(client, started.json()["job_id"])
    assert job["state"] == "completed", job["error"]
    best = job["result"]["matches"][0]
    params = best["recipe"]["parameters"]
    assert best["construction"] == "compass_rosette"
    assert best["quality"] == "close"
    assert params["symmetry.order"] == recipe.parameters["symmetry.order"]
    assert params["global.base_shape"] == "circle"
    assert params["global.width_mm"] == 200.0
    assert params["mfg.min_bridge_width_mm"] == 1.7
    assert params["mfg.kerf_mm"] == 0.14
    assert best["recipe"]["material_profile"]["kerf_calibrated"] is True
    assert best["recipe"]["name"] == "Twelvefold Compass Rosette"  # named after its geometry, not after the file
    assert best["preview"]["validation"]["export_allowed"] is True
    assert best["cleaned_image"].startswith("data:image/png;base64,")
    assert best["measured"]["base_shape"] == "circle"
    copy = next(m for m in job["result"]["matches"] if m["quality"] == "copy")
    assert copy["score"] > 0.95
    assert copy["recipe"]["name"].startswith("Twelvefold ")
    # A copied motif survives saving and loading like any other recipe
    assert DesignRecipe.from_dict(copy["recipe"]).recipe_hash() == copy["recipe"]["recipe_hash"]


def test_uploaded_picture_fits_the_laser_bed():
    """A wide panel on a design that fits: the picture must not inherit a width that is too large for its own shape."""
    client = TestClient(app)
    _, result = _design("hex_honeycomb_snowflake")
    started = client.post(
        "/api/reverse-engineer",
        files={"file": ("hexagon.png", _as_file(result, "png"), "image/png")},
        data={"current_recipe": json.dumps(get_preset_recipe("stella").to_dict()), "bed_width_mm": "358", "bed_height_mm": "268"},
    )
    assert started.status_code == 202, started.text
    job = _wait(client, started.json()["job_id"])
    assert job["state"] == "completed", job["error"]
    for match in job["result"]["matches"]:
        env = match["preview"]["envelope"]
        assert _fits(env["width_mm"], env["height_mm"], (358, 268))
        assert match["measured"]["width_source"] == "laser_bed"
        assert match["preview"]["validation"]["export_allowed"] is True
        assert any("as large as the bed allows (358 × 268 mm)" in n for n in match["notes"])


def test_studio_recipe_and_zip_open_with_their_original_parameters():
    client = TestClient(app)
    recipe = get_preset_recipe("stella")
    raw = json.dumps(recipe.to_dict()).encode()
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("recipe.json", raw)
    for name, data in (("stella-recipe.json", raw), ("stella-bundle.zip", buf.getvalue())):
        started = client.post("/api/reverse-engineer", files={"file": (name, data)})
        assert started.status_code == 202, started.text
        best = _wait(client, started.json()["job_id"])["result"]["matches"][0]
        assert best["quality"] == "exact"
        assert best["recipe"]["recipe_hash"] == recipe.recipe_hash()


def test_upload_errors_use_the_shared_error_body(monkeypatch: pytest.MonkeyPatch):
    client = TestClient(app)
    damaged = json.dumps({"parameters": {"symmetry.order": 9999}}).encode()
    cases = [
        client.post("/api/reverse-engineer", files={"file": ("a.txt", b"hello")}),
        client.post("/api/reverse-engineer", files={"file": ("a.json", damaged)}),
        client.post("/api/reverse-engineer", files={"file": ("a.json", b"{}")}, data={"current_recipe": "[1]"}),
    ]
    assert [r.status_code for r in cases] == [422, 422, 422]
    missing = client.get("/api/reverse-engineer/match_none")
    assert missing.status_code == 404
    monkeypatch.setattr("mandala_api.routers.reverse_engineer.MAX_UPLOAD_BYTES", 10)
    large = client.post("/api/reverse-engineer", files={"file": ("a.png", b"x" * 50)})
    assert large.status_code == 413
    for res in (*cases, missing, large):
        assert {"code", "message", "request_id", "field_errors"} <= set(res.json())


def test_running_job_can_be_cancelled():
    client = TestClient(app)
    _, result = _design("stella")
    job_id = client.post("/api/reverse-engineer", files={"file": ("s.svg", _as_file(result, "svg"))}).json()["job_id"]
    time.sleep(1.0)
    assert client.post(f"/api/reverse-engineer/{job_id}/cancel").status_code == 200
    job = _wait(client, job_id, 30)
    assert job["state"] == "cancelled"
    assert job["result"] is None


def test_waiting_uploads_are_limited():
    jobs = MatchJobs()
    started = [jobs.start(lambda job: {"stopped": job.stop.wait(20)}) for _ in range(4)]
    with pytest.raises(QueueFull):
        jobs.start(lambda job: {})
    for job in started:
        jobs.cancel(job)
