"""Core registry, 5-shape scope, determinism, manufacturing, kerf, export round-trip, and 7-layer tests."""

from __future__ import annotations

import hashlib
import io
import json
import subprocess
import sys
import xml.etree.ElementTree as ET
import zipfile

import pytest
from PIL import Image
from shapely.geometry import MultiPolygon, Polygon, box

from mandala_core.envelopes import build_envelope
from mandala_core.exporters import audit_dxf_bytes, export_dxf, export_png, export_svg, export_zip_bundle
from mandala_core.gpu_backend import evaluate_interference_field_cpu, evaluate_interference_field_gpu
from mandala_core.manufacturing import (
    apply_kerf_compensation,
    auto_bridge_islands,
    build_calibration_coupon,
    validate_manufacturing,
)
from mandala_core.multilayer import build_multilayer_stack
from mandala_core.pipeline import clear_pipeline_cache, run_pipeline
from mandala_core.presets import CURATED_PRESETS, get_preset_recipe
from mandala_core.primitives import extract_canonical_contours
from mandala_core.prng import DeterministicRNG, derive_subseed, validate_seed
from mandala_core.recipe import DesignRecipe, RecipeValidationError, parse_length_to_mm
from mandala_core.registry import (
    ALLOWED_BASE_SHAPES,
    EXPECTED_FAMILY_COUNTS,
    FAMILY_ORDER,
    PARAMETER_MAP,
    PARAMETER_REGISTRY,
    get_default_parameters,
)


def test_registry_exact_80_parameters_and_family_counts():
    assert len(PARAMETER_REGISTRY) == 80
    assert len(PARAMETER_MAP) == 80
    assert len(set(p.key for p in PARAMETER_REGISTRY)) == 80
    assert [EXPECTED_FAMILY_COUNTS[f] for f in FAMILY_ORDER] == [7, 7, 9, 12, 8, 8, 7, 6, 10, 6]
    counts = {f: 0 for f in FAMILY_ORDER}
    for p in PARAMETER_REGISTRY:
        counts[p.family] += 1
    assert counts == EXPECTED_FAMILY_COUNTS


def test_registry_rejects_unknown_and_invalid_values():
    r = get_preset_recipe("stella")
    bad = r.to_dict()
    bad["parameters"]["unknown.fake_param"] = 123
    with pytest.raises(RecipeValidationError) as exc:
        DesignRecipe.from_dict(bad)
    assert "unknown.fake_param" in exc.value.field_errors

    bad2 = r.to_dict()
    bad2["parameters"]["symmetry.order"] = 999
    with pytest.raises(RecipeValidationError):
        DesignRecipe.from_dict(bad2)

    bad3 = r.to_dict()
    bad3["parameters"]["global.width_mm"] = float("nan")
    with pytest.raises(RecipeValidationError):
        DesignRecipe.from_dict(bad3)


def test_scope_only_five_outer_shapes_and_regularity():
    assert ALLOWED_BASE_SHAPES == ("circle", "square", "rectangle", "hexagon", "octagon")

    r = get_preset_recipe("stella").to_dict()
    r["parameters"]["global.base_shape"] = "freeform"
    with pytest.raises(RecipeValidationError) as exc:
        DesignRecipe.from_dict(r)
    assert "global.base_shape" in exc.value.field_errors

    # Verify regularity & dimensions across all 5 shapes
    env_sq = build_envelope("square", 304.8, 304.8, 6.0)
    assert abs(env_sq.width_mm - 304.8) < 1e-3 and abs(env_sq.height_mm - 304.8) < 1e-3

    env_rect = build_envelope("rectangle", 406.4, 228.6, 6.0)
    assert abs(env_rect.width_mm - 406.4) < 1e-3 and abs(env_rect.height_mm - 228.6) < 1e-3

    env_hex_flat = build_envelope("hexagon", 300.0, 300.0, 6.0, polygon_orientation="flat_top")
    assert abs(env_hex_flat.across_corners_mm - 300.0) < 1e-3
    assert abs(env_hex_flat.across_flats_mm - 300.0 * (3**0.5) / 2.0) < 1e-2

    env_oct_flat = build_envelope("octagon", 300.0, 300.0, 6.0, polygon_orientation="flat_top")
    assert abs(env_oct_flat.across_flats_mm - 300.0) < 1e-3


