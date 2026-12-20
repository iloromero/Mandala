[Home](../README.md) › [Docs Hub](README.md) › **Design & Explore**

# Parameter Dictionary

**On this page:** [1. Global Geometry](#1-global-geometry) · [2. Symmetry](#2-symmetry) · [3. Fractal Recursion](#3-fractal-recursion) · [4. Motif Geometry](#4-motif-geometry) · [5. Radial Distribution & Layout](#5-radial-distribution--layout) · [6. Curvature & Spirals](#6-curvature--spirals) · [7. Interconnections](#7-interconnections) · [8. Borders & Framing](#8-borders--framing) · [9. Manufacturing](#9-manufacturing) · [10. Procedural Variation](#10-procedural-variation) · [Layers](#layers) · [Outer shape and layout](#outer-shape-and-layout)

*This page is generated from the code by `backend/scripts/generate_reference_docs.py`. Do not edit it by hand.*

Every design is described by exactly 80 settings in 10 families, and a few more settings for layers and the outer shape. The *key* is the name used in recipe files and in the API.

**How to read this page**

- *Essential* settings are shown in the short list of the app. All others are under **All 80**.
- *Locked at first* means that Surprise Me, Vary, Evolve, and the AI leave the setting alone until you open its lock.
- *Used by* was measured: each pattern was drawn with its test preset and several symmetry types while the engine noted which settings it read. The app shows the same for the design on the canvas.

**Families:** [1. Global Geometry](#1-global-geometry) · [2. Symmetry](#2-symmetry) · [3. Fractal Recursion](#3-fractal-recursion) · [4. Motif Geometry](#4-motif-geometry) · [5. Radial Distribution & Layout](#5-radial-distribution--layout) · [6. Curvature & Spirals](#6-curvature--spirals) · [7. Interconnections](#7-interconnections) · [8. Borders & Framing](#8-borders--framing) · [9. Manufacturing](#9-manufacturing) · [10. Procedural Variation](#10-procedural-variation) · [Layers](#layers) · [Outer shape and layout](#outer-shape-and-layout)

## 1. Global Geometry

### Base shape

`global.base_shape` — Outer physical panel boundary. Strictly limited to Circle, Square, Rectangle, Hexagon, or Octagon.

- **Values:** `circle`, `square`, `rectangle`, `hexagon`, `octagon`
- **Default:** `square`
- **In the app:** essential
- **Used by:** every design

### Width

`global.width_mm` — Physical outer width in millimeters (default 304.8 mm = 12 in).

- **Values:** 50 to 1200 mm, in steps of 0.5
- **Default:** `304.8` mm
- **In the app:** essential, locked at first
- **Used by:** every design

### Height

`global.height_mm` — Physical outer height in mm. Independently adjustable for Rectangle; derived for constrained shapes.

- **Values:** 50 to 1200 mm, in steps of 0.5
- **Default:** `304.8` mm
- **In the app:** essential, locked at first
- **Only active when** **Base shape** is `rectangle`
- **Used by:** every design

### Aspect ratio

`global.aspect_ratio` — Width/height ratio. Editing ratio holds width fixed and updates height for Rectangle.

- **Values:** 0.041666 to 24, in steps of 0.05
- **Default:** `1.0`
- **Only active when** **Base shape** is `rectangle`
- **Note:** It follows from width and height. Changing it changes the height.

### Center X offset

`global.center_x_offset_pct` — Horizontal offset of pattern origin as percentage of outer width.

- **Values:** -40 to 40 %, in steps of 0.5
- **Default:** `0.0` %
- **Used by:** every design

### Center Y offset

`global.center_y_offset_pct` — Vertical offset of pattern origin as percentage of outer height.

- **Values:** -40 to 40 %, in steps of 0.5
- **Default:** `0.0` %
- **Used by:** every design

### Global pattern rotation

`global.rotation_deg` — Rotates interior artwork while keeping outer envelope fixed.

- **Values:** 0 to 360°, in steps of 1
- **Default:** `0.0`°
- **In the app:** essential
- **Used by:** every design

## 2. Symmetry

### Symmetry type

`symmetry.type` — Alternating radial unlocks the alternating motif rotation, for every pattern. The other types only change the Truchet tiles, when their symmetry preservation is not strict.

- **Values:** `cyclic`, `dihedral`, `bilateral`, `rectangular_grid`, `alternating_radial`, `none`
- **Default:** `dihedral`
- **In the app:** essential
- **Used by:** every design

### Primary rotational order

`symmetry.order` — Number of rotational repetitions around the pattern origin (1–72).

- **Values:** 1 to 72, in steps of 1
- **Default:** `8`
- **In the app:** essential
- **Used by:** 44 of 75 patterns, for example Compass Rosette & Flower of Life, Tangent Ring Packing (Luna), Sierpinski Triangle, Voronoi Cells (Centroidal), Delaunay Triangulation

### Reflection

`symmetry.reflection` — Off curves all repeats to the same side, like a pinwheel. Local motif mirrors every repeat in itself. Whole sector makes neighbouring repeats mirror images of each other. Most patterns are mirrored already, so they only react to Off; spirals and other turning patterns react to the other two.

- **Values:** `as_drawn`, `off`, `local_motif`, `whole_sector`
- **Default:** `as_drawn`
- **Note:** The number of repeats is measured in the drawing. Without repeats, or with an odd number, `whole_sector` makes the two halves of the panel mirror each other.
- **Used by:** every design

### Starting angular offset

`symmetry.start_angle_deg` — Initial angular orientation of the primary symmetry sector.

- **Values:** 0 to 360°, in steps of 1
- **Default:** `0.0`°
- **Used by:** every design

### Alternating motif rotation

`symmetry.alternating_rotation_deg` — Turns every second repeat around the centre by this angle. The edge of the pattern stays in place. Limited so that neighbouring repeats do not run into each other, for example to 20 degrees with 8 repeats.

- **Values:** -180 to 180°, in steps of 1
- **Default:** `0.0`°
- **Only active when** **Symmetry type** is `alternating_radial`
- **Note:** With an odd number of repeats, two neighbours stay as they are.
- **Used by:** every design

### Second pattern repeats (0 = automatic)

`symmetry.secondary_order` — How many times the second pattern repeats around its centre. 0 uses the repeats of the main pattern. Also the number of places for medallions.

- **Values:** 0 to 72, in steps of 1
- **Default:** `0`
- **Only active when** **Secondary construction** is not `none`
- **Used by:** every design with a secondary construction

### Primary/secondary phase

`symmetry.phase_deg` — Angular phase shift between primary and secondary motif sets.

- **Values:** 0 to 360°, in steps of 0.5
- **Default:** `22.5`°
- **Used by:** every design with a secondary construction, and Lissajous Harmonic Figure, Nested Starburst

## 3. Fractal Recursion

### Maximum depth

`recursion.max_depth` — Maximum recursion depth (0–8), bounded by workload and min child extent.

- **Values:** 0 to 8, in steps of 1
- **Default:** `3`
- **In the app:** essential
- **Used by:** 34 of 75 patterns, for example Tangent Ring Packing (Luna), Apollonian Gasket, Sierpinski Triangle, Sierpinski Carpet, Koch Snowflake & Border

### Child count

`recursion.child_count` — New branches at every fork. Used by Branching Veins, Pythagoras Tree, and Barnsley Fern.

- **Values:** 1 to 12, in steps of 1
- **Default:** `2`
- **Used by:** Dichotomous Branching Veins, Pythagoras Tree Radial Crown, Barnsley-Inspired Fern Fronds

### Child scale ratio

`recursion.child_scale_ratio` — Scale multiplier applied to each child generation.

- **Values:** 0.1 to 0.95, in steps of 0.02
- **Default:** `0.5`
- **In the app:** essential
- **Used by:** Recursively Nested Teardrops

### Rotation per generation

`recursion.rotation_per_gen_deg` — Incremental rotation angle applied at each recursive level.

- **Values:** -180 to 180°, in steps of 1
- **Default:** `0.0`°
- **Used by:** Inscribed Twisted Polygons

### Branch angle

`recursion.branch_angle_deg` — Divergence angle for branching and tree-like constructions.

- **Values:** 0 to 180°, in steps of 1
- **Default:** `30.0`°
- **Used by:** Dichotomous Branching Veins, Pythagoras Tree Radial Crown

### Branch length decay

`recursion.length_decay` — Length reduction factor per recursive branch generation.

- **Values:** 0.2 to 0.98, in steps of 0.02
- **Default:** `0.72`
- **Used by:** Dichotomous Branching Veins

### Branch width decay

`recursion.width_decay` — Material stroke width decay per recursive generation.

- **Values:** 0.3 to 1, in steps of 0.02
- **Default:** `0.8`
- **Used by:** Dichotomous Branching Veins

### Minimum child extent

`recursion.min_child_extent_mm` — Stops recursion when child bounding extent drops below this threshold in mm.

- **Values:** 2 to 100 mm, in steps of 0.5
- **Default:** `8.0` mm
- **Used by:** Tangent Ring Packing (Luna), Apollonian Gasket, Sierpinski Triangle, Sierpinski Carpet, Islamic Star & Stella Rosette, Inscribed Twisted Polygons, Dichotomous Branching Veins, Pythagoras Tree Radial Crown, Vicsek, H-Tree & Greek Cross, Recursive Diamond Mosaic

### Recursion rule

`recursion.rule` — Rule governing child expansion and substitution.

- **Values:** `uniform`, `alternating`, `selective`, `seeded_stochastic`, `substitution`
- **Default:** `uniform`
- **Used by:** Chair & Pinwheel Tilings

## 4. Motif Geometry

### Primary construction

`motif.primary` — Primary mathematical construction family.

- **Values:** the patterns in the [Pattern Gallery](PATTERN_GALLERY.md)
- **Default:** `islamic_star_strapwork`
- **In the app:** essential
- **Used by:** every design

### Secondary construction

`motif.secondary` — Optional secondary construction layered or alternated with the primary motif.

- **Values:** the patterns in the [Pattern Gallery](PATTERN_GALLERY.md) and `none`
- **Default:** `none`
- **In the app:** essential
- **Used by:** every design

### Petal / lobe count

`motif.petal_count` — Number of petals, lobes, or radial divisions inside a motif.

- **Values:** 3 to 48, in steps of 1
- **Default:** `8`
- **In the app:** essential
- **Used by:** Tangent Ring Packing (Luna), Hypotrochoids & Hypocycloids, Epitrochoids & Epicycloids, Polar Roses & Rhodonea, Gielis Superformula & Superellipses, Islamic Star & Stella Rosette, Steiner Circle Chain, Lissajous Harmonic Figure, Rational Rolling-Circle Trochoids, Recursive Lotus Petal Whorls, Quatrefoil & Trefoil Tracery, Hyperbolic Rosette

### Motif length ratio

`motif.length_ratio` — Motif radial length relative to its local cell.

- **Values:** 0.1 to 1.5, in steps of 0.02
- **Default:** `0.88`
- **Used by:** Hypotrochoids & Hypocycloids, Arbelos & Pappus Chain

### Motif width ratio

`motif.width_ratio` — Motif lateral width relative to its local cell.

- **Values:** 0.05 to 1.5, in steps of 0.02
- **Default:** `0.45`
- **Used by:** Epitrochoids & Epicycloids

### Tip sharpness

`motif.tip_sharpness` — Exponent controlling petal/leaf tip acuity.

- **Values:** 0.1 to 3 exp, in steps of 0.05
- **Default:** `0.9` exp
- **Used by:** Botanical Fern & L-Systems (Felce), Gielis Superformula & Superellipses, Islamic Star & Stella Rosette, Recursive Lotus Petal Whorls

### Star point count

`motif.star_points` — Number of points on star polygons and sunbursts.

- **Values:** 3 to 32, in steps of 1
- **Default:** `8`
- **Used by:** Nested Starburst

### Star inner/outer ratio

`motif.star_inner_ratio` — Ratio of inner valley radius to outer tip radius for star motifs.

- **Values:** 0.15 to 0.92, in steps of 0.02
- **Default:** `0.52`
- **Used by:** Nested Starburst

### Polygon motif sides

`motif.polygon_sides` — Side count for internal polygon motifs (independent of outer panel shape).

- **Values:** 3 to 24, in steps of 1
- **Default:** `6`
- **Used by:** Koch Snowflake & Border, Inscribed Twisted Polygons, Archimedean Tilings, Poincare Disk Hyperbolic Tiling

### Motif corner rounding

`motif.corner_rounding_mm` — Rounds the sharp corners and tips of the ribs with this radius. 0 keeps them pointed.

- **Values:** 0 to 15 mm, in steps of 0.1
- **Default:** `0.0` mm
- **Used by:** 41 of 75 patterns, for example Sierpinski Triangle, Sierpinski Carpet, Koch Snowflake & Border, Fibonacci & Vogel Phyllotaxis, Golden-Ratio Pentagons

### Internal subdivisions

`motif.internal_subdivisions` — Number of internal ribs, veins, or nested sub-petals.

- **Values:** 0 to 12, in steps of 1
- **Default:** `3`
- **Used by:** Voronoi Cells (Centroidal), Botanical Fern & L-Systems (Felce), Hypotrochoids & Hypocycloids, Epitrochoids & Epicycloids, Fourier Epicycle Rosette, Rational Rolling-Circle Trochoids, Braid & Basket Weave

### Motif orientation

`motif.orientation` — Direction of every placed motif: outwards, sideways, upright, every second one inwards, or leaning like a spiral arm. Used by patterns made of separate petals, drops, scales, or foils, and by medallions.

- **Values:** `radial`, `tangential`, `upright`, `alternating`, `follow_curve`
- **Default:** `radial`
- **Used by:** Recursive Lotus Petal Whorls, Phyllotactic Pinecone Scales, Recursively Nested Teardrops, Quatrefoil & Trefoil Tracery, Gothic Rose Window Tracery

## 5. Radial Distribution & Layout

### Ring / band count

`layout.ring_count` — Number of concentric radial rings or layout bands.

- **Values:** 1 to 12, in steps of 1
- **Default:** `3`
- **In the app:** essential
- **Used by:** 39 of 75 patterns, for example Compass Rosette & Flower of Life, Koch Snowflake & Border, Fibonacci & Vogel Phyllotaxis, Voronoi Cells (Centroidal), Delaunay Triangulation

### Central opening radius

`layout.central_opening_mm` — Radius of central aperture in mm (0 = solid center).

- **Values:** 0 to 120 mm, in steps of 0.5
- **Default:** `12.0` mm
- **Used by:** every design

### Ring spacing (0 = automatic)

`layout.ring_spacing_mm` — Average distance between rings, counted from the centre. The outermost ring takes the rest of the panel. 0 divides the panel evenly.

- **Values:** 0 to 150 mm, in steps of 1
- **Default:** `0.0` mm
- **Used by:** every design

### Ring material width

`layout.ring_material_width_mm` — Structural stroke width of ring bands and ribs in mm.

- **Values:** 1 to 25 mm, in steps of 0.2
- **Default:** `3.2` mm
- **In the app:** essential
- **Used by:** every design

### Ring growth ratio

`layout.ring_growth_ratio` — Each ring is this many times as wide as the one inside it. 1 keeps the rings of the pattern.

- **Values:** 0.5 to 2.5, in steps of 0.05
- **Default:** `1.0`
- **Used by:** every design

### Motifs per ring

`layout.motifs_per_ring` — Number of repeated motifs placed along each band.

- **Values:** 1 to 64, in steps of 1
- **Default:** `8`
- **Used by:** Fibonacci & Vogel Phyllotaxis

### Angular shift per ring

`layout.angular_shift_per_ring_deg` — Turns each ring by this angle relative to the ring outside it, which gives the pattern a swirl. The outer edge stays in place.

- **Values:** -180 to 180°, in steps of 0.5
- **Default:** `0.0`°
- **Used by:** every design

### Distribution

`layout.distribution` — How ring widths change from the centre outwards. Edge following bends the rings towards the outline of the panel.

- **Values:** `uniform`, `geometric`, `logarithmic`, `power_law`, `fibonacci`, `equal_area`, `edge_following`
- **Default:** `uniform`
- **Used by:** every design

## 6. Curvature & Spirals

### Curve tension

`curvature.tension` — Above 0.5 pulls curved ribs straight, so petals turn into diamonds. Below 0.5 smooths them. 0.5 keeps the curves of the pattern.

- **Values:** 0 to 1, in steps of 0.05
- **Default:** `0.5`
- **Used by:** 48 of 75 patterns, for example Tangent Ring Packing (Luna), Koch Snowflake & Border, Botanical Fern & L-Systems (Felce), Hypotrochoids & Hypocycloids, Epitrochoids & Epicycloids

### Spiral sweep

`curvature.spiral_turns` — Total angular sweep in full turns for spiral constructions.

- **Values:** -6 to 6 turns, in steps of 0.05
- **Default:** `0.35` turns
- **Used by:** Tangent Ring Packing (Luna), Spiral Whorl (6 Analytic Families)

### Spiral handedness

`curvature.spiral_handedness` — Direction of spiral rotation across rings or generations.

- **Values:** `clockwise`, `counterclockwise`, `alternating`
- **Default:** `alternating`
- **Used by:** Spiral Whorl (6 Analytic Families)

### Spiral family

`curvature.spiral_family` — Analytic spiral curve family used by spiral generators.

- **Values:** `archimedean`, `logarithmic`, `golden`, `fermat`, `hyperbolic`, `lituus`
- **Default:** `logarithmic`
- **Used by:** Spiral Whorl (6 Analytic Families)

### Wave frequency

`curvature.wave_frequency` — Harmonic oscillation frequency for roses, guilloche, and wave bands.

- **Values:** 0 to 32 cycles, in steps of 0.5
- **Default:** `6.0` cycles
- **Used by:** Polar Roses & Rhodonea, Guilloche Harmonic Envelopes, Lissajous Harmonic Figure, Damped 2D Harmonograph, Wave Interference Contours, Harmonic Warped Lattice

### Wave amplitude

`curvature.wave_amplitude_mm` — Radial amplitude of harmonic modulation in mm.

- **Values:** 0 to 40 mm, in steps of 0.5
- **Default:** `4.0` mm
- **Used by:** Polar Roses & Rhodonea, Guilloche Harmonic Envelopes, Harmonic Warped Lattice

### Twist per generation

`curvature.twist_per_gen_deg` — Continuous angular twist applied along a motif per generation.

- **Values:** -180 to 180°, in steps of 1
- **Default:** `15.0`°
- **Used by:** Spherical Stereographic Net

### Curvature exponent

`curvature.exponent` — Superellipse / Gielis curvature exponent controlling squareness vs pinch.

- **Values:** 0.25 to 4 exp, in steps of 0.05
- **Default:** `1.0` exp
- **Used by:** Gielis Superformula & Superellipses

## 7. Interconnections

### Structural bridge width

`interconnect.bridge_width_mm` — Width of structural connecting bridges in mm.

- **Values:** 1 to 20 mm, in steps of 0.2
- **Default:** `3.0` mm
- **In the app:** essential
- **Used by:** every design

### Bridge count

`interconnect.bridge_count` — Number of radial or perimeter bridges connecting motif rings to frame.

- **Values:** 0 to 32, in steps of 1
- **Default:** `4`
- **Used by:** every design

### Bridge orientation

`interconnect.bridge_orientation` — Direction of the support bars to the frame and of the bridges for loose parts: straight outwards, along the rings like the spokes of a bicycle wheel, at 45 degrees, or the shortest way. Symmetry aware uses radial bars and the shortest bridges.

- **Values:** `radial`, `tangential`, `diagonal`, `shortest_valid`, `symmetry_aware`
- **Default:** `symmetry_aware`
- **Note:** A bridge that would be blocked or much longer in this direction takes the shortest way instead.
- **Used by:** designs with support bars (**Bridge count** above 0) or loose parts

### Intersection treatment

`interconnect.intersection_treatment` — How overlapping strands are resolved: union merge, weave over/under, or trim.

- **Values:** `merge`, `interlace`, `alternating_weave`, `trim`
- **Default:** `merge`
- **Used by:** Celtic Knotwork

### Junction rounding radius

`interconnect.junction_rounding_mm` — Fillet radius applied to interior web junctions to relieve stress and ease cutting.

- **Values:** 0 to 8 mm, in steps of 0.1
- **Default:** `0.8` mm
- **Used by:** every design

### Required independent connections

`interconnect.required_connections` — Minimum distinct bridge attachments required for large motifs.

- **Values:** 1 to 6, in steps of 1
- **Default:** `2`
- **Note:** From 2 on, every loose part larger than 25 mm² gets a second bridge on its other side.
- **Used by:** designs with loose parts

### Island handling

`interconnect.island_handling` — Policy for disconnected material islands.

- **Values:** `report_only`, `suggest_bridges`, `auto_bridge`, `remove_below_threshold`
- **Default:** `auto_bridge`
- **In the app:** essential
- **Note:** `auto_bridge` adds bridges, `remove_below_threshold` keeps only the largest piece, `report_only` and `suggest_bridges` leave the drawing as it is and report the loose parts.
- **Used by:** every design

## 8. Borders & Framing

### Frame treatment

`frame.treatment` — Frame styling around the permitted 5 outer shapes (never adds a 6th outer shape).

- **Values:** `matching_outline`, `inset`, `nested`, `internally_scalloped`, `corner_ornament`
- **Default:** `matching_outline`
- **In the app:** essential
- **Used by:** every design

### Frame material width

`frame.material_width_mm` — Width of the outer structural frame rim in mm.

- **Values:** 2 to 40 mm, in steps of 0.5
- **Default:** `6.0` mm
- **In the app:** essential
- **Used by:** every design

### Frame band count

`frame.band_count` — Number of concentric frame bands.

- **Values:** 1 to 6, in steps of 1
- **Default:** `1`
- **Used by:** every design

### Frame spacing

`frame.spacing_mm` — Gap between concentric frame bands in mm.

- **Values:** 2 to 30 mm, in steps of 0.5
- **Default:** `6.0` mm
- **Only active when** **Frame band count** is above `1`
- **Used by:** every design

### Border ornament

`frame.border_ornament` — Decorative pattern integrated inside the frame border zone.

- **Values:** `plain`, `repeating_petal`, `geometric`, `braid`, `recursive`, `bead`
- **Default:** `plain`
- **Used by:** every design

### Internal corner treatment

`frame.corner_treatment` — Treatment of interior corners for square, rectangle, and polygon panels.

- **Values:** `sharp`, `rounded`, `fan`, `rosette`, `stepped`
- **Default:** `rosette`
- **Used by:** every design

## 9. Manufacturing

### Stock thickness

`mfg.stock_thickness_mm` — Sheet stock thickness in mm (default 3.175 mm = 1/8 in). Also the thickness of each layer. Webs narrower than half of it raise an alert. Does not infer kerf.

- **Values:** 0.5 to 25.4 mm, in steps of 0.125
- **Default:** `3.175` mm
- **In the app:** locked at first
- **Used by:** every design

### Measured full kerf

`mfg.kerf_mm` — Full measured laser kerf width in mm (0.0 = uncalibrated; run calibration coupon).

- **Values:** 0 to 1.5 mm, in steps of 0.01
- **Default:** `0.0` mm
- **In the app:** locked at first
- **Used by:** every design

### Minimum remaining bridge width

`mfg.min_bridge_width_mm` — Illustrative minimum retained web width threshold in mm (default 2.0 mm).

- **Values:** 0.5 to 15 mm, in steps of 0.1
- **Default:** `2.0` mm
- **In the app:** essential, locked at first
- **Used by:** every design

### Minimum opening width

`mfg.min_opening_width_mm` — Illustrative minimum cut opening width in mm (default 2.0 mm).

- **Values:** 0.5 to 20 mm, in steps of 0.1
- **Default:** `2.0` mm
- **In the app:** essential, locked at first
- **Used by:** every design

### Minimum segment length (0 = off)

`mfg.min_segment_length_mm` — Merges shorter pieces of the cut lines, for lasers that stutter on many tiny moves. 0 keeps every point.

- **Values:** 0 to 5 mm, in steps of 0.05
- **Default:** `0.0` mm
- **In the app:** locked at first
- **Used by:** every design

### Minimum internal radius

`mfg.min_internal_radius_mm` — Corners of openings get at least this radius, against charring and cracks. Applies when it is larger than the junction rounding.

- **Values:** 0 to 10 mm, in steps of 0.05
- **Default:** `0.5` mm
- **In the app:** locked at first
- **Used by:** every design

### Maximum local cut density

`mfg.max_cut_density_mm_per_cm2` — Maximum cut path length per 10x10 mm (1 cm^2) window to avoid overheating.

- **Values:** 5 to 200 mm/cm2, in steps of 1
- **Default:** `45.0` mm/cm2
- **In the app:** locked at first
- **Used by:** every design

### Simplification chord deviation

`mfg.simplification_chord_mm` — Maximum chord deviation in mm during topology-preserving simplification.

- **Values:** 0.005 to 1 mm, in steps of 0.005
- **Default:** `0.05` mm
- **In the app:** locked at first
- **Used by:** every design

### Kerf compensation

`mfg.kerf_compensation` — Where kerf offset is applied. Default external_cam avoids double compensation.

- **Values:** `off`, `external_cam`, `internal_engine`
- **Default:** `external_cam`
- **In the app:** locked at first
- **Used by:** every design

### Connectivity requirement

`mfg.connectivity` — Whether all retained material must form one connected piece.

- **Values:** `single_piece`, `multiple_allowed`
- **Default:** `single_piece`
- **In the app:** locked at first
- **Note:** With `multiple_allowed`, loose parts no longer block the export. Use it for inlays.
- **Used by:** every design

## 10. Procedural Variation

### Integer seed

`variation.seed` — Exact unsigned 32-bit seed for deterministic reproducible generation.

- **Values:** 0 to 4294967295
- **Default:** `20260101` uint32
- **In the app:** essential
- **Used by:** every design

### Overall variation intensity

`variation.intensity` — Global multiplier for seeded procedural variations.

- **Values:** 0 to 1, in steps of 0.02
- **Default:** `0.0`
- **Used by:** 14 of 75 patterns, for example Voronoi Cells (Centroidal), Delaunay Triangulation, Steiner Circle Chain, Arbelos & Pappus Chain, Lissajous Harmonic Figure

### Scale jitter

`variation.scale_jitter` — Random change of the ring widths, as a share of their width. The seed decides the result.

- **Values:** 0 to 0.5, in steps of 0.01
- **Default:** `0.0`
- **Used by:** every design

### Rotation jitter

`variation.rotation_jitter_deg` — Turns every ring by a random angle up to this value. The seed decides the result.

- **Values:** 0 to 45°, in steps of 0.5
- **Default:** `0.0`°
- **Used by:** every design

### Second pattern medallions

`variation.secondary_probability` — Share of the places around the centre that get a small round copy of the second pattern. Evenly spaced under strict symmetry, otherwise picked at random.

- **Values:** 0 to 1, in steps of 0.05
- **Default:** `0.0`
- **Only active when** **Secondary construction** is not `none`
- **Used by:** every design with a secondary construction

### Symmetry preservation

`variation.symmetry_preservation` — Strict randomizes a single master sector and replicates it identically.

- **Values:** `strict`, `per_ring`, `per_generation`, `independent`
- **Default:** `strict`
- **Used by:** Truchet Tiles

## Layers

Stored under `multilayer` in the recipe and set in the **Layers** tab. What they do is explained in [Layers](LAYERS.md).

| Key | Meaning | Values | Default |
|---|---|---|---|
| `layer_count` | Layer count | 1 to 12 | `1` |
| `thickness_per_layer_mm` | Thickness per layer | 0.5 to 25.4 mm | `3.175` |
| `opening_reduction_pct` | Opening reduction per layer *(stored in old designs, has no effect)* | 0 to 40 % | `12.0` |
| `material_expansion_mm` | Material expansion per layer | 0 to 10 mm | `1.2` |
| `rotation_increment_deg` | Rotation increment | -45 to 45° | `0.0` |
| `motif_visibility` | Motif visibility mode | `progressive`, `layer3_circles`, `all_layers`, `custom` | `progressive` |
| `recursion_depth_by_layer` | Recursion depth schedule *(stored in old designs, has no effect)* | `decreasing`, `constant`, `front_only` | `decreasing` |
| `radial_offset_mm` | Radial offset per layer *(stored in old designs, has no effect)* | -20 to 20 mm | `0.0` |
| `border_progression` | Border progression *(stored in old designs, has no effect)* | `widening`, `constant`, `stepped` | `widening` |
| `backing_style` | Backing style | `solid_silhouette`, `open_frame`, `engraved_only` | `solid_silhouette` |
| `registration_placement` | Registration holes | `off`, `two_corners`, `four_corners`, `frame_tabs` | `off` |
| `material_palette` | Material / color palette | `walnut_gradient`, `birch_natural`, `slate_indigo`, `terracotta_warm`, `forest_teal` | `walnut_gradient` |

## Outer shape and layout

Stored under `envelope_options` in the recipe. They are at the top and at the bottom of the left panel.

| Key | Meaning | Values | Default |
|---|---|---|---|
| `outer_shape` | Outer shape | `on`, `off` | `on` |
| `polygon_orientation` | Polygon orientation | `flat_top`, `point_top` | `flat_top` |
| `inscribed_circle_layout` | Inscribed circle composition | `off`, `on` | `off` |
| `panel_layout_mode` | Panel layout mode *(stored in old designs, has no effect)* | `standard`, `nested_frames`, `diagonals`, `mirrored_corners`, `repeated_sides` | `standard` |
| `compatible_symmetry_only` | Compatible whole-panel symmetry filter *(stored in old designs, has no effect)* | `off`, `on` | `off` |
| `stack_mode` | Multilayer stack discipline | `strictly_nested`, `artistic` | `strictly_nested` |

---

← [Pattern Gallery](PATTERN_GALLERY.md) · [Docs Hub](README.md) · [Creative Tools](CREATIVE_TOOLS.md) →
