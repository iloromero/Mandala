"""Settings added in 1.1.0: ring layout, rib shape, branching, motif direction, second pattern, and laser limits."""

from __future__ import annotations

import math

import numpy as np
import pytest
import shapely

from mandala_core.manifest import SCHEMA_VERSION
from mandala_core.multilayer import build_multilayer_stack
from mandala_core.pipeline import PipelineResult, run_pipeline
from mandala_core.presets import get_preset_recipe
from mandala_core.recipe import _UNUSED_BEFORE_1_1, DesignRecipe


def draw(preset: str, draft: bool = False, **settings: object) -> PipelineResult:
    recipe = get_preset_recipe(preset)
    recipe.parameters.update({key.replace("__", "."): value for key, value in settings.items()})
    return run_pipeline(recipe, draft=draft)


RING_SETTINGS = [
    {"layout__ring_spacing_mm": 25.0},
    {"layout__ring_growth_ratio": 1.4},
    {"layout__angular_shift_per_ring_deg": 15.0},
    {"variation__scale_jitter": 0.3},
    {"variation__rotation_jitter_deg": 12.0},
    *({"layout__distribution": law} for law in ("geometric", "logarithmic", "power_law", "fibonacci", "equal_area", "edge_following")),
]


@pytest.mark.parametrize("settings", RING_SETTINGS, ids=lambda s: "-".join(map(str, *s.items())))
def test_ring_settings_move_the_rings_and_keep_the_panel_in_one_piece(settings: dict):
    usual, moved = draw("hex_flower_of_life"), draw("hex_flower_of_life", **settings)
    assert moved.geometry_hash != usual.geometry_hash
    assert moved.validation.export_allowed
    assert moved.validation.piece_count == 1
    assert len(moved.bridges_added) <= len(usual.bridges_added)  # ribs stay joined without rescue tabs
    assert moved.geometry_hash == draw("hex_flower_of_life", **settings).geometry_hash


def test_every_distribution_gives_its_own_drawing():
    laws = ("uniform", "geometric", "logarithmic", "power_law", "fibonacci", "equal_area", "edge_following")
    assert len({draw("stella", draft=True, layout__distribution=law).geometry_hash for law in laws}) == len(laws)


def test_ribs_keep_their_width_when_the_rings_move():
    def typical_rib(result: PipelineResult) -> float:
        # The same area lost on both sides of every rib, so area divided by half the outline is the mean width
        area = result.retained_geometry.area
        return 2.0 * area / result.retained_geometry.length

    usual = typical_rib(draw("oct_superformula_bloom"))
    assert typical_rib(draw("oct_superformula_bloom", layout__ring_growth_ratio=1.5)) == pytest.approx(usual, rel=0.12)


def test_ring_spacing_sets_how_far_the_inner_rings_reach():
    rings = int(get_preset_recipe("oct_superformula_bloom").parameters["layout.ring_count"])

    def material_within(result: PipelineResult, radius: float) -> float:
        return result.retained_geometry.intersection(shapely.Point(0, 0).buffer(radius)).area

    reach = 15.0 * (rings - 1)
    usual, close = draw("oct_superformula_bloom"), draw("oct_superformula_bloom", layout__ring_spacing_mm=15.0)
    assert material_within(close, reach) > 1.3 * material_within(usual, reach)


def test_shift_turns_the_centre_and_leaves_the_edge():
    usual, turned = draw("oct_superformula_bloom"), draw("oct_superformula_bloom", layout__angular_shift_per_ring_deg=10.0)

    def ring(result: PipelineResult, radius: float) -> shapely.Geometry:
        circle = shapely.Point(0, 0).buffer(radius, quad_segs=90).exterior
        return circle.intersection(result.retained_geometry)

    radius = usual.envelope.inscribed_radius_mm
    edge = ring(usual, 0.985 * radius).symmetric_difference(ring(turned, 0.985 * radius)).length
    middle = ring(usual, 0.2 * radius).symmetric_difference(ring(turned, 0.2 * radius)).length
    assert edge < 0.05 * 2 * math.pi * 0.985 * radius
    assert middle > 0.1 * 2 * math.pi * 0.2 * radius


@pytest.mark.parametrize("tension", [0.0, 0.2, 0.8, 1.0])
def test_tension_shapes_curves(tension: float):
    result = draw("stella", curvature__tension=tension)
    assert result.geometry_hash != draw("stella").geometry_hash
    assert result.validation.export_allowed


def test_corner_rounding_rounds_pointed_ribs():
    usual, rounded = draw("algo_nested_starburst"), draw("algo_nested_starburst", motif__corner_rounding_mm=6.0)
    assert rounded.geometry_hash != usual.geometry_hash
    assert rounded.validation.piece_count == 1


@pytest.mark.parametrize("preset", ["algo_branching_veins", "algo_pythagoras_tree", "algo_barnsley_ifs"])
def test_child_count_changes_every_branching_pattern(preset: str):
    results = [draw(preset, recursion__child_count=n) for n in (1, 2, 3, 4)]
    assert len({r.geometry_hash for r in results}) == 4
    assert all(r.validation.export_allowed for r in results)
    assert results[1].geometry_hash == draw(preset).geometry_hash


