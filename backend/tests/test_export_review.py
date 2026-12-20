"""Regression cases for project identity, layer validation and physical exports."""

import io
import json
import xml.etree.ElementTree as ET
import zipfile

import pytest
from fastapi.testclient import TestClient
from PIL import Image
from shapely.geometry import box

import mandala_api.main as api
from mandala_api.ai_adapter import validate_and_preview_proposal
from mandala_api.storage import ProjectStore
from mandala_core.cli import main
from mandala_core.exporters import PngSizeError, audit_dxf_bytes, export_png
from mandala_core.pipeline import run_pipeline
from mandala_core.presets import get_preset_recipe
from mandala_core.primitives import extract_canonical_contours
from mandala_core.recipe import DesignRecipe


def test_invalid_zip_leaves_existing_file_untouched(tmp_path):
    recipe = get_preset_recipe("algo_epitrochoid")
    recipe.parameters["interconnect.island_handling"] = "report_only"
    recipe.multilayer.update(layer_count=1, registration_placement="off")
    source = tmp_path / "input.json"
    source.write_text(json.dumps(recipe.to_dict()))
    out = tmp_path / "cut.zip"
    out.write_bytes(b"original")
    assert main(["export", "--recipe", str(source), "--format", "zip", "--out", str(out)]) == 2
    assert out.read_bytes() == b"original"


def test_cli_front_matches_bundle(tmp_path):
    recipe = get_preset_recipe("stella_7_layer")
    recipe.multilayer["registration_placement"] = "four_corners"
    source = tmp_path / "input.json"
    source.write_text(json.dumps(recipe.to_dict()))
    for fmt in ("zip", "svg", "dxf"):
        assert (
            main(
                [
                    "export",
                    "--recipe",
                    str(source),
                    "--format",
                    fmt,
                    "--dpi",
                    "72",
                    "--out",
                    str(tmp_path / f"front.{fmt}"),
                ]
            )
            == 0
        )
    with zipfile.ZipFile(tmp_path / "front.zip") as bundle:
        assert (tmp_path / "front.svg").read_bytes() == bundle.read(
            "svg/layer-01-stella_7_layer.svg"
        )
        for data in (
            bundle.read("dxf/layer-01-stella_7_layer.dxf"),
            (tmp_path / "front.dxf").read_bytes(),
        ):
            assert audit_dxf_bytes(data)["registration_holes"] == 4


@pytest.mark.parametrize("width,height", [(600, 100), (100, 600), (50, 1200), (1200, 50)])
def test_rectangle_round_trip(width, height, tmp_path, monkeypatch):
    monkeypatch.setattr(api, "STORE", ProjectStore(tmp_path / "projects.db"))
    recipe = get_preset_recipe("rect_botanical_2to1")
    recipe.parameters.update(
        {
            "global.width_mm": width,
            "global.height_mm": height,
            "layout.central_opening_mm": 0,
            "frame.material_width_mm": 4,
        }
    )
    with TestClient(api.app) as client:
        saved = client.post("/api/projects", json={"name": "Rectangle", "recipe": recipe.to_dict()})
        assert saved.status_code == 200, saved.text
        project = client.get("/api/projects/" + saved.json()["project"]["id"]).json()["project"]
        loaded = DesignRecipe.from_dict(project["recipe"]).clone()
        assert loaded.parameters["global.aspect_ratio"] == pytest.approx(width / height, abs=1e-6)
        if width == 600:
            assert (
                client.post("/api/validate", json={"recipe": project["recipe"]}).status_code == 200
            )


@pytest.mark.parametrize(
    "key,value",
    [
        ("layer_count", "two"),
        ("layer_count", 1.5),
        ("material_expansion_mm", "wide"),
        ("thickness_per_layer_mm", -1),
        ("rotation_increment_deg", True),
        ("material_palette", "bad"),
    ],
)
def test_bad_layers_rejected_for_api_and_ai(key, value):
    recipe = get_preset_recipe("compass_12")
    proposal = {"operations": [{"op": "set_multilayer", "key": key, "value": value}]}
    assert not validate_and_preview_proposal(proposal, recipe)["accepted"]
    recipe.multilayer[key] = value
    response = TestClient(api.app).post("/api/validate", json={"recipe": recipe.to_dict()})
    assert response.status_code == 422
    assert f"multilayer.{key}" in response.json()["field_errors"]


def test_compensated_contour_fits_page():
    recipe = get_preset_recipe("rect_botanical_2to1")
    recipe.parameters.update({"mfg.kerf_compensation": "internal_engine", "mfg.kerf_mm": 0.4})
    client = TestClient(api.app)
    opts = {"recipe": recipe.to_dict(), "stroke_width_mm": 0.2}
    svg = client.post("/api/export", json={**opts, "format": "svg"})
    left, top, width, height = map(float, ET.fromstring(svg.content).attrib["viewBox"].split())
    assert left <= -228.9 and top <= -114.6
    assert width >= 457.8 and height >= 229.19
    png = client.post(
        "/api/export", json={**opts, "format": "png", "png_dpi": 150, "png_mode": "contour"}
    )
    alpha = Image.open(io.BytesIO(png.content)).getchannel("A")
    x, y, right, bottom = alpha.getbbox()
    assert max(x, y, alpha.width - right, alpha.height - bottom) <= 1


def test_frameless_size_and_preview_identity():
    recipe = get_preset_recipe("compass_12")
    recipe.envelope_options["outer_shape"] = "off"
    recipe.parameters["mfg.kerf_compensation"] = "external_cam"
    data = TestClient(api.app).post("/api/preview", json={"recipe": recipe.to_dict()}).json()
    assert data["job"]["recipe_hash"] == data["preview"]["recipe_hash"] == recipe.recipe_hash()
    report = data["preview"]["validation"]
    assert report["estimated_as_cut_dimensions_mm"] == report["toolpath_dimensions_mm"]
    assert report["target_dimensions_mm"][0] < recipe.parameters["global.width_mm"]
    recipe.construction_tree = [{"op": "rotate", "id": "r"}]
    assert run_pipeline(recipe).recipe_hash == recipe.recipe_hash()


def test_png_limit_and_tiled_edges(monkeypatch):
    contours = extract_canonical_contours(box(0, 0, 100, 10))
    data = export_png(contours, (0, 0, 100, 10), custom_width_px=5000, custom_height_px=500)
    alpha = Image.open(io.BytesIO(data)).convert("RGBA").getchannel("A")
    assert alpha.getextrema() == (255, 255)
    monkeypatch.setattr(Image, "new", lambda *a, **kw: pytest.fail("Allocated oversized image"))
    with pytest.raises(PngSizeError):
        export_png(contours, (0, 0, 1200, 1200), dpi=1200)


def test_large_png_api_error():
    recipe = get_preset_recipe("compass_12")
    response = TestClient(api.app).post(
        "/api/export",
        json={
            "recipe": recipe.to_dict(),
            "format": "png",
            "png_dpi": 1200,
        },
    )
    assert response.status_code == 422
    assert response.json()["code"] == "PNG_TOO_LARGE"