def test_unit_parsing_mm_decimal_and_fractional_inches():
    assert abs(parse_length_to_mm("304.8 mm") - 304.8) < 1e-6
    assert abs(parse_length_to_mm("12 in") - 304.8) < 1e-6
    assert abs(parse_length_to_mm("1/8", default_unit="in") - 3.175) < 1e-6
    assert abs(parse_length_to_mm("1 1/4 in") - 31.75) < 1e-6
    with pytest.raises(ValueError):
        parse_length_to_mm("not-a-number")
    with pytest.raises(ValueError):
        parse_length_to_mm("1/0 in")


def test_prng_determinism_and_semantic_subseed_isolation():
    a = DeterministicRNG(42)
    b = DeterministicRNG(42)
    assert [a.next_u32() for _ in range(10)] == [b.next_u32() for _ in range(10)]

    s1 = derive_subseed(12345, "corner", "NE")
    s2 = derive_subseed(12345, "corner", "SW")
    assert s1 != s2
    assert s1 == derive_subseed(12345, "corner", "NE")

    with pytest.raises(ValueError):
        validate_seed(-1)
    with pytest.raises(ValueError):
        validate_seed(2**32)


def test_determinism_cold_warm_reload_and_fresh_process():
    recipe = get_preset_recipe("stella")
    clear_pipeline_cache()
    cold = run_pipeline(recipe, draft=False, use_cache=True)
    warm = run_pipeline(recipe, draft=False, use_cache=True)
    assert cold.geometry_hash == warm.geometry_hash

    # Save / reload round-trip
    reloaded = DesignRecipe.from_dict(json.loads(json.dumps(recipe.to_dict())))
    clear_pipeline_cache()
    res_reload = run_pipeline(reloaded, draft=False, use_cache=False)
    assert res_reload.geometry_hash == cold.geometry_hash

    # Fresh Python subprocess determinism check
    code = (
        "from mandala_core.presets import get_preset_recipe;"
        "from mandala_core.pipeline import run_pipeline;"
        "print(run_pipeline(get_preset_recipe('stella'), draft=False, use_cache=False).geometry_hash)"
    )
    proc = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, check=True)
    assert proc.stdout.strip() == cold.geometry_hash


def test_manufacturing_islands_autobridge_and_kerf_coupon():
    # Deliberately failing disconnected island part
    outer = box(-50, -50, 50, 50)
    frame = outer.difference(box(-44, -44, 44, 44))
    island = box(-10, -10, 10, 10)
    disconnected = MultiPolygon([frame, island])
    params = get_default_parameters()
    params["mfg.connectivity"] = "single_piece"

    report_fail, _ = validate_manufacturing(disconnected, outer, params)
    assert not report_fail.export_allowed
    assert any(f.code == "DISCONNECTED_ISLANDS" for f in report_fail.findings)
    assert any(f.code == "UNCALIBRATED_KERF" for f in report_fail.findings)

    # Auto-bridge restores single-piece connectivity
    bridged, added = auto_bridge_islands(disconnected, bridge_width_mm=3.0, envelope_outer=outer)
    assert len(added) >= 1
    report_ok, _ = validate_manufacturing(bridged, outer, params)
    assert report_ok.piece_count == 1
    assert report_ok.export_allowed

    # Kerf calibration coupon: 50x30 mm outer with 20x10 mm inner hole, kerf = 0.4 mm
    c_off, _ = build_calibration_coupon(50, 30, 20, 10, kerf_mm=0.4, kerf_compensation="off")
    c_int, _ = build_calibration_coupon(50, 30, 20, 10, kerf_mm=0.4, kerf_compensation="internal_engine")
    # Internal compensation expands exterior by +k/2 per side (+0.4 mm total) and shrinks hole by -0.4 mm total
    assert abs((c_off.bounds[2] - c_off.bounds[0]) - 50.0) < 1e-3
    assert abs((c_int.bounds[2] - c_int.bounds[0]) - 50.4) < 1e-2
    hole_off = Polygon(c_off.interiors[0])
    hole_int = Polygon(c_int.interiors[0])
    assert abs((hole_off.bounds[2] - hole_off.bounds[0]) - 20.0) < 1e-3
    assert abs((hole_int.bounds[2] - hole_int.bounds[0]) - 19.6) < 1e-2


