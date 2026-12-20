"""Curated reproducible preset library (20+ compositions, >=3 per outer shape) + 1 test preset per algorithm."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from mandala_core.constructions import ensure_constructions_loaded, list_constructions
from mandala_core.recipe import DesignRecipe
from mandala_core.registry import get_default_envelope_options, get_default_multilayer, get_default_parameters


@dataclass(frozen=True)
class PresetEntry:
    id: str
    name: str
    description: str
    shape: str
    category: str  # "featured" | "curated" | "algorithm_test"
    recipe_overrides: dict[str, Any]
    envelope_overrides: dict[str, Any]
    multilayer_overrides: dict[str, Any]
    algorithm_coefficients: dict[str, Any]

    def build_recipe(self) -> DesignRecipe:
        params = get_default_parameters()
        params.update(self.recipe_overrides)
        env = get_default_envelope_options()
        env.update(self.envelope_overrides)
        ml = get_default_multilayer()
        ml.update(self.multilayer_overrides)
        return DesignRecipe(
            name=self.name,
            preset_id=self.id,
            parameters=params,
            envelope_options=env,
            multilayer=ml,
            algorithm_coefficients=dict(self.algorithm_coefficients),
        ).normalize_and_validate()


def _make(
    pid: str,
    name: str,
    desc: str,
    shape: str,
    cat: str,
    params: dict[str, Any],
    env: dict[str, Any] | None = None,
    ml: dict[str, Any] | None = None,
    coeff: dict[str, Any] | None = None,
) -> PresetEntry:
    merged = {"global.base_shape": shape}
    merged.update(params)
    return PresetEntry(
        id=pid,
        name=name,
        description=desc,
        shape=shape,
        category=cat,
        recipe_overrides=merged,
        envelope_overrides=env or {},
        multilayer_overrides=ml or {},
        algorithm_coefficients=coeff or {},
    )


CURATED_PRESETS: tuple[PresetEntry, ...] = (
    # --- SQUARE (5 curated, including opening design Stella & 7-layer stack) ---
    _make(
        "stella",
        "Stella",
        "Square with nested 8-point star, pointed petals in a central diamond, and recursive L/2 corner rosettes.",
        "square",
        "featured",
        {
            "global.width_mm": 304.8,
            "motif.primary": "islamic_star_strapwork",
            "symmetry.order": 8,
            "motif.petal_count": 8,
            "motif.tip_sharpness": 0.9,
            "recursion.max_depth": 3,
            "layout.ring_material_width_mm": 3.2,
            "frame.material_width_mm": 6.0,
            "frame.corner_treatment": "sharp",
            "layout.central_opening_mm": 0.0,
            "interconnect.bridge_count": 0,
            "variation.seed": 20260101,
        },
    ),
    _make(
        "stella_7_layer",
        "Stella 7-Layer Shadowbox",
        "Seven 1/8-inch (3.175 mm) strictly nested layers (22.225 mm total) with layer-3 accent circles and solid backing.",
        "square",
        "featured",
        {
            "global.width_mm": 304.8,
            "motif.primary": "islamic_star_strapwork",
            "symmetry.order": 8,
            "recursion.max_depth": 2,
            "layout.ring_material_width_mm": 3.4,
            "frame.material_width_mm": 8.0,
            "layout.central_opening_mm": 0.0,
            "interconnect.bridge_count": 0,
            "variation.seed": 20260707,
        },
        env={"stack_mode": "strictly_nested"},
        ml={
            "layer_count": 7,
            "thickness_per_layer_mm": 3.175,
            "material_expansion_mm": 1.4,
            "motif_visibility": "layer3_circles",
            "backing_style": "solid_silhouette",
            "registration_placement": "off",
            "material_palette": "walnut_gradient",
        },
    ),
    _make(
        "sierpinski_carpet_square",
        "Sierpinski Architectural Carpet",
        "Recursive 3x3 rectangular partition with structural cross-ties inside a square frame.",
        "square",
        "curated",
        {
            "global.width_mm": 304.8,
            "motif.primary": "sierpinski_carpet",
            "recursion.max_depth": 2,
            "layout.ring_material_width_mm": 3.4,
            "frame.material_width_mm": 7.0,
            "layout.central_opening_mm": 0.0,
            "variation.seed": 20260102,
        },
    ),
    _make(
        "voronoi_lattice_square",
        "Centroidal Voronoi Lattice",
        "Lloyd-relaxed symmetric Voronoi cellular screen in a nested square frame.",
        "square",
        "curated",
        {
            "global.width_mm": 304.8,
            "motif.primary": "voronoi_cells",
            "symmetry.order": 8,
            "layout.ring_count": 3,
            "motif.internal_subdivisions": 2,
            "layout.ring_material_width_mm": 3.2,
            "frame.treatment": "nested",
            "frame.band_count": 2,
            "variation.seed": 20260103,
        },
    ),
    _make(
        "penrose_square",
        "Penrose Quasicrystal Panel",
        "Five-fold Penrose P3 rhomb subdivision framed in a crisp square border.",
        "square",
        "curated",
        {
            "global.width_mm": 304.8,
            "motif.primary": "penrose_tiling",
            "recursion.max_depth": 3,
            "layout.ring_material_width_mm": 2.8,
            "frame.material_width_mm": 7.0,
            "layout.central_opening_mm": 0.0,
            "variation.seed": 20260104,
        },
    ),

    # --- CIRCLE (5 curated, including Luna, Felce Framed, Compass 12) ---
    _make(
        "luna",
        "Luna",
        "Circular rim, 8 tangent satellite disks (each with 6 sub-satellites), counter-rotating spiral flowers, and filled interstices.",
        "circle",
        "featured",
        {
            "global.width_mm": 304.8,
            "motif.primary": "tangent_ring_packing",
            "symmetry.order": 8,
            "motif.petal_count": 6,
            "recursion.max_depth": 1,
            "curvature.spiral_turns": 0.2,
            "layout.ring_material_width_mm": 2.8,
            "frame.material_width_mm": 4.5,
            "layout.central_opening_mm": 0.0,
            "interconnect.bridge_count": 0,
            "variation.seed": 20260201,
        },
    ),
    _make(
        "felce",
        "Felce (Framed Botanical)",
        "Eight alternating fern leaves with recursive venation fitted cleanly inside a circular frame with verified radial bridges.",
        "circle",
        "featured",
        {
            "global.width_mm": 304.8,
            "motif.primary": "lsystem_botanical",
            "symmetry.order": 8,
            "motif.tip_sharpness": 0.84,
            "motif.internal_subdivisions": 6,
            "recursion.max_depth": 1,
            "layout.ring_material_width_mm": 3.0,
            "frame.material_width_mm": 5.5,
            "layout.central_opening_mm": 8.0,
            "interconnect.bridge_count": 8,
            "interconnect.bridge_width_mm": 3.2,
            "variation.seed": 20260202,
        },
    ),
    _make(
        "compass_12",
        "Compass 12",
        "Twelve overlapping equal circles replicated every 30 degrees with center closure and circular frame.",
        "circle",
        "featured",
        {
            "global.width_mm": 304.8,
            "motif.primary": "compass_rosette",
            "symmetry.order": 12,
            "layout.ring_count": 1,
            "layout.ring_material_width_mm": 4.2,
            "frame.material_width_mm": 6.0,
            "layout.central_opening_mm": 12.0,
            "interconnect.bridge_count": 0,
            "variation.seed": 20260203,
        },
        coeff={"variant": "compass_12"},
    ),
    _make(
        "apollonian_medallion",
        "Apollonian Gasket Medallion",
        "Descartes' theorem mutually tangent circle packing in a circular medallion.",
        "circle",
        "curated",
        {
            "global.width_mm": 304.8,
            "motif.primary": "apollonian_gasket",
            "recursion.max_depth": 3,
            "recursion.min_child_extent_mm": 10.0,
            "layout.ring_material_width_mm": 2.8,
            "frame.material_width_mm": 5.5,
            "layout.central_opening_mm": 0.0,
            "variation.seed": 20260204,
        },
    ),
    _make(
        "vogel_sunflower_circle",
        "Vogel Phyllotaxis Sunflower",
        "Golden-angle (137.508 deg) phyllotaxis cells joined along 8 and 13 Fibonacci parastichy spirals.",
        "circle",
        "curated",
        {
            "global.width_mm": 304.8,
            "motif.primary": "vogel_phyllotaxis",
            "layout.ring_count": 4,
            "layout.motifs_per_ring": 10,
            "layout.ring_material_width_mm": 2.8,
            "frame.material_width_mm": 6.0,
            "layout.central_opening_mm": 0.0,
            "variation.seed": 20260205,
        },
    ),

    # --- RECTANGLE (4 curated: 2:1 botanical screen, 3:1 architectural screen, 16:9, guilloche) ---
    _make(
        "rect_botanical_2to1",
        "Botanical Screen (2:1)",
        "Long 2:1 rectangular botanical screen with populated corners and side rosette extensions.",
        "rectangle",
        "featured",
        {
            "global.width_mm": 457.2,
            "global.height_mm": 228.6,
            "global.aspect_ratio": 2.0,
            "motif.primary": "islamic_star_strapwork",
            "motif.secondary": "lsystem_botanical",
            "symmetry.order": 8,
            "recursion.max_depth": 2,
            "layout.ring_material_width_mm": 3.0,
            "frame.material_width_mm": 7.0,
            "frame.corner_treatment": "rosette",
            "layout.central_opening_mm": 0.0,
            "variation.seed": 20260301,
        },
    ),
    _make(
        "rect_gallery_3to1",
        "Architectural Gallery Panel (3:1)",
        "Wide 3:1 rectangular rosette panel demonstrating continuous side population and structural frame.",
        "rectangle",
        "featured",
        {
            "global.width_mm": 540.0,
            "global.height_mm": 180.0,
            "global.aspect_ratio": 3.0,
            "motif.primary": "islamic_star_strapwork",
            "symmetry.order": 8,
            "recursion.max_depth": 2,
            "layout.ring_material_width_mm": 2.8,
            "frame.material_width_mm": 7.0,
            "layout.central_opening_mm": 0.0,
            "variation.seed": 20260302,
        },
    ),
    _make(
        "rect_16x9_hex",
        "16x9 Mirrored Hexagonal Screen",
        "16x9 inch rectangular screen combining Delaunay crystal cells with a continuous border.",
        "rectangle",
        "curated",
        {
            "global.width_mm": 406.4,
            "global.height_mm": 228.6,
            "global.aspect_ratio": 1.777778,
            "motif.primary": "delaunay_mesh",
            "symmetry.order": 6,
            "layout.ring_count": 3,
            "layout.ring_material_width_mm": 3.2,
            "frame.material_width_mm": 8.0,
            "layout.central_opening_mm": 0.0,
            "variation.seed": 20260303,
        },
    ),
    _make(
        "rect_carpet_panel",
        "Recursive Partition Transom",
        "2:1 rectangular Sierpinski partition panel for architectural transom grilles.",
        "rectangle",
        "curated",
        {
            "global.width_mm": 400.0,
            "global.height_mm": 200.0,
            "global.aspect_ratio": 2.0,
            "motif.primary": "sierpinski_carpet",
            "recursion.max_depth": 2,
            "layout.ring_material_width_mm": 3.2,
            "frame.material_width_mm": 7.5,
            "layout.central_opening_mm": 0.0,
            "variation.seed": 20260304,
        },
    ),

    # --- HEXAGON (4 curated: honeycomb+snowflakes, flower of life, sierpinski hex, polar rose) ---
    _make(
        "hex_honeycomb_snowflake",
        "Hexagonal Honeycomb & Snowflakes",
        "Flat-top regular hexagon with nested 6-fold Koch snowflakes and structural radial spokes.",
        "hexagon",
        "featured",
        {
            "global.width_mm": 304.8,
            "motif.primary": "koch_snowflake",
            "symmetry.order": 6,
            "motif.polygon_sides": 6,
            "recursion.max_depth": 2,
            "layout.ring_count": 3,
            "layout.ring_material_width_mm": 3.0,
            "frame.material_width_mm": 6.5,
            "layout.central_opening_mm": 0.0,
            "variation.seed": 20260401,
        },
        env={"polygon_orientation": "flat_top"},
    ),
    _make(
        "hex_flower_of_life",
        "Flower of Life Hexagon",
        "Point-top regular hexagon enclosing the classical 90-petal Flower of Life lattice.",
        "hexagon",
        "curated",
        {
            "global.width_mm": 304.8,
            "motif.primary": "compass_rosette",
            "symmetry.order": 6,
            "layout.ring_count": 3,
            "layout.ring_material_width_mm": 3.2,
            "frame.material_width_mm": 6.5,
            "layout.central_opening_mm": 0.0,
            "interconnect.bridge_count": 0,
            "frame.corner_treatment": "sharp",
            "variation.seed": 20260402,
        },
        env={"polygon_orientation": "point_top"},
        coeff={"variant": "flower_of_life_lattice"},
    ),
    _make(
        "hex_sierpinski_crystal",
        "Hexagonal Sierpinski Crystal",
        "Six-sector Sierpinski triangle mandala inside a flat-top hexagon.",
        "hexagon",
        "curated",
        {
            "global.width_mm": 304.8,
            "motif.primary": "sierpinski_triangle",
            "symmetry.order": 6,
            "recursion.max_depth": 3,
            "layout.ring_material_width_mm": 2.8,
            "frame.material_width_mm": 6.0,
            "layout.central_opening_mm": 0.0,
            "variation.seed": 20260403,
        },
    ),
    _make(
        "hex_golden_pentagons",
        "Golden Ratio Pentagram Hex",
        "Recursive golden-ratio pentagons centered in a hexagonal border with radial bridges.",
        "hexagon",
        "curated",
        {
            "global.width_mm": 304.8,
            "motif.primary": "golden_pentagons",
            "recursion.max_depth": 2,
            "layout.ring_material_width_mm": 3.0,
            "frame.material_width_mm": 6.5,
            "interconnect.bridge_count": 6,
            "layout.central_opening_mm": 0.0,
            "variation.seed": 20260404,
        },
    ),

    # --- OCTAGON (4 curated: octagonal star lattice, guilloche, hypotrochoid, superformula) ---
    _make(
        "oct_star_lattice",
        "Octagonal Star Lattice",
        "Regular flat-top octagon with 8-fold Islamic star strapwork and nested petals.",
        "octagon",
        "featured",
        {
            "global.width_mm": 304.8,
            "motif.primary": "islamic_star_strapwork",
            "symmetry.order": 8,
            "motif.star_points": 8,
            "motif.petal_count": 8,
            "recursion.max_depth": 2,
            "layout.ring_material_width_mm": 3.2,
            "frame.material_width_mm": 7.0,
            "frame.treatment": "nested",
            "frame.band_count": 2,
            "layout.central_opening_mm": 0.0,
            "variation.seed": 20260501,
        },
    ),
    _make(
        "oct_guilloche_rosette",
        "Octagonal Guilloche Engine-Turn",
        "Nested harmonic guilloche wave envelopes anchored in a regular octagon.",
        "octagon",
        "curated",
        {
            "global.width_mm": 304.8,
            "motif.primary": "guilloche_envelope",
            "symmetry.order": 8,
            "layout.ring_count": 4,
            "curvature.wave_frequency": 8.0,
            "curvature.wave_amplitude_mm": 7.0,
            "layout.ring_material_width_mm": 2.8,
            "frame.material_width_mm": 6.5,
            "layout.central_opening_mm": 0.0,
            "variation.seed": 20260502,
        },
    ),
    _make(
        "oct_hypotrochoid_spire",
        "Hypotrochoid Octagon",
        "Closed rational hypotrochoid rosette framed in a point-top octagon.",
        "octagon",
        "curated",
        {
            "global.width_mm": 304.8,
            "motif.primary": "hypotrochoid",
            "motif.petal_count": 8,
            "motif.internal_subdivisions": 3,
            "layout.ring_material_width_mm": 3.2,
            "frame.material_width_mm": 6.5,
            "interconnect.bridge_count": 8,
            "layout.central_opening_mm": 0.0,
            "variation.seed": 20260503,
        },
        env={"polygon_orientation": "point_top"},
    ),
    _make(
        "oct_superformula_bloom",
        "Gielis Superformula Bloom",
        "Concentric 8-lobe Gielis superformula bands in a regular octagon.",
        "octagon",
        "curated",
        {
            "global.width_mm": 304.8,
            "motif.primary": "gielis_superformula",
            "motif.petal_count": 8,
            "layout.ring_count": 4,
            "curvature.exponent": 1.1,
            "layout.ring_material_width_mm": 3.0,
            "frame.material_width_mm": 6.5,
            "layout.central_opening_mm": 0.0,
            "variation.seed": 20260504,
        },
    ),
)

CURATED_PRESET_MAP: dict[str, PresetEntry] = {p.id: p for p in CURATED_PRESETS}


def get_preset_recipe(preset_id: str) -> DesignRecipe:
    """Return a validated DesignRecipe for a curated preset or an auto-generated algorithm test preset."""
    if preset_id in CURATED_PRESET_MAP:
        return CURATED_PRESET_MAP[preset_id].build_recipe()

    ensure_constructions_loaded()
    if preset_id.startswith("algo_"):
        cid = preset_id[len("algo_"):]
    else:
        cid = preset_id

    for spec in list_constructions():
        if spec["id"] == cid:
            params = get_default_parameters()
            params["global.base_shape"] = "circle" if spec["group"] in ("circle_systems", "non_euclidean_fields") else "square"
            params["motif.primary"] = cid
            params["recursion.max_depth"] = 2
            params["layout.ring_material_width_mm"] = 3.0
            params["layout.central_opening_mm"] = 0.0
            params["interconnect.bridge_count"] = 8
            return DesignRecipe(
                name=f"Preset: {spec['name']}",
                preset_id=f"algo_{cid}",
                parameters=params,
            ).normalize_and_validate()

    raise KeyError(f"Unknown preset_id '{preset_id}'")


def list_presets(include_algorithm_presets: bool = True) -> list[dict[str, Any]]:
    """List curated presets and optionally 1 test preset per registered construction."""
    out = [
        {
            "id": p.id,
            "name": p.name,
            "description": p.description,
            "shape": p.shape,
            "category": p.category,
            "layer_count": int(p.multilayer_overrides.get("layer_count", 1)),
        }
        for p in CURATED_PRESETS
    ]
    if include_algorithm_presets:
        ensure_constructions_loaded()
        for spec in list_constructions():
            out.append(
                {
                    "id": f"algo_{spec['id']}",
                    "name": f"{spec['name']} (Test Preset)",
                    "description": spec["equation_ref"],
                    "shape": "circle" if spec["group"] in ("circle_systems", "non_euclidean_fields") else "square",
                    "category": "algorithm_test",
                    "layer_count": 1,
                }
            )
    return out
