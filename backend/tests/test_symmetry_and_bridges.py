"""Reflection, rotation of every second repeat, and bridge orientation, which work since 1.2.0."""

from __future__ import annotations

import math

import pytest
import shapely
from shapely.affinity import rotate, scale

from mandala_core.even_bridges import bridge_evenly
from mandala_core.multilayer import build_multilayer_stack
from mandala_core.pipeline import PipelineResult, run_pipeline
from mandala_core.presets import get_preset_recipe, list_presets
from mandala_core.recipe import _UNUSED_BEFORE_1_2, DesignRecipe
from mandala_core.sector_symmetry import find_repeats

TURN = {"symmetry__type": "alternating_radial"}


def draw(preset: str, draft: bool = False, **settings: object) -> PipelineResult:
    recipe = get_preset_recipe(preset)
    recipe.parameters.update({key.replace("__", "."): value for key, value in settings.items()})
    return run_pipeline(recipe, draft=draft)


def measured(result: PipelineResult) -> tuple[int, bool]:
    found = find_repeats(result.retained_geometry, 0.9 * result.envelope.inscribed_radius_mm)
    return found.order, found.mirrored


def differs(a: shapely.Geometry, b: shapely.Geometry) -> float:
    return a.symmetric_difference(b).area / a.area


@pytest.mark.parametrize("preset", ["compass_12", "felce", "penrose_square", "hex_flower_of_life", "stella"])
def test_off_takes_the_mirror_symmetry_away_and_keeps_the_repeats(preset: str):
    usual, off = draw(preset), draw(preset, symmetry__reflection="off")
    assert measured(usual)[1] and measured(off) == (measured(usual)[0], False)
    assert off.validation.export_allowed and off.validation.piece_count == 1
    assert len(off.bridges_added) <= len(usual.bridges_added)  # ribs stay joined