@pytest.mark.parametrize("preset", ["algo_lotus_whorl", "algo_nested_teardrops", "algo_pinecone_scales", "algo_quatrefoil_trefoil"])
def test_orientation_turns_placed_motifs(preset: str):
    ways = ("radial", "tangential", "upright", "alternating", "follow_curve")
    assert len({draw(preset, draft=True, motif__orientation=way).geometry_hash for way in ways}) == len(ways)


def test_second_pattern_repeats_and_medallions():
    second = {"motif__secondary": "polar_rose"}
    usual = draw("compass_12", **second)
    assert draw("compass_12", **second, symmetry__secondary_order=5).geometry_hash != usual.geometry_hash
    few = draw("compass_12", **second, variation__secondary_probability=0.3)
    all_places = draw("compass_12", **second, variation__secondary_probability=1.0)
    assert len({usual.geometry_hash, few.geometry_hash, all_places.geometry_hash}) == 3
    assert few.validation.piece_count == all_places.validation.piece_count == 1


def test_medallions_are_evenly_spaced_under_strict_symmetry():
    result = draw("compass_12", motif__secondary="polar_rose", variation__secondary_probability=0.5)
    turned = shapely.affinity.rotate(result.retained_geometry, 180.0, origin=(0, 0))
    assert result.retained_geometry.symmetric_difference(turned).area < 0.01 * result.retained_geometry.area


def test_thick_stock_asks_for_wider_webs():
    def codes(thickness: float) -> set[str]:
        return {f.code for f in draw("compass_12", mfg__stock_thickness_mm=thickness).validation.findings}

    assert "THIN_FOR_STOCK" not in codes(3.175)
    assert "THIN_FOR_STOCK" in codes(25.4)


def test_short_segments_are_merged():
    def shortest(result: PipelineResult) -> float:
        rings = [np.asarray(c.points) for c in result.contours]
        return min(float(np.hypot(*(r - np.roll(r, 1, axis=0)).T).min()) for r in rings)

    merged = draw("compass_12", mfg__min_segment_length_mm=1.0)
    assert shortest(draw("compass_12")) < 0.5
    assert shortest(merged) >= 0.99
    usual = draw("compass_12").retained_geometry
    assert merged.retained_geometry.symmetric_difference(usual).area < 0.01 * usual.area


@pytest.mark.parametrize("layers", [1, 3])
def test_openings_get_the_minimum_radius_on_every_layer(layers: int):
    recipe = get_preset_recipe("penrose_square")
    recipe.multilayer.update({"layer_count": layers, "backing_style": "open_frame"})
    recipe.parameters["mfg.min_internal_radius_mm"] = 3.0
    for layer in build_multilayer_stack(recipe).layers:
        for part in shapely.get_parts(layer.retained_geometry):
            for ring in part.interiors:
                hole = shapely.Polygon(ring)
                if 4.0 * hole.area / hole.length < 14.0:
                    continue  # small openings get the largest radius that fits
                soft = hole.buffer(-2.8).buffer(2.8, quad_segs=24)
                assert hole.difference(soft).area < 0.6


def test_designs_from_before_1_1_keep_their_drawing():
    for preset in ("stella", "luna", "rect_botanical_2to1"):
        recipe = get_preset_recipe(preset)
        old = recipe.to_dict()
        old.update(schema_version="1.0.0", engine_version="1.0.0")
        old["parameters"].update({
            "symmetry.secondary_order": 16, "motif.corner_rounding_mm": 0.8, "layout.ring_spacing_mm": 28.0,
            "layout.ring_growth_ratio": 1.25, "layout.angular_shift_per_ring_deg": 22.5, "mfg.min_segment_length_mm": 0.3,
            "variation.secondary_probability": 0.35, "variation.scale_jitter": 0.2, "motif.orientation": "upright",
        })
        opened = DesignRecipe.from_dict(old)
        assert opened.schema_version == SCHEMA_VERSION
        assert run_pipeline(opened).geometry_hash == run_pipeline(recipe).geometry_hash
        assert all(opened.parameters[key] == value for key, value in _UNUSED_BEFORE_1_1.items())
        # A design saved now keeps what the user sets
        saved = recipe.to_dict()
        saved["parameters"]["layout.ring_growth_ratio"] = 1.25
        assert DesignRecipe.from_dict(saved).parameters["layout.ring_growth_ratio"] == 1.25


def test_all_80_settings_change_some_design():
    """A control that does nothing is worse than none."""
    used: set[str] = set()
    for preset in ("stella", "luna", "algo_lissajous_curve", "algo_branching_veins", "algo_lotus_whorl", "algo_spiral_whorl",
                   "algo_islamic_star_strapwork", "algo_voronoi_cells", "algo_hypotrochoid", "algo_epitrochoid", "algo_truchet_tiles",
                   "algo_gielis_superformula", "algo_inscribed_polygons", "algo_spherical_stereographic", "algo_chair_pinwheel_tiling",
                   "algo_vogel_phyllotaxis", "algo_nested_teardrops", "algo_celtic_knot", "algo_nested_starburst", "oct_star_lattice"):
        recipe = get_preset_recipe(preset)
        recipe.parameters.update({"motif.secondary": "polar_rose", "variation.secondary_probability": 0.5})
        used |= set(run_pipeline(recipe, draft=True).used_parameters)
    missing = set(get_preset_recipe("stella").parameters) - used
    assert missing <= {"global.aspect_ratio", "symmetry.alternating_rotation_deg"}, missing  # needs alternating radial
