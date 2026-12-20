"""Canonical machine-readable parameter registry for Mandala Studio.

Defines:
1. Exactly 80 first-class design parameters across 10 families (7, 7, 9, 12, 8, 8, 7, 6, 10, 6).
2. Explicitly separated supplemental settings:
   - 12 multilayer settings
   - Envelope/layout options (e.g. polygon flat-top vs point-top, inscribed circle composition)
   - View settings, backend settings, export options, and algorithm-specific coefficients.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Literal

ParamType = Literal["float", "int", "uint32", "enum"]

ALLOWED_BASE_SHAPES: tuple[str, ...] = (
    "circle",
    "square",
    "rectangle",
    "hexagon",
    "octagon",
)

# All construction identifiers (18 foundation + extended families).
# Kept synchronized with mandala_core.constructions.
FOUNDATION_CONSTRUCTIONS: tuple[str, ...] = (
    "compass_rosette",        # 1. Compass rosettes, vesica piscis, Seed/Flower of Life
    "tangent_ring_packing",   # 2. Tangent ring packing & nested circle coronas (Luna)
    "apollonian_gasket",      # 3. Apollonian gasket via Descartes' theorem
    "sierpinski_triangle",    # 4. Sierpinski triangle
    "sierpinski_carpet",      # 5. Sierpinski carpet & recursive rectangular partitions
    "koch_snowflake",         # 6. Koch curves & snowflakes
    "vogel_phyllotaxis",      # 7. Fibonacci & Vogel phyllotaxis
    "golden_pentagons",       # 8. Golden-ratio subdivision & recursive pentagons
    "voronoi_cells",          # 9. Voronoi cells (clipped & centroidally relaxed)
    "delaunay_mesh",          # 10. Delaunay triangulation (canonical cocircular rules)
    "lsystem_botanical",      # 11. L-systems, fern venation (Felce), binary/ternary trees
    "hypotrochoid",           # 12. Hypotrochoids & hypocycloids
    "epitrochoid",            # 13. Epitrochoids & epicycloids
    "polar_rose",             # 14. Polar roses & multi-frequency rhodonea
    "gielis_superformula",    # 15. Gielis superformula & superellipses
    "islamic_star_strapwork", # 16. Islamic star polygons, strapwork & geometric rosettes (Stella)
    "penrose_tiling",         # 17. Penrose P2 kite/dart & P3 rhomb subdivision
    "guilloche_envelope",     # 18. Guilloche & nested harmonic curve envelopes
)

EXTENDED_CONSTRUCTIONS: tuple[str, ...] = (
    # Circle systems
    "steiner_chain",
    "arbelos_pappus",
    "ford_circles",
    "circle_inversion",
    "orthogonal_circle_net",
    "farey_circles",
    "inscribed_polygons",
    # Parametric curves
    "lissajous_curve",
    "fourier_epicycles",
    "butterfly_curve",
    "lemniscate",
    "cassini_ovals",
    "cardioid_limacon",
    "nephroid_deltoid_astroid",
    "harmonograph",
    "rolling_circle_family",
    # Spiral and botanical
    "spiral_whorl",
    "parastichy_lattice",
    "lotus_whorl",
    "pinecone_scales",
    "branching_veins",
    "pythagoras_tree",
    "barnsley_ifs",
    "nested_teardrops",
    # Recursive paths
    "hilbert_curve",
    "peano_curve",
    "moore_curve",
    "gosper_curve",
    "levy_c_curve",
    "heighway_dragon",
    "terdragon_curve",
    "cesaro_minkowski",
    "vicsek_htree_cross",
    # Tilings
    "archimedean_tiling",
    "truchet_tiles",
    "cairo_pentagons",
    "ammann_beenker",
    "chair_pinwheel_tiling",
    "multigrid_quasicrystal",
    "kaleidoscope_sectors",
    # Ornament
    "celtic_knot",
    "braid_weave",
    "quatrefoil_trefoil",
    "gothic_tracery",
    "nested_starburst",
    "scallop_fretwork",
    "fan_vault_art_deco",
    "diamond_mosaic",
    # Non-Euclidean and fields
    "poincare_disk_tiling",
    "hyperbolic_rosette",
    "spherical_stereographic",
    "power_diagram",
    "interference_field",
    "metaball_contours",
    "reaction_diffusion",
    "julia_mandelbrot_levelset",
    "harmonic_warped_grid",
)

ALL_CONSTRUCTIONS: tuple[str, ...] = FOUNDATION_CONSTRUCTIONS + EXTENDED_CONSTRUCTIONS
# Repeats a motif stored in the recipe by Upload Design; not one of the mathematical constructions.
UPLOADED_CONSTRUCTION = "uploaded_motif"
SECONDARY_CONSTRUCTIONS: tuple[str, ...] = ("none",) + ALL_CONSTRUCTIONS

FAMILY_ORDER: tuple[str, ...] = (
    "global_geometry",
    "symmetry",
    "fractal_recursion",
    "motif_geometry",
    "radial_layout",
    "curvature_spirals",
    "interconnections",
    "borders_framing",
    "manufacturing",
    "procedural_variation",
)

FAMILY_LABELS: dict[str, str] = {
    "global_geometry": "1. Global Geometry",
    "symmetry": "2. Symmetry",
    "fractal_recursion": "3. Fractal Recursion",
    "motif_geometry": "4. Motif Geometry",
    "radial_layout": "5. Radial Distribution & Layout",
    "curvature_spirals": "6. Curvature & Spirals",
    "interconnections": "7. Interconnections",
    "borders_framing": "8. Borders & Framing",
    "manufacturing": "9. Manufacturing",
    "procedural_variation": "10. Procedural Variation",
}

EXPECTED_FAMILY_COUNTS: dict[str, int] = {
    "global_geometry": 7,
    "symmetry": 7,
    "fractal_recursion": 9,
    "motif_geometry": 12,
    "radial_layout": 8,
    "curvature_spirals": 8,
    "interconnections": 7,
    "borders_framing": 6,
    "manufacturing": 10,
    "procedural_variation": 6,
}


@dataclass(frozen=True)
class ParameterSpec:
    """Single canonical definition for a design parameter."""

    index: int
    key: str
    family: str
    label: str
    param_type: ParamType
    units: str
    step: float | int | None
    default: Any
    min_value: float | int | None = None
    max_value: float | int | None = None
    options: tuple[str, ...] = ()
    random_range: tuple[Any, Any] | tuple[str, ...] | None = None
    dependencies: tuple[str, ...] = ()
    affected_stages: tuple[str, ...] = ("primitives", "boolean", "validate")
    default_locked: bool = False
    essential: bool = False
    help: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "index": self.index,
            "key": self.key,
            "family": self.family,
            "family_label": FAMILY_LABELS.get(self.family, self.family),
            "label": self.label,
            "type": self.param_type,
            "units": self.units,
            "step": self.step,
            "default": self.default,
            "min": self.min_value,
            "max": self.max_value,
            "options": list(self.options),
            "suggested_random_range": list(self.random_range) if self.random_range is not None else None,
            "dependencies": list(self.dependencies),
            "affected_stages": list(self.affected_stages),
            "default_locked": self.default_locked,
            "essential": self.essential,
            "help": self.help,
        }


def _build_registry() -> tuple[ParameterSpec, ...]:
    specs: list[ParameterSpec] = [
        # --- 1. Global geometry (7) ---
        ParameterSpec(
            1, "global.base_shape", "global_geometry", "Base shape", "enum", "none", None,
            "square", options=ALLOWED_BASE_SHAPES, random_range=ALLOWED_BASE_SHAPES,
            affected_stages=("envelope", "primitives", "boolean", "validate"),
            essential=True,
            help="Outer physical panel boundary. Strictly limited to Circle, Square, Rectangle, Hexagon, or Octagon.",
        ),
        ParameterSpec(
            2, "global.width_mm", "global_geometry", "Width", "float", "mm", 0.5,
            304.8, 50.0, 1200.0, random_range=(152.4, 457.2),
            affected_stages=("envelope", "primitives", "boolean", "validate"),
            default_locked=True, essential=True,
            help="Physical outer width in millimeters (default 304.8 mm = 12 in).",
        ),
        ParameterSpec(
            3, "global.height_mm", "global_geometry", "Height", "float", "mm", 0.5,
            304.8, 50.0, 1200.0, random_range=(152.4, 457.2),
            dependencies=("global.base_shape==rectangle",),
            affected_stages=("envelope", "primitives", "boolean", "validate"),
            default_locked=True, essential=True,
            help="Physical outer height in mm. Independently adjustable for Rectangle; derived for constrained shapes.",
        ),
        ParameterSpec(
            4, "global.aspect_ratio", "global_geometry", "Aspect ratio", "float", "ratio", 0.05,
            1.0, 0.041666, 24.0, random_range=(0.5, 2.5),
            dependencies=("global.base_shape==rectangle",),
            affected_stages=("envelope", "primitives", "boolean", "validate"),
            help="Width/height ratio. Editing ratio holds width fixed and updates height for Rectangle.",
        ),
        ParameterSpec(
            5, "global.center_x_offset_pct", "global_geometry", "Center X offset", "float", "%", 0.5,
            0.0, -40.0, 40.0, random_range=(-10.0, 10.0),
            affected_stages=("primitives", "boolean", "validate"),
            help="Horizontal offset of pattern origin as percentage of outer width.",
        ),
        ParameterSpec(
            6, "global.center_y_offset_pct", "global_geometry", "Center Y offset", "float", "%", 0.5,
            0.0, -40.0, 40.0, random_range=(-10.0, 10.0),
            affected_stages=("primitives", "boolean", "validate"),
            help="Vertical offset of pattern origin as percentage of outer height.",
        ),
        ParameterSpec(
            7, "global.rotation_deg", "global_geometry", "Global pattern rotation", "float", "deg", 1.0,
            0.0, 0.0, 360.0, random_range=(0.0, 45.0),
            affected_stages=("primitives", "boolean", "validate"),
            essential=True,
            help="Rotates interior artwork while keeping outer envelope fixed.",
        ),

        # --- 2. Symmetry (7) ---
        ParameterSpec(
            8, "symmetry.type", "symmetry", "Symmetry type", "enum", "none", None,
            "dihedral",
            options=("cyclic", "dihedral", "bilateral", "rectangular_grid", "alternating_radial", "none"),
            random_range=("cyclic", "dihedral", "alternating_radial"),
            affected_stages=("primitives", "boolean", "validate"),
            essential=True,
            help="Alternating radial unlocks the alternating motif rotation, for every pattern. The other types only change the Truchet tiles, when their symmetry preservation is not strict.",
        ),
        ParameterSpec(
            9, "symmetry.order", "symmetry", "Primary rotational order", "int", "count", 1,
            8, 1, 72, random_range=(4, 16),
            affected_stages=("primitives", "boolean", "validate"),
            essential=True,
            help="Number of rotational repetitions around the pattern origin (1–72).",
        ),
        ParameterSpec(
            10, "symmetry.reflection", "symmetry", "Reflection", "enum", "none", None,
            "as_drawn",
            options=("as_drawn", "off", "local_motif", "whole_sector"),
            random_range=("as_drawn", "as_drawn", "off", "whole_sector"),
            affected_stages=("primitives", "boolean", "validate"),
            help="Off curves all repeats to the same side, like a pinwheel. Local motif mirrors every repeat in itself. Whole sector makes neighbouring repeats mirror images of each other. Most patterns are mirrored already, so they only react to Off; spirals and other turning patterns react to the other two.",
        ),
        ParameterSpec(
            11, "symmetry.start_angle_deg", "symmetry", "Starting angular offset", "float", "deg", 1.0,
            0.0, 0.0, 360.0, random_range=(0.0, 90.0),
            affected_stages=("primitives", "boolean", "validate"),
            help="Initial angular orientation of the primary symmetry sector.",
        ),
        ParameterSpec(
            12, "symmetry.alternating_rotation_deg", "symmetry", "Alternating motif rotation", "float", "deg", 1.0,
            0.0, -180.0, 180.0, random_range=(-30.0, 30.0),
            dependencies=("symmetry.type==alternating_radial",),
            affected_stages=("primitives", "boolean", "validate"),
            help="Turns every second repeat around the centre by this angle. The edge of the pattern stays in place. Limited so that neighbouring repeats do not run into each other, for example to 20 degrees with 8 repeats.",
        ),
        ParameterSpec(
            13, "symmetry.secondary_order", "symmetry", "Second pattern repeats (0 = automatic)", "int", "count", 1,
            0, 0, 72, random_range=(6, 24),
            dependencies=("motif.secondary!=none",),
            affected_stages=("primitives", "boolean", "validate"),
            help="How many times the second pattern repeats around its centre. 0 uses the repeats of the main pattern. Also the number of places for medallions.",
        ),
        ParameterSpec(
            14, "symmetry.phase_deg", "symmetry", "Primary/secondary phase", "float", "deg", 0.5,
            22.5, 0.0, 360.0, random_range=(0.0, 45.0),
            affected_stages=("primitives", "boolean", "validate"),
            help="Angular phase shift between primary and secondary motif sets.",
        ),

        # --- 3. Fractal recursion (9) ---
        ParameterSpec(
            15, "recursion.max_depth", "fractal_recursion", "Maximum depth", "int", "levels", 1,
            3, 0, 8, random_range=(1, 4),
            affected_stages=("primitives", "boolean", "validate"),
            essential=True,
            help="Maximum recursion depth (0–8), bounded by workload and min child extent.",
        ),
        ParameterSpec(
            16, "recursion.child_count", "fractal_recursion", "Child count", "int", "count", 1,
            2, 1, 12, random_range=(2, 6),
            affected_stages=("primitives", "boolean", "validate"),
            help="New branches at every fork. Used by Branching Veins, Pythagoras Tree, and Barnsley Fern.",
        ),
        ParameterSpec(
            17, "recursion.child_scale_ratio", "fractal_recursion", "Child scale ratio", "float", "ratio", 0.02,
            0.5, 0.1, 0.95, random_range=(0.35, 0.72),
            affected_stages=("primitives", "boolean", "validate"),
            essential=True,
            help="Scale multiplier applied to each child generation.",
        ),
        ParameterSpec(
            18, "recursion.rotation_per_gen_deg", "fractal_recursion", "Rotation per generation", "float", "deg", 1.0,
            0.0, -180.0, 180.0, random_range=(-45.0, 45.0),
            affected_stages=("primitives", "boolean", "validate"),
            help="Incremental rotation angle applied at each recursive level.",
        ),
        ParameterSpec(
            19, "recursion.branch_angle_deg", "fractal_recursion", "Branch angle", "float", "deg", 1.0,
            30.0, 0.0, 180.0, random_range=(15.0, 60.0),
            affected_stages=("primitives", "boolean", "validate"),
            help="Divergence angle for branching and tree-like constructions.",
        ),
        ParameterSpec(
            20, "recursion.length_decay", "fractal_recursion", "Branch length decay", "float", "ratio", 0.02,
            0.72, 0.2, 0.98, random_range=(0.55, 0.85),
            affected_stages=("primitives", "boolean", "validate"),
            help="Length reduction factor per recursive branch generation.",
        ),
        ParameterSpec(
            21, "recursion.width_decay", "fractal_recursion", "Branch width decay", "float", "ratio", 0.02,
            0.80, 0.3, 1.0, random_range=(0.65, 0.95),
            affected_stages=("primitives", "boolean", "validate"),
            help="Material stroke width decay per recursive generation.",
        ),
        ParameterSpec(
            22, "recursion.min_child_extent_mm", "fractal_recursion", "Minimum child extent", "float", "mm", 0.5,
            8.0, 2.0, 100.0, random_range=(6.0, 18.0),
            affected_stages=("primitives", "boolean", "validate"),
            help="Stops recursion when child bounding extent drops below this threshold in mm.",
        ),
        ParameterSpec(
            23, "recursion.rule", "fractal_recursion", "Recursion rule", "enum", "none", None,
            "uniform",
            options=("uniform", "alternating", "selective", "seeded_stochastic", "substitution"),
            random_range=("uniform", "alternating", "selective"),
            affected_stages=("primitives", "boolean", "validate"),
            help="Rule governing child expansion and substitution.",
        ),

        # --- 4. Motif geometry (12) ---
        ParameterSpec(
            24, "motif.primary", "motif_geometry", "Primary construction", "enum", "none", None,
            "islamic_star_strapwork",
            options=(*ALL_CONSTRUCTIONS, UPLOADED_CONSTRUCTION),
            random_range=FOUNDATION_CONSTRUCTIONS,
            affected_stages=("primitives", "boolean", "validate"),
            essential=True,
            help="Primary mathematical construction family.",
        ),
        ParameterSpec(
            25, "motif.secondary", "motif_geometry", "Secondary construction", "enum", "none", None,
            "none",
            options=SECONDARY_CONSTRUCTIONS,
            random_range=("none", "compass_rosette", "polar_rose", "gielis_superformula", "koch_snowflake"),
            affected_stages=("primitives", "boolean", "validate"),
            essential=True,
            help="Optional secondary construction layered or alternated with the primary motif.",
        ),
        ParameterSpec(
            26, "motif.petal_count", "motif_geometry", "Petal / lobe count", "int", "count", 1,
            8, 3, 48, random_range=(5, 16),
            affected_stages=("primitives", "boolean", "validate"),
            essential=True,
            help="Number of petals, lobes, or radial divisions inside a motif.",
        ),
        ParameterSpec(
            27, "motif.length_ratio", "motif_geometry", "Motif length ratio", "float", "ratio", 0.02,
            0.88, 0.1, 1.5, random_range=(0.55, 1.05),
            affected_stages=("primitives", "boolean", "validate"),
            help="Motif radial length relative to its local cell.",
        ),
        ParameterSpec(
            28, "motif.width_ratio", "motif_geometry", "Motif width ratio", "float", "ratio", 0.02,
            0.45, 0.05, 1.5, random_range=(0.25, 0.75),
            affected_stages=("primitives", "boolean", "validate"),
            help="Motif lateral width relative to its local cell.",
        ),
        ParameterSpec(
            29, "motif.tip_sharpness", "motif_geometry", "Tip sharpness", "float", "exp", 0.05,
            0.90, 0.1, 3.0, random_range=(0.5, 1.6),
            affected_stages=("primitives", "boolean", "validate"),
            help="Exponent controlling petal/leaf tip acuity.",
        ),
        ParameterSpec(
            30, "motif.star_points", "motif_geometry", "Star point count", "int", "count", 1,
            8, 3, 32, random_range=(5, 16),
            affected_stages=("primitives", "boolean", "validate"),
            help="Number of points on star polygons and sunbursts.",
        ),
        ParameterSpec(
            31, "motif.star_inner_ratio", "motif_geometry", "Star inner/outer ratio", "float", "ratio", 0.02,
            0.52, 0.15, 0.92, random_range=(0.35, 0.72),
            affected_stages=("primitives", "boolean", "validate"),
            help="Ratio of inner valley radius to outer tip radius for star motifs.",
        ),
        ParameterSpec(
            32, "motif.polygon_sides", "motif_geometry", "Polygon motif sides", "int", "count", 1,
            6, 3, 24, random_range=(4, 12),
            affected_stages=("primitives", "boolean", "validate"),
            help="Side count for internal polygon motifs (independent of outer panel shape).",
        ),
        ParameterSpec(
            33, "motif.corner_rounding_mm", "motif_geometry", "Motif corner rounding", "float", "mm", 0.1,
            0.0, 0.0, 15.0, random_range=(0.0, 2.5),
            affected_stages=("primitives", "boolean", "validate"),
            help="Rounds the sharp corners and tips of the ribs with this radius. 0 keeps them pointed.",
        ),
        ParameterSpec(
            34, "motif.internal_subdivisions", "motif_geometry", "Internal subdivisions", "int", "count", 1,
            3, 0, 12, random_range=(1, 5),
            affected_stages=("primitives", "boolean", "validate"),
            help="Number of internal ribs, veins, or nested sub-petals.",
        ),
        ParameterSpec(
            35, "motif.orientation", "motif_geometry", "Motif orientation", "enum", "none", None,
            "radial",
            options=("radial", "tangential", "upright", "alternating", "follow_curve"),
            random_range=("radial", "tangential", "alternating"),
            affected_stages=("primitives", "boolean", "validate"),
            help="Direction of every placed motif: outwards, sideways, upright, every second one inwards, or leaning like a spiral arm. Used by patterns made of separate petals, drops, scales, or foils, and by medallions.",
        ),

        # --- 5. Radial distribution and layout (8) ---
        ParameterSpec(
            36, "layout.ring_count", "radial_layout", "Ring / band count", "int", "count", 1,
            3, 1, 12, random_range=(2, 6),
            affected_stages=("primitives", "boolean", "validate"),
            essential=True,
            help="Number of concentric radial rings or layout bands.",
        ),
        ParameterSpec(
            37, "layout.central_opening_mm", "radial_layout", "Central opening radius", "float", "mm", 0.5,
            12.0, 0.0, 120.0, random_range=(0.0, 35.0),
            affected_stages=("primitives", "boolean", "validate"),
            help="Radius of central aperture in mm (0 = solid center).",
        ),
        ParameterSpec(
            38, "layout.ring_spacing_mm", "radial_layout", "Ring spacing (0 = automatic)", "float", "mm", 1.0,
            0.0, 0.0, 150.0, random_range=(0.0, 0.0),
            affected_stages=("primitives", "boolean", "validate"),
            help="Average distance between rings, counted from the centre. The outermost ring takes the rest of the panel. 0 divides the panel evenly.",
        ),
        ParameterSpec(
            39, "layout.ring_material_width_mm", "radial_layout", "Ring material width", "float", "mm", 0.2,
            3.2, 1.0, 25.0, random_range=(2.4, 5.5),
            affected_stages=("primitives", "boolean", "validate"),
            essential=True,
            help="Structural stroke width of ring bands and ribs in mm.",
        ),
        ParameterSpec(
            40, "layout.ring_growth_ratio", "radial_layout", "Ring growth ratio", "float", "ratio", 0.05,
            1.0, 0.5, 2.5, random_range=(0.8, 1.35),
            affected_stages=("primitives", "boolean", "validate"),
            help="Each ring is this many times as wide as the one inside it. 1 keeps the rings of the pattern.",
        ),
        ParameterSpec(
            41, "layout.motifs_per_ring", "radial_layout", "Motifs per ring", "int", "count", 1,
            8, 1, 64, random_range=(6, 16),
            affected_stages=("primitives", "boolean", "validate"),
            help="Number of repeated motifs placed along each band.",
        ),
        ParameterSpec(
            42, "layout.angular_shift_per_ring_deg", "radial_layout", "Angular shift per ring", "float", "deg", 0.5,
            0.0, -180.0, 180.0, random_range=(-20.0, 20.0),
            affected_stages=("primitives", "boolean", "validate"),
            help="Turns each ring by this angle relative to the ring outside it, which gives the pattern a swirl. The outer edge stays in place.",
        ),
        ParameterSpec(
            43, "layout.distribution", "radial_layout", "Distribution", "enum", "none", None,
            "uniform",
            options=("uniform", "geometric", "logarithmic", "power_law", "fibonacci", "equal_area", "edge_following"),
            random_range=("uniform", "geometric", "fibonacci", "equal_area", "edge_following"),
            affected_stages=("primitives", "boolean", "validate"),
            help="How ring widths change from the centre outwards. Edge following bends the rings towards the outline of the panel.",
        ),

        # --- 6. Curvature and spirals (8) ---
        ParameterSpec(
            44, "curvature.tension", "curvature_spirals", "Curve tension", "float", "ratio", 0.05,
            0.5, 0.0, 1.0, random_range=(0.2, 0.85),
            affected_stages=("primitives", "boolean", "validate"),
            help="Above 0.5 pulls curved ribs straight, so petals turn into diamonds. Below 0.5 smooths them. 0.5 keeps the curves of the pattern.",
        ),
        ParameterSpec(
            45, "curvature.spiral_turns", "curvature_spirals", "Spiral sweep", "float", "turns", 0.05,
            0.35, -6.0, 6.0, random_range=(-1.5, 1.5),
            affected_stages=("primitives", "boolean", "validate"),
            help="Total angular sweep in full turns for spiral constructions.",
        ),
        ParameterSpec(
            46, "curvature.spiral_handedness", "curvature_spirals", "Spiral handedness", "enum", "none", None,
            "alternating",
            options=("clockwise", "counterclockwise", "alternating"),
            random_range=("clockwise", "counterclockwise", "alternating"),
            affected_stages=("primitives", "boolean", "validate"),
            help="Direction of spiral rotation across rings or generations.",
        ),
        ParameterSpec(
            47, "curvature.spiral_family", "curvature_spirals", "Spiral family", "enum", "none", None,
            "logarithmic",
            options=("archimedean", "logarithmic", "golden", "fermat", "hyperbolic", "lituus"),
            random_range=("archimedean", "logarithmic", "golden", "fermat"),
            affected_stages=("primitives", "boolean", "validate"),
            help="Analytic spiral curve family used by spiral generators.",
        ),
        ParameterSpec(
            48, "curvature.wave_frequency", "curvature_spirals", "Wave frequency", "float", "cycles", 0.5,
            6.0, 0.0, 32.0, random_range=(2.0, 16.0),
            affected_stages=("primitives", "boolean", "validate"),
            help="Harmonic oscillation frequency for roses, guilloche, and wave bands.",
        ),
        ParameterSpec(
            49, "curvature.wave_amplitude_mm", "curvature_spirals", "Wave amplitude", "float", "mm", 0.5,
            4.0, 0.0, 40.0, random_range=(1.5, 14.0),
            affected_stages=("primitives", "boolean", "validate"),
            help="Radial amplitude of harmonic modulation in mm.",
        ),
        ParameterSpec(
            50, "curvature.twist_per_gen_deg", "curvature_spirals", "Twist per generation", "float", "deg", 1.0,
            15.0, -180.0, 180.0, random_range=(-45.0, 45.0),
            affected_stages=("primitives", "boolean", "validate"),
            help="Continuous angular twist applied along a motif per generation.",
        ),
        ParameterSpec(
            51, "curvature.exponent", "curvature_spirals", "Curvature exponent", "float", "exp", 0.05,
            1.0, 0.25, 4.0, random_range=(0.5, 2.5),
            affected_stages=("primitives", "boolean", "validate"),
            help="Superellipse / Gielis curvature exponent controlling squareness vs pinch.",
        ),

        # --- 7. Interconnections (7) ---
        ParameterSpec(
            52, "interconnect.bridge_width_mm", "interconnections", "Structural bridge width", "float", "mm", 0.2,
            3.0, 1.0, 20.0, random_range=(2.4, 5.0),
            affected_stages=("boolean", "bridges", "validate"),
            essential=True,
            help="Width of structural connecting bridges in mm.",
        ),
        ParameterSpec(
            53, "interconnect.bridge_count", "interconnections", "Bridge count", "int", "count", 1,
            4, 0, 32, random_range=(2, 8),
            affected_stages=("boolean", "bridges", "validate"),
            help="Number of radial or perimeter bridges connecting motif rings to frame.",
        ),
        ParameterSpec(
            54, "interconnect.bridge_orientation", "interconnections", "Bridge orientation", "enum", "none", None,
            "symmetry_aware",
            options=("radial", "tangential", "diagonal", "shortest_valid", "symmetry_aware"),
            random_range=("radial", "shortest_valid", "symmetry_aware"),
            affected_stages=("boolean", "bridges", "validate"),
            help="Direction of the support bars to the frame and of the bridges for loose parts: straight outwards, along the rings like the spokes of a bicycle wheel, at 45 degrees, or the shortest way. Symmetry aware uses radial bars and the shortest bridges.",
        ),
        ParameterSpec(
            55, "interconnect.intersection_treatment", "interconnections", "Intersection treatment", "enum", "none", None,
            "merge",
            options=("merge", "interlace", "alternating_weave", "trim"),
            random_range=("merge", "alternating_weave"),
            affected_stages=("boolean", "validate"),
            help="How overlapping strands are resolved: union merge, weave over/under, or trim.",
        ),
        ParameterSpec(
            56, "interconnect.junction_rounding_mm", "interconnections", "Junction rounding radius", "float", "mm", 0.1,
            0.8, 0.0, 8.0, random_range=(0.3, 1.5),
            affected_stages=("boolean", "validate"),
            help="Fillet radius applied to interior web junctions to relieve stress and ease cutting.",
        ),
        ParameterSpec(
            57, "interconnect.required_connections", "interconnections", "Required independent connections", "int", "count", 1,
            2, 1, 6, random_range=(1, 3),
            affected_stages=("bridges", "validate"),
            help="Minimum distinct bridge attachments required for large motifs.",
        ),
        ParameterSpec(
            58, "interconnect.island_handling", "interconnections", "Island handling", "enum", "none", None,
            "auto_bridge",
            options=("report_only", "suggest_bridges", "auto_bridge", "remove_below_threshold"),
            random_range=("auto_bridge", "suggest_bridges"),
            affected_stages=("bridges", "validate"),
            essential=True,
            help="Policy for disconnected material islands.",
        ),

        # --- 8. Borders and framing (6) ---
        ParameterSpec(
            59, "frame.treatment", "borders_framing", "Frame treatment", "enum", "none", None,
            "matching_outline",
            options=("matching_outline", "inset", "nested", "internally_scalloped", "corner_ornament"),
            random_range=("matching_outline", "nested", "corner_ornament"),
            affected_stages=("envelope", "boolean", "validate"),
            essential=True,
            help="Frame styling around the permitted 5 outer shapes (never adds a 6th outer shape).",
        ),
        ParameterSpec(
            60, "frame.material_width_mm", "borders_framing", "Frame material width", "float", "mm", 0.5,
            6.0, 2.0, 40.0, random_range=(4.0, 12.0),
            affected_stages=("envelope", "boolean", "validate"),
            essential=True,
            help="Width of the outer structural frame rim in mm.",
        ),
        ParameterSpec(
            61, "frame.band_count", "borders_framing", "Frame band count", "int", "count", 1,
            1, 1, 6, random_range=(1, 3),
            affected_stages=("envelope", "boolean", "validate"),
            help="Number of concentric frame bands.",
        ),
        ParameterSpec(
            62, "frame.spacing_mm", "borders_framing", "Frame spacing", "float", "mm", 0.5,
            6.0, 2.0, 30.0, random_range=(4.0, 12.0),
            dependencies=("frame.band_count>1",),
            affected_stages=("envelope", "boolean", "validate"),
            help="Gap between concentric frame bands in mm.",
        ),
        ParameterSpec(
            63, "frame.border_ornament", "borders_framing", "Border ornament", "enum", "none", None,
            "plain",
            options=("plain", "repeating_petal", "geometric", "braid", "recursive", "bead"),
            random_range=("plain", "repeating_petal", "geometric", "bead"),
            affected_stages=("envelope", "primitives", "boolean", "validate"),
            help="Decorative pattern integrated inside the frame border zone.",
        ),
        ParameterSpec(
            64, "frame.corner_treatment", "borders_framing", "Internal corner treatment", "enum", "none", None,
            "rosette",
            options=("sharp", "rounded", "fan", "rosette", "stepped"),
            random_range=("sharp", "rounded", "fan", "rosette"),
            affected_stages=("envelope", "primitives", "boolean", "validate"),
            help="Treatment of interior corners for square, rectangle, and polygon panels.",
        ),

        # --- 9. Manufacturing (10) ---
        ParameterSpec(
            65, "mfg.stock_thickness_mm", "manufacturing", "Stock thickness", "float", "mm", 0.125,
            3.175, 0.5, 25.4, random_range=(3.175, 3.175),
            affected_stages=("validate", "multilayer"),
            default_locked=True,
            help="Sheet stock thickness in mm (default 3.175 mm = 1/8 in). Also the thickness of each layer. Webs narrower than half of it raise an alert. Does not infer kerf.",
        ),
        ParameterSpec(
            66, "mfg.kerf_mm", "manufacturing", "Measured full kerf", "float", "mm", 0.01,
            0.0, 0.0, 1.5, random_range=(0.0, 0.0),
            affected_stages=("kerf", "validate", "export"),
            default_locked=True,
            help="Full measured laser kerf width in mm (0.0 = uncalibrated; run calibration coupon).",
        ),
        ParameterSpec(
            67, "mfg.min_bridge_width_mm", "manufacturing", "Minimum remaining bridge width", "float", "mm", 0.1,
            2.0, 0.5, 15.0, random_range=(2.0, 2.0),
            affected_stages=("validate",),
            default_locked=True, essential=True,
            help="Illustrative minimum retained web width threshold in mm (default 2.0 mm).",
        ),
        ParameterSpec(
            68, "mfg.min_opening_width_mm", "manufacturing", "Minimum opening width", "float", "mm", 0.1,
            2.0, 0.5, 20.0, random_range=(2.0, 2.0),
            affected_stages=("validate",),
            default_locked=True, essential=True,
            help="Illustrative minimum cut opening width in mm (default 2.0 mm).",
        ),
        ParameterSpec(
            69, "mfg.min_segment_length_mm", "manufacturing", "Minimum segment length (0 = off)", "float", "mm", 0.05,
            0.0, 0.0, 5.0, random_range=(0.0, 0.0),
            affected_stages=("simplify", "validate"),
            default_locked=True,
            help="Merges shorter pieces of the cut lines, for lasers that stutter on many tiny moves. 0 keeps every point.",
        ),
        ParameterSpec(
            70, "mfg.min_internal_radius_mm", "manufacturing", "Minimum internal radius", "float", "mm", 0.05,
            0.5, 0.0, 10.0, random_range=(0.5, 0.5),
            affected_stages=("boolean", "validate", "multilayer"),
            default_locked=True,
            help="Corners of openings get at least this radius, against charring and cracks. Applies when it is larger than the junction rounding.",
        ),
        ParameterSpec(
            71, "mfg.max_cut_density_mm_per_cm2", "manufacturing", "Maximum local cut density", "float", "mm/cm2", 1.0,
            45.0, 5.0, 200.0, random_range=(45.0, 45.0),
            affected_stages=("validate",),
            default_locked=True,
            help="Maximum cut path length per 10x10 mm (1 cm^2) window to avoid overheating.",
        ),
        ParameterSpec(
            72, "mfg.simplification_chord_mm", "manufacturing", "Simplification chord deviation", "float", "mm", 0.005,
            0.05, 0.005, 1.0, random_range=(0.05, 0.05),
            affected_stages=("simplify", "validate", "export"),
            default_locked=True,
            help="Maximum chord deviation in mm during topology-preserving simplification.",
        ),
        ParameterSpec(
            73, "mfg.kerf_compensation", "manufacturing", "Kerf compensation", "enum", "none", None,
            "external_cam",
            options=("off", "external_cam", "internal_engine"),
            random_range=("external_cam",),
            affected_stages=("kerf", "validate", "export"),
            default_locked=True,
            help="Where kerf offset is applied. Default external_cam avoids double compensation.",
        ),
        ParameterSpec(
            74, "mfg.connectivity", "manufacturing", "Connectivity requirement", "enum", "none", None,
            "single_piece",
            options=("single_piece", "multiple_allowed"),
            random_range=("single_piece",),
            affected_stages=("bridges", "validate"),
            default_locked=True,
            help="Whether all retained material must form one connected piece.",
        ),

        # --- 10. Procedural variation (6) ---
        ParameterSpec(
            75, "variation.seed", "procedural_variation", "Integer seed", "uint32", "uint32", 1,
            20260101, 0, 0xFFFFFFFF, random_range=(1, 0xFFFFFFFF),
            affected_stages=("primitives", "boolean", "validate"),
            essential=True,
            help="Exact unsigned 32-bit seed for deterministic reproducible generation.",
        ),
        ParameterSpec(
            76, "variation.intensity", "procedural_variation", "Overall variation intensity", "float", "ratio", 0.02,
            0.0, 0.0, 1.0, random_range=(0.0, 0.35),
            affected_stages=("primitives", "boolean", "validate"),
            help="Global multiplier for seeded procedural variations.",
        ),
        ParameterSpec(
            77, "variation.scale_jitter", "procedural_variation", "Scale jitter", "float", "ratio", 0.01,
            0.0, 0.0, 0.5, random_range=(0.0, 0.15),
            affected_stages=("primitives", "boolean", "validate"),
            help="Random change of the ring widths, as a share of their width. The seed decides the result.",
        ),
        ParameterSpec(
            78, "variation.rotation_jitter_deg", "procedural_variation", "Rotation jitter", "float", "deg", 0.5,
            0.0, 0.0, 45.0, random_range=(0.0, 10.0),
            affected_stages=("primitives", "boolean", "validate"),
            help="Turns every ring by a random angle up to this value. The seed decides the result.",
        ),
        ParameterSpec(
            79, "variation.secondary_probability", "procedural_variation", "Second pattern medallions", "float", "ratio", 0.05,
            0.0, 0.0, 1.0, random_range=(0.0, 0.65),
            dependencies=("motif.secondary!=none",),
            affected_stages=("primitives", "boolean", "validate"),
            help="Share of the places around the centre that get a small round copy of the second pattern. Evenly spaced under strict symmetry, otherwise picked at random.",
        ),
        ParameterSpec(
            80, "variation.symmetry_preservation", "procedural_variation", "Symmetry preservation", "enum", "none", None,
            "strict",
            options=("strict", "per_ring", "per_generation", "independent"),
            random_range=("strict", "per_ring"),
            affected_stages=("primitives", "boolean", "validate"),
            help="Strict randomizes a single master sector and replicates it identically.",
        ),
    ]
    return tuple(specs)


PARAMETER_REGISTRY: tuple[ParameterSpec, ...] = _build_registry()
PARAMETER_MAP: dict[str, ParameterSpec] = {p.key: p for p in PARAMETER_REGISTRY}


def _assert_registry_invariants() -> None:
    assert len(PARAMETER_REGISTRY) == 80, f"Expected 80 parameters, got {len(PARAMETER_REGISTRY)}"
    assert len(PARAMETER_MAP) == 80, "Duplicate parameter keys detected"
    counts: dict[str, int] = {f: 0 for f in FAMILY_ORDER}
    for spec in PARAMETER_REGISTRY:
        counts[spec.family] += 1
    assert counts == EXPECTED_FAMILY_COUNTS, f"Family count mismatch: {counts} != {EXPECTED_FAMILY_COUNTS}"


_assert_registry_invariants()


# --- Supplemental settings (explicitly outside the 80 first-class parameters) ---

# Settings marked `unused` are stored in older designs but do not change the drawing or the layers.
MULTILAYER_SETTINGS_SCHEMA: list[dict[str, Any]] = [
    {"key": "layer_count", "label": "Layer count", "type": "int", "min": 1, "max": 12, "default": 1, "units": "layers"},
    {"key": "thickness_per_layer_mm", "label": "Thickness per layer", "type": "float", "min": 0.5, "max": 25.4, "default": 3.175, "units": "mm"},
    {"key": "opening_reduction_pct", "label": "Opening reduction per layer", "type": "float", "min": 0.0, "max": 40.0, "default": 12.0, "units": "%", "unused": True},
    {"key": "material_expansion_mm", "label": "Material expansion per layer", "type": "float", "min": 0.0, "max": 10.0, "default": 1.2, "units": "mm"},
    {"key": "rotation_increment_deg", "label": "Rotation increment", "type": "float", "min": -45.0, "max": 45.0, "default": 0.0, "units": "deg"},
    {"key": "motif_visibility", "label": "Motif visibility mode", "type": "enum", "options": ["progressive", "layer3_circles", "all_layers", "custom"], "default": "progressive", "units": "none"},
    {"key": "recursion_depth_by_layer", "label": "Recursion depth schedule", "type": "enum", "options": ["decreasing", "constant", "front_only"], "default": "decreasing", "units": "none", "unused": True},
    {"key": "radial_offset_mm", "label": "Radial offset per layer", "type": "float", "min": -20.0, "max": 20.0, "default": 0.0, "units": "mm", "unused": True},
    {"key": "border_progression", "label": "Border progression", "type": "enum", "options": ["widening", "constant", "stepped"], "default": "widening", "units": "none", "unused": True},
    {"key": "backing_style", "label": "Backing style", "type": "enum", "options": ["solid_silhouette", "open_frame", "engraved_only"], "default": "solid_silhouette", "units": "none"},
    {"key": "registration_placement", "label": "Registration holes", "type": "enum", "options": ["off", "two_corners", "four_corners", "frame_tabs"], "default": "off", "units": "none"},
    {"key": "material_palette", "label": "Material / color palette", "type": "enum", "options": ["walnut_gradient", "birch_natural", "slate_indigo", "terracotta_warm", "forest_teal"], "default": "walnut_gradient", "units": "none"},
]

ENVELOPE_OPTIONS_SCHEMA: list[dict[str, Any]] = [
    {"key": "outer_shape", "label": "Outer shape", "type": "enum", "options": ["on", "off"], "default": "on"},
    {"key": "polygon_orientation", "label": "Polygon orientation", "type": "enum", "options": ["flat_top", "point_top"], "default": "flat_top"},
    {"key": "inscribed_circle_layout", "label": "Inscribed circle composition", "type": "enum", "options": ["off", "on"], "default": "off"},
    {"key": "panel_layout_mode", "label": "Panel layout mode", "type": "enum", "options": ["standard", "nested_frames", "diagonals", "mirrored_corners", "repeated_sides"], "default": "standard", "unused": True},
    {"key": "compatible_symmetry_only", "label": "Compatible whole-panel symmetry filter", "type": "enum", "options": ["off", "on"], "default": "off", "unused": True},
    {"key": "stack_mode", "label": "Multilayer stack discipline", "type": "enum", "options": ["strictly_nested", "artistic"], "default": "strictly_nested"},
]


def get_default_parameters() -> dict[str, Any]:
    return {p.key: p.default for p in PARAMETER_REGISTRY}


def get_default_locks() -> dict[str, bool]:
    return {p.key: p.default_locked for p in PARAMETER_REGISTRY}


def get_default_multilayer() -> dict[str, Any]:
    return {s["key"]: s["default"] for s in MULTILAYER_SETTINGS_SCHEMA}


def get_default_envelope_options() -> dict[str, Any]:
    return {s["key"]: s["default"] for s in ENVELOPE_OPTIONS_SCHEMA}


def get_registry_payload() -> dict[str, Any]:
    """Export full machine-readable registry for API `/api/capabilities` and docs."""
    return {
        "total_first_class_parameters": len(PARAMETER_REGISTRY),
        "family_order": list(FAMILY_ORDER),
        "family_labels": FAMILY_LABELS,
        "family_counts": EXPECTED_FAMILY_COUNTS,
        "allowed_base_shapes": list(ALLOWED_BASE_SHAPES),
        "parameters": [p.to_dict() for p in PARAMETER_REGISTRY],
        "supplemental_registries": {
            "multilayer_12": MULTILAYER_SETTINGS_SCHEMA,
            "envelope_options": ENVELOPE_OPTIONS_SCHEMA,
        },
    }