@pytest.mark.parametrize("preset", ["algo_inscribed_polygons", "algo_tangent_ring_packing", "algo_barnsley_ifs"])
def test_turning_patterns_can_be_mirrored(preset: str):
    usual = draw(preset, interconnect__bridge_count=0)
    order = measured(usual)[0]
    local = draw(preset, interconnect__bridge_count=0, symmetry__reflection="local_motif")
    whole = draw(preset, interconnect__bridge_count=0, symmetry__reflection="whole_sector")
    assert len({usual.geometry_hash, local.geometry_hash, whole.geometry_hash}) == 3
    assert measured(local) == (order, True)
    assert measured(whole) == (order // 2, True)  # two neighbours, one the image of the other, make one repeat
    assert local.validation.export_allowed and whole.validation.export_allowed


def test_a_pattern_without_repeats_gets_two_equal_halves():
    result = draw("algo_vogel_phyllotaxis", symmetry__reflection="whole_sector", interconnect__bridge_count=0)
    assert result.validation.export_allowed
    solid = result.retained_geometry
    axis = math.degrees(find_repeats(solid, 0.9 * result.envelope.inscribed_radius_mm).axis)
    image = rotate(scale(rotate(solid, -axis, origin=(0, 0)), yfact=-1, origin=(0, 0)), axis, origin=(0, 0))
    middle = shapely.Point(0, 0).buffer(0.8 * result.envelope.inscribed_radius_mm)
    assert differs(solid.intersection(middle), image.intersection(middle)) < 0.06


def test_every_second_repeat_is_turned():
    usual, turned = draw("felce"), draw("felce", **TURN, symmetry__alternating_rotation_deg=15.0)
    assert measured(usual)[0] == 8 and measured(turned)[0] == 4
    assert turned.geometry_hash != draw("felce", **TURN, symmetry__alternating_rotation_deg=-15.0).geometry_hash
    assert turned.validation.export_allowed and turned.validation.piece_count == 1


def test_rotation_needs_alternating_radial_and_is_limited():
    usual = draw("felce", draft=True)
    assert draw("felce", draft=True, symmetry__alternating_rotation_deg=15.0).geometry_hash == usual.geometry_hash
    assert draw("felce", draft=True, **TURN).geometry_hash == usual.geometry_hash
    far, farther = (draw("felce", draft=True, **TURN, symmetry__alternating_rotation_deg=a) for a in (60.0, 180.0))
    assert far.geometry_hash == farther.geometry_hash != usual.geometry_hash
    assert "20° with 8 repeats" in far.parameter_notes["symmetry.alternating_rotation_deg"]


def test_support_bars_follow_the_orientation():
    ways = ("symmetry_aware", "diagonal", "tangential", "shortest_valid")
    bars = [draw("penrose_square", interconnect__bridge_orientation=way, interconnect__bridge_count=7) for way in ways]
    assert len({b.geometry_hash for b in bars}) == len(ways)
    assert all(b.validation.export_allowed for b in bars)
    assert draw("penrose_square", interconnect__bridge_orientation="radial", interconnect__bridge_count=7).geometry_hash == bars[0].geometry_hash


@pytest.mark.parametrize(("way", "expected"), [("radial", 0.0), ("diagonal", 45.0), ("tangential", 90.0)])
def test_bridges_for_loose_parts_follow_the_orientation(way: str, expected: float):
    result = draw("algo_metaball_contours", interconnect__bridge_count=0, interconnect__bridge_orientation=way)
    assert result.validation.piece_count == 1
    shortest = draw("algo_metaball_contours", interconnect__bridge_count=0).bridges_added
    followed = 0
    for bridge in result.bridges_added:
        (x0, y0), (x1, y1) = bridge["start_mm"], bridge["end_mm"]
        tilt = (math.degrees(math.atan2(y1 - y0, x1 - x0)) - math.degrees(math.atan2(y0, x0)) - expected) % 180.0
        followed += min(tilt, 180.0 - tilt) < 2.0
    assert followed >= 0.9 * len(result.bridges_added) and len(shortest) == len(result.bridges_added)


def test_bridges_of_uploaded_motifs_follow_the_orientation():
    inner = shapely.Point(0, 0).buffer(20).exterior.buffer(2)
    dots = [shapely.Point(35 * math.cos(a), 35 * math.sin(a)).buffer(4) for a in (2 * math.pi * k / 6 for k in range(6))]
    outer = shapely.Point(0, 0).buffer(50).exterior.buffer(3)
    loose = shapely.union_all([inner, *dots, outer])

    def joined(way: str) -> tuple[shapely.Geometry, list[dict]]:
        return bridge_evenly(loose, [(60.0, 6)], 3.0, 2.0, shapely.Point(0, 0).buffer(60), 2, way)

    usual, _ = joined("symmetry_aware")
    for way in ("diagonal", "tangential"):
        solid, bridges = joined(way)
        assert solid.geom_type == "Polygon" and {b["orientation"] for b in bridges} == {way}
        assert differs(solid, usual) > 0.02
        assert differs(solid, rotate(solid, 60, origin=(0, 0))) < 0.01  # every repeat is held in the same way


def test_layers_use_the_new_settings():
    def second(**settings: object) -> str:
        recipe = get_preset_recipe("algo_inscribed_polygons")
        recipe.multilayer.update({"layer_count": 3, "backing_style": "open_frame"})
        recipe.parameters.update({k.replace("__", "."): v for k, v in settings.items()})
        stack = build_multilayer_stack(recipe)
        assert stack.stack_valid
        return stack.layers[1].geometry_hash

    assert second() != second(symmetry__reflection="local_motif")


def test_notes_explain_choices_without_effect():
    mirrored = draw("compass_12", draft=True, symmetry__reflection="whole_sector")
    assert mirrored.geometry_hash == draw("compass_12", draft=True).geometry_hash
    assert "mirrored already" in mirrored.parameter_notes["symmetry.reflection"]
    assert "not mirrored anyway" in draw("algo_vogel_phyllotaxis", draft=True, symmetry__reflection="off").parameter_notes["symmetry.reflection"]
    assert "no bridge to direct" in mirrored.parameter_notes["interconnect.bridge_orientation"]
    # The second drawing comes from the cache and must carry the same notes
    assert draw("compass_12", draft=True, symmetry__reflection="whole_sector").parameter_notes == mirrored.parameter_notes


def test_designs_from_before_1_2_keep_their_drawing():
    for preset in ("felce", "algo_metaball_contours"):
        recipe = get_preset_recipe(preset)
        old = recipe.to_dict()
        old.update(schema_version="1.1.0", engine_version="1.1.0")
        old["parameters"].update({
            "symmetry.reflection": "off", "symmetry.type": "alternating_radial", "symmetry.alternating_rotation_deg": 20.0,
            "interconnect.bridge_orientation": "tangential",
        })
        opened = DesignRecipe.from_dict(old)
        assert run_pipeline(opened).geometry_hash == run_pipeline(recipe).geometry_hash
        assert {k: opened.parameters[k] for k in _UNUSED_BEFORE_1_2} == _UNUSED_BEFORE_1_2


def test_every_pattern_survives_the_new_settings():
    for preset in list_presets():
        if not preset["id"].startswith("algo_"):
            continue
        for settings in ({"symmetry__reflection": "off"}, {"symmetry__reflection": "local_motif", **TURN, "symmetry__alternating_rotation_deg": 12.0}):
            result = draw(preset["id"], draft=True, **settings, interconnect__bridge_orientation="tangential")
            assert result.validation.export_allowed, (preset["id"], settings)
