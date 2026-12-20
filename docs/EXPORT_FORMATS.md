[Home](../README.md) › [Docs Hub](README.md) › **Prepare & Cut**

# Export Formats

All files are made from the exact, checked drawing in real size. Units are always millimetres.

**Contents:** [Which format](#which-format) · [SVG](#svg) · [DXF](#dxf) · [PNG](#png) · [ZIP](#zip) · [Recipe](#recipe-json) · [Kerf coupon](#kerf-coupon) · [Crossing marks](#crossing-marks) · [Import](#import-into-your-laser-software) · [Why an export is blocked](#why-an-export-is-blocked)

## Which format

| You want to | Use |
|---|---|
| Cut with LightBurn, or edit in Inkscape or Illustrator | SVG |
| Use CAD or CAM software | DXF |
| Show or print the design | PNG |
| Cut a design with several layers, or archive everything | ZIP |
| Open the design in Mandala Studio again | Recipe JSON, or the ZIP |

Except for the ZIP, files contain the front layer of a design with several layers.

## SVG

- Width, height, and `viewBox` match, so programs import it in real size.
- Black lines without filling, 0.2 mm wide. The width can be changed in the settings and does not change the size of the piece.
- Two groups: `Openings` first, then `Perimeter`, so the outer edge is cut last.
- A round panel is a real `<circle>`, not a polygon.
- No text, pictures, or styles.

When the design cannot be cut, the API can still return a *diagnostic* SVG with red lines, to look at the problem. Do not cut it.

## DXF

ASCII DXF with `$INSUNITS = 4` (millimetres). The Y axis points up, as usual in CAD.

| Layer | Colour | Content |
|---|---|---|
| `CUT_INNER` | Red | Openings. Cut them first |
| `CUT_OUTER` | White or black | Outer edge. Cut it last |
| `REGISTRATION` | Green | Alignment holes, when there are several layers. Cut them too |
| `WEAVE` | Blue | [Crossing marks](#crossing-marks). **Do not cut them** |

| Profile | Format | Use it when |
|---|---|---|
| Modern | R2010, full circles as `CIRCLE`, everything else as closed `LWPOLYLINE` | Usually |
| Compat | R2000, closed `LWPOLYLINE` only | Circles are missing, or the file does not open |

## PNG

- 150, 300, or 600 dots per inch, at real size. A panel of 304.8 mm has 3600 pixels at 300 DPI. The API allows 72 to 1200.
- *Material* shows the filled piece, *Contours* the cut lines.
- Transparent or white background, chosen in the settings.
- Available even when the design cannot be cut.

## ZIP

| File | Content |
|---|---|
| `svg/layer-01-name.svg` and so on | One SVG per layer, numbered from the front |
| `dxf/layer-01-name.dxf` | One DXF per layer |
| `png/layer-01-name-preview.png` | A picture of each layer, at up to 300 DPI |
| `calibration/scale-check-50x30mm.svg` | Test piece for size and kerf |
| `recipe.json` | The design, to open it again |
| `validation_report.json` | Result of all checks, layer by layer |
| `manifest.json` | Versions of the program parts that made the files |
| `CAM-README.txt` | Short notes for the laser |
| `checksums.sha256` | Check sums of all files |

All layers have the same origin. Do not centre them one by one.

To check that nothing was damaged: `sha256sum -c checksums.sha256` in the unpacked folder.

## Recipe JSON

The design itself: all settings, locks, layers, and the seed. It has a few kilobytes, or more with an uploaded motif. See [Recipe Format](RECIPE_FORMAT.md).

## Kerf coupon

A rectangle of 50 × 30 mm with an opening of 20 × 10 mm. See the [Calibration Guide](CALIBRATION_GUIDE.md).

## Crossing marks

A cut panel is one piece, so where two bands cross, the picture cannot show which one is on top. With **Contour lines only**, short lines mark the upper band if the uploaded picture showed it.

These lines are in the SVG group `Weave` (blue) and on the DXF layer `WEAVE`. They are marks to **engrave or score**. Cutting them would split the panel. Switch the layer off if you do not engrave.

## Import into your laser software

1. Import the file and **check the size first**. If a 300 mm panel comes in as 11.8 or 7620, set the import unit to millimetres.
2. Set the kerf offset, or leave it off when Mandala Studio corrects it. See [Kerf](MANUFACTURING.md#kerf).
3. Cut inner shapes first. Most programs have an option for this.
4. Set `WEAVE` to engrave, or switch it off.
5. Keep the position of layers from a ZIP.
6. Cut a small test piece.

## Why an export is blocked

The **Export** button is grey until the badge says *Verified*. While it says *Draft* or *Validating*, wait a moment. *Blocked* means that a check failed; the alerts say which one. See [Alerts](MANUFACTURING.md#alerts).

---

← [Calibration Guide](CALIBRATION_GUIDE.md) · [Docs Hub](README.md) · [Command Line](COMMAND_LINE.md) →