def test_exports_svg_dxf_png_zip_and_asymmetric_orientation():
    # Asymmetric fixture: rectangle with off-center hole in top-right (SVG y < 0) -> CAD y > 0
    outer = box(-40, -25, 40, 25)
    asym_hole = box(10, -18, 28, -6)  # +x, -y in SVG
    part = outer.difference(asym_hole)
    contours = extract_canonical_contours(part)

    svg_str = export_svg(contours, outer.bounds)
    root = ET.fromstring(svg_str)
    assert root.attrib["width"] == "80.0000mm"
    assert root.attrib["height"] == "50.0000mm"
    assert root.attrib["fill"] == "none"
    assert root.attrib["stroke"] == "#000000"

    # DXF modern & compatibility round-trip audit
    for prof in ("modern", "compatibility"):
        dxf_bytes = export_dxf(contours, profile=prof)
        audit = audit_dxf_bytes(dxf_bytes)
        assert audit["valid"]
        assert audit["insunits"] == 4
        assert audit["outer_loops"] == 1
        assert audit["inner_loops"] == 1
        assert abs(audit["width_mm"] - 80.0) < 1e-2
        assert abs(audit["height_mm"] - 50.0) < 1e-2
        assert abs(audit["retained_area_mm2"] - part.area) < 1.0

    # PNG at 300 DPI with transparent alpha
    png_bytes = export_png(contours, outer.bounds, mode="material", dpi=300, background="transparent")
    img = Image.open(io.BytesIO(png_bytes))
    assert img.mode == "RGBA"
    assert abs(img.width - round((80.0 / 25.4) * 300)) <= 1
    assert abs(img.height - round((50.0 / 25.4) * 300)) <= 1

    # ZIP bundle with checksum verification
    recipe = get_preset_recipe("stella")
    zip_bytes = export_zip_bundle(
        "asym-test",
        recipe.to_dict(),
        [{"contours": contours, "color": "#352539"}],
        outer.bounds,
        {"status": "valid"},
        png_dpi=72,
    )
    with zipfile.ZipFile(io.BytesIO(zip_bytes), "r") as zf:
        names = set(zf.namelist())
        assert "recipe.json" in names
        assert "manifest.json" in names
        assert "calibration/scale-check-50x30mm.svg" in names
        assert "checksums.sha256" in names
        for line in zf.read("checksums.sha256").decode("utf-8").strip().splitlines():
            digest, fname = line.split("  ", 1)
            assert hashlib.sha256(zf.read(fname)).hexdigest() == digest


def test_multilayer_seven_layer_stack_invariants():
    recipe = get_preset_recipe("stella_7_layer")
    stack = build_multilayer_stack(recipe, draft=False)
    assert stack.layer_count == 7
    assert abs(stack.total_thickness_mm - 22.225) < 1e-4
    assert stack.stack_valid
    # Layer 7 (backing) is solid with 0 interior holes when registration is off
    assert stack.layers[-1].validation.opening_count == 0
    # Layer 1 (top) is more open than Layer 6
    assert stack.layers[0].retained_geometry.area < stack.layers[5].retained_geometry.area
    # Strictly nested: every layer M[i] contained in M[i+1]
    for layer in stack.layers[:-1]:
        assert layer.nested_in_below


def test_gpu_simulated_fault_falls_back_to_cpu_cleanly():
    cpu = evaluate_interference_field_cpu(grid_size=64)
    arr, backend, reason = evaluate_interference_field_gpu(grid_size=64, simulate_fault=True)
    assert backend == "cpu"
    assert reason is not None
    assert (arr == cpu).all()


def test_only_a_measured_kerf_clears_the_kerf_alert():
    def alert(kerf_mm: float, measured: bool) -> str | None:
        recipe = get_preset_recipe("compass_12")
        recipe.parameters["mfg.kerf_mm"] = kerf_mm
        recipe.material_profile["kerf_calibrated"] = measured
        return next((f.message for f in run_pipeline(recipe, draft=True).validation.findings if f.code == "UNCALIBRATED_KERF"), None)

    assert "not measured yet" in alert(0.0, False)
    assert "0.12 mm is a typical value" in alert(0.12, False)
    assert alert(0.12, True) is None
