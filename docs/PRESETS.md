[Home](../README.md) › [Docs Hub](README.md) › **Design & Explore**

# Presets

**On this page:** [Square](#square) · [Circle](#circle) · [Rectangle](#rectangle) · [Hexagon](#hexagon) · [Octagon](#octagon)

*This page is generated from the code by `backend/scripts/generate_reference_docs.py`. Do not edit it by hand.*

The 22 designs in the preset list of the top bar. Numbers are for the stored size. The app opens a preset as large as your laser bed allows, and its ribs grow with it.

Over the API and the command line, every pattern also has a test preset named `algo_` and its ID, for example `algo_compass_rosette`.

## Square

| Preset | |
|---|---|
| <img src="images/presets/stella.png" width="200" alt="Stella"> | **Stella**<br>`stella`<br>Square with nested 8-point star, pointed petals in a central diamond, and recursive L/2 corner rosettes.<br>*Pattern:* Islamic Star & Stella Rosette<br>*Size:* 304.8 × 304.8 mm, 521 openings, 21.9 m of cuts |
| <img src="images/presets/stella_7_layer.png" width="200" alt="Stella 7-Layer Shadowbox"> | **Stella 7-Layer Shadowbox**<br>`stella_7_layer`<br>Seven 1/8-inch (3.175 mm) strictly nested layers (22.225 mm total) with layer-3 accent circles and solid backing.<br>*Pattern:* Islamic Star & Stella Rosette<br>*Size:* 304.8 × 304.8 mm, 425 openings, 19.8 m of cuts on the front one of 7 layers |
| <img src="images/presets/sierpinski_carpet_square.png" width="200" alt="Sierpinski Architectural Carpet"> | **Sierpinski Architectural Carpet**<br>`sierpinski_carpet_square`<br>Recursive 3x3 rectangular partition with structural cross-ties inside a square frame.<br>*Pattern:* Sierpinski Carpet<br>*Size:* 304.8 × 304.8 mm, 209 openings, 14.2 m of cuts |
| <img src="images/presets/voronoi_lattice_square.png" width="200" alt="Centroidal Voronoi Lattice"> | **Centroidal Voronoi Lattice**<br>`voronoi_lattice_square`<br>Lloyd-relaxed symmetric Voronoi cellular screen in a nested square frame.<br>*Pattern:* Voronoi Cells (Centroidal)<br>*Size:* 304.8 × 304.8 mm, 53 openings, 8.6 m of cuts |
| <img src="images/presets/penrose_square.png" width="200" alt="Penrose Quasicrystal Panel"> | **Penrose Quasicrystal Panel**<br>`penrose_square`<br>Five-fold Penrose P3 rhomb subdivision framed in a crisp square border.<br>*Pattern:* Penrose P2/P3 Tiling<br>*Size:* 304.8 × 304.8 mm, 73 openings, 11.9 m of cuts |

## Circle

| Preset | |
|---|---|
| <img src="images/presets/luna.png" width="200" alt="Luna"> | **Luna**<br>`luna`<br>Circular rim, 8 tangent satellite disks (each with 6 sub-satellites), counter-rotating spiral flowers, and filled interstices.<br>*Pattern:* Tangent Ring Packing (Luna)<br>*Size:* Ø 304.8 mm, 601 openings, 22.9 m of cuts |
| <img src="images/presets/felce.png" width="200" alt="Felce (Framed Botanical)"> | **Felce (Framed Botanical)**<br>`felce`<br>Eight alternating fern leaves with recursive venation fitted cleanly inside a circular frame with verified radial bridges.<br>*Pattern:* Botanical Fern & L-Systems (Felce)<br>*Size:* Ø 304.8 mm, 265 openings, 12.9 m of cuts |
| <img src="images/presets/compass_12.png" width="200" alt="Compass 12"> | **Compass 12**<br>`compass_12`<br>Twelve overlapping equal circles replicated every 30 degrees with center closure and circular frame.<br>*Pattern:* Compass Rosette & Flower of Life<br>*Size:* Ø 304.8 mm, 60 openings, 7.7 m of cuts |
| <img src="images/presets/apollonian_medallion.png" width="200" alt="Apollonian Gasket Medallion"> | **Apollonian Gasket Medallion**<br>`apollonian_medallion`<br>Descartes' theorem mutually tangent circle packing in a circular medallion.<br>*Pattern:* Apollonian Gasket<br>*Size:* Ø 304.8 mm, 68 openings, 7.2 m of cuts |
| <img src="images/presets/vogel_sunflower_circle.png" width="200" alt="Vogel Phyllotaxis Sunflower"> | **Vogel Phyllotaxis Sunflower**<br>`vogel_sunflower_circle`<br>Golden-angle (137.508 deg) phyllotaxis cells joined along 8 and 13 Fibonacci parastichy spirals.<br>*Pattern:* Fibonacci & Vogel Phyllotaxis<br>*Size:* Ø 304.8 mm, 342 openings, 15.5 m of cuts |

## Rectangle

| Preset | |
|---|---|
| <img src="images/presets/rect_botanical_2to1.png" width="200" alt="Botanical Screen (2:1)"> | **Botanical Screen (2:1)**<br>`rect_botanical_2to1`<br>Long 2:1 rectangular botanical screen with populated corners and side rosette extensions.<br>*Pattern:* Islamic Star & Stella Rosette with Botanical Fern & L-Systems (Felce)<br>*Size:* 457.2 × 228.6 mm, 541 openings, 23.0 m of cuts |
| <img src="images/presets/rect_gallery_3to1.png" width="200" alt="Architectural Gallery Panel (3:1)"> | **Architectural Gallery Panel (3:1)**<br>`rect_gallery_3to1`<br>Wide 3:1 rectangular rosette panel demonstrating continuous side population and structural frame.<br>*Pattern:* Islamic Star & Stella Rosette<br>*Size:* 540.0 × 180.0 mm, 521 openings, 23.4 m of cuts |
| <img src="images/presets/rect_16x9_hex.png" width="200" alt="16x9 Mirrored Hexagonal Screen"> | **16x9 Mirrored Hexagonal Screen**<br>`rect_16x9_hex`<br>16x9 inch rectangular screen combining Delaunay crystal cells with a continuous border.<br>*Pattern:* Delaunay Triangulation<br>*Size:* 406.4 × 228.6 mm, 80 openings, 10.4 m of cuts |
| <img src="images/presets/rect_carpet_panel.png" width="200" alt="Recursive Partition Transom"> | **Recursive Partition Transom**<br>`rect_carpet_panel`<br>2:1 rectangular Sierpinski partition panel for architectural transom grilles.<br>*Pattern:* Sierpinski Carpet<br>*Size:* 400.0 × 200.0 mm, 177 openings, 13.3 m of cuts |

## Hexagon

| Preset | |
|---|---|
| <img src="images/presets/hex_honeycomb_snowflake.png" width="200" alt="Hexagonal Honeycomb & Snowflakes"> | **Hexagonal Honeycomb & Snowflakes**<br>`hex_honeycomb_snowflake`<br>Flat-top regular hexagon with nested 6-fold Koch snowflakes and structural radial spokes.<br>*Pattern:* Koch Snowflake & Border<br>*Size:* 304.8 × 264.0 mm, 40 openings, 8.3 m of cuts |
| <img src="images/presets/hex_flower_of_life.png" width="200" alt="Flower of Life Hexagon"> | **Flower of Life Hexagon**<br>`hex_flower_of_life`<br>Point-top regular hexagon enclosing the classical 90-petal Flower of Life lattice.<br>*Pattern:* Compass Rosette & Flower of Life<br>*Size:* 304.8 × 352.0 mm, 150 openings, 14.1 m of cuts |
| <img src="images/presets/hex_sierpinski_crystal.png" width="200" alt="Hexagonal Sierpinski Crystal"> | **Hexagonal Sierpinski Crystal**<br>`hex_sierpinski_crystal`<br>Six-sector Sierpinski triangle mandala inside a flat-top hexagon.<br>*Pattern:* Sierpinski Triangle<br>*Size:* 304.8 × 264.0 mm, 250 openings, 11.1 m of cuts |
| <img src="images/presets/hex_golden_pentagons.png" width="200" alt="Golden Ratio Pentagram Hex"> | **Golden Ratio Pentagram Hex**<br>`hex_golden_pentagons`<br>Recursive golden-ratio pentagons centered in a hexagonal border with radial bridges.<br>*Pattern:* Golden-Ratio Pentagons<br>*Size:* 304.8 × 264.0 mm, 445 openings, 12.4 m of cuts |

## Octagon

| Preset | |
|---|---|
| <img src="images/presets/oct_star_lattice.png" width="200" alt="Octagonal Star Lattice"> | **Octagonal Star Lattice**<br>`oct_star_lattice`<br>Regular flat-top octagon with 8-fold Islamic star strapwork and nested petals.<br>*Pattern:* Islamic Star & Stella Rosette<br>*Size:* 304.8 × 304.8 mm, 129 openings, 11.8 m of cuts |
| <img src="images/presets/oct_guilloche_rosette.png" width="200" alt="Octagonal Guilloche Engine-Turn"> | **Octagonal Guilloche Engine-Turn**<br>`oct_guilloche_rosette`<br>Nested harmonic guilloche wave envelopes anchored in a regular octagon.<br>*Pattern:* Guilloche Harmonic Envelopes<br>*Size:* 304.8 × 304.8 mm, 49 openings, 9.2 m of cuts |
| <img src="images/presets/oct_hypotrochoid_spire.png" width="200" alt="Hypotrochoid Octagon"> | **Hypotrochoid Octagon**<br>`oct_hypotrochoid_spire`<br>Closed rational hypotrochoid rosette framed in a point-top octagon.<br>*Pattern:* Hypotrochoids & Hypocycloids<br>*Size:* 304.8 × 304.8 mm, 57 openings, 6.9 m of cuts |
| <img src="images/presets/oct_superformula_bloom.png" width="200" alt="Gielis Superformula Bloom"> | **Gielis Superformula Bloom**<br>`oct_superformula_bloom`<br>Concentric 8-lobe Gielis superformula bands in a regular octagon.<br>*Pattern:* Gielis Superformula & Superellipses<br>*Size:* 304.8 × 304.8 mm, 48 openings, 9.2 m of cuts |

---

← [Interface Reference](INTERFACE_REFERENCE.md) · [Docs Hub](README.md) · [Pattern Gallery](PATTERN_GALLERY.md) →
