[Home](../README.md) › [Docs Hub](README.md) › **Prepare & Cut**

# Cutting Checks and Laser Settings

Every design is checked before it can be exported. This page explains each check, how it is measured, what to do about it, and how the laser settings work.

**Contents:** [Alerts](#alerts) · [How the checks measure](#how-the-checks-measure) · [Loose parts and bridges](#loose-parts-and-bridges) · [Kerf](#kerf) · [Laser profiles](#laser-profiles) · [Corners and short lines](#corners-and-short-lines) · [Numbers in the report](#numbers-in-the-report) · [What is not checked](#what-is-not-checked)

## Alerts

Alerts are shown in the status bar. A click zooms to the place. **Warnings** are yellow and do not stop you. **Errors** are red and block SVG, DXF, and ZIP.

| Alert | Kind | Meaning | What helps |
|---|---|---|---|
| `THIN_WEB` | Warning | The narrowest rib is below your minimum bridge width | Wider ribs, less depth, fewer repeats |
| `THIN_FOR_STOCK` | Warning | A rib is narrower than half the sheet thickness, so it can break or burn | Wider ribs or a thinner sheet |
| `NARROW_OPENING` | Warning | An opening is below your minimum opening width | Less detail, thinner ribs |
| `HIGH_CUT_DENSITY` | Warning | Too many cuts in one square centimetre, which heats the material | Less detail, a larger panel |
| `UNCALIBRATED_KERF` | Warning | The kerf was not measured on your laser | [Measure it](CALIBRATION_GUIDE.md) |
| `EXCEEDS_BED` | Warning | The design is larger than the laser bed, lying and standing | A smaller size, or the right bed size in the settings |
| `DISCONNECTED_ISLANDS` | Error | Parts would fall out | **Island handling** on *auto bridge* |
| `EMPTY_GEOMETRY` | Error | Nothing is left to cut | Undo, or show a hidden part again |
| `INVALID_GEOMETRY` | Error | An outline crosses itself | Change a value slightly; please report it |
| `BORDER_VIOLATION` | Error | Something sticks out of the panel | Undo; please report it |

`EXCEEDS_BED` belongs to the app, because only your browser knows your laser. The API does not report it.

**AI Fix Alerts** searches for small changes that clear the alerts. It is described under [AI Models](AI_MODELS.md#ai-fix-alerts-and-ai-improve-design).

## How the checks measure

| Check | Method |
|---|---|
| Narrowest rib | The material is shrunk step by step until a part breaks off, and the distance between neighbouring openings is measured. *(est)* marks a value from the first method. Up to 300 openings are measured directly |
| Narrowest opening | Estimated from area and outline of each opening, and from its bounding box |
| Cut density | Length of cuts in each cell of a 10 × 10 mm grid |
| Loose parts | Number of separate pieces of material |
| Edge | Material outside the panel, with a tolerance of 0.05 mm |

Drafts are drawn with a coarser curve (0.25 mm) while you drag a slider. Only the exact drawing is checked for export. It deviates from the true curve by at most the **Simplification chord deviation**, 0.05 mm by default.

## Loose parts and bridges

**Island handling** decides what happens to material that touches nothing:

| Value | Result |
|---|---|
| *auto bridge* (default) | A bridge joins each loose part to the main piece by the shortest way |
| *remove below threshold* | Only the largest piece stays |
| *report only*, *suggest bridges* | Nothing is changed, and the alert appears |

**Structural bridge width** sets the width of the bridges. With **Required independent connections** at 2 or more, every loose part larger than 25 mm² gets a second bridge.

In a design copied from a picture, equal parts get equal bridges, spread evenly around the centre.

**Connectivity requirement** set to *multiple allowed* accepts separate pieces without an error. Use it for inlays.

**Bridge count** is something else: it adds support bars between the pattern and the frame.

**Bridge orientation** sets the direction of both, the support bars and the bridges for loose parts:

| Value | Support bars | Bridges for loose parts |
|---|---|---|
| *symmetry aware* (default) | Straight outwards | The shortest way |
| *radial* | Straight outwards | Straight outwards or inwards |
| *diagonal* | At 45° | At 45° |
| *tangential* | Along the edge, like the spokes of a bicycle wheel | Along the rings |
| *shortest valid* | Straight to the nearest side of the frame | The shortest way |

A bridge that would be blocked or much longer in the chosen direction takes the shortest way.

## Kerf

The laser burns away a thin line, the **kerf**, usually 0.05 to 0.3 mm wide. Without correction, a piece comes out smaller by the kerf, and its openings larger. The kerf depends on the machine, the material, the focus, and the speed, so measure it for each material: [Calibration Guide](CALIBRATION_GUIDE.md).

| Kerf compensation | Who corrects | In your laser software |
|---|---|---|
| **External CAM** (default) | The laser software | Set the kerf offset there |
| **Internal Engine** | Mandala Studio moves every cut line by half the kerf: outer edges outwards, openings inwards | Switch the offset off |
| **Off** | Nobody | Leave it off |

Correct in one place only. Otherwise the kerf is applied twice.

With *Internal Engine*, the file is larger than the finished piece by one kerf. That is intended: after cutting, the piece has the size you entered.

## Laser profiles

Settings → **Laser & Material**. A profile fills in typical values, which you can change. The kerf of a profile never counts as measured.

| Profile | Bed (mm) | Sheet (mm) | Kerf (mm) | Min. bridge / opening (mm) | Max. density (mm/cm²) |
|---|---|---|---|---|---|
| Creality Falcon2 22W (default) | 400 × 415 | 3.175 | to be measured | 2.0 / 2.0 | 45 |
| Creality Falcon A1 Pro 20W | 358 × 268 | 3.175 | to be measured | 2.0 / 2.0 | 45 |
| Universal Safe Default | 600 × 400 | 3.175 | to be measured | 2.0 / 2.0 | 45 |
| CO₂ laser, 40 to 100 W | 700 × 500 | 3.0 | 0.15 | 1.8 / 1.8 | 50 |
| Diode laser, 10 to 40 W | 400 × 400 | 3.0 | 0.12 | 2.0 / 2.0 | 42 |
| Fiber or galvo laser, metal | 300 × 300 | 1.0 | 0.05 | 1.0 / 1.0 | 80 |
| Paper, cardstock, craft cutter | 305 × 305 | 0.5 | 0.08 | 1.2 / 1.2 | 65 |

**What uses the bed size**

- A preset opens at the largest size that fits the bed. Its ribs, frame, and other lengths grow with it. They never get thinner than in the original.
- A recreated picture gets the largest size that fits; see [Size](UPLOAD_DESIGN.md#size).
- `EXCEEDS_BED` compares the design with the bed, lying and standing.
- Opened projects and files keep their size.

**What belongs to the design:** all other values are stored in each design. Changing the profile does not change an open design until you press **Apply Laser Profile to Current Design**. Then the sheet thickness, kerf, limits, and material name are copied into it.

## Corners and short lines

Three settings in the left panel make cutting easier. The first two are locked; open the lock to change them.

| Setting | What it does |
|---|---|
| **Minimum internal radius** | Rounds the corners of all openings to at least this radius, against charring and cracks |
| **Minimum segment length** | Joins tiny pieces of the cut lines, for lasers that stutter on curves. 0 switches it off |
| **Junction rounding radius** | Fills the sharp corners where ribs meet, which makes joints stronger |

Openings that are too small to cut, below about 1 mm², are closed automatically.

## Numbers in the report

`POST /api/validate` and `mandala-cli validate` return the full report:

| Field | Meaning |
|---|---|
| `status` | `valid`, `warnings`, or `blocked` |
| `export_allowed` | Whether SVG, DXF, and ZIP are possible |
| `piece_count`, `opening_count`, `pierce_count` | Separate pieces, holes, and places where the laser starts |
| `total_cut_length_mm` | Length of all cuts |
| `retained_area_mm2`, `waste_ratio` | Material that stays, and the share that falls out |
| `narrowest_bridge_mm`, `narrowest_opening_mm` | The narrowest rib and opening |
| `max_local_cut_density_mm_per_cm2` | The densest square centimetre |
| `target_dimensions_mm` | Size you asked for |
| `toolpath_dimensions_mm` | Size of the lines in the file |
| `estimated_as_cut_dimensions_mm` | Expected size of the finished piece |
| `estimated_cut_time_s`, `estimated_cost` | Only with a cut speed, and a machine rate, in the design's material profile |
| `findings` | The alerts, each with the measured value, the limit, and the place |

The time is the cut length divided by the speed, plus the pierce delay for each start. Movements between cuts and slowing down in corners are not included, so a real job takes longer.

## What is not checked

The app knows the geometry, not your material. It cannot tell whether plywood has a weak layer, whether a long thin rib will bend, or whether your power and speed cut through. Make a small test cut first, use extraction, never cut PVC or other materials that release toxic fumes, and never leave a running laser alone.

---

← [Layers](LAYERS.md) · [Docs Hub](README.md) · [Calibration Guide](CALIBRATION_GUIDE.md) →
