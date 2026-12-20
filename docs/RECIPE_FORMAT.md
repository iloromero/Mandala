[Home](../README.md) › [Docs Hub](README.md) › **Automate & Connect**

# Recipe Format

A design is a small JSON document, the *recipe* or *Design DNA*. The same recipe always gives the same drawing. This page is for everyone who reads or writes these files with a program.

Get one with **Files → Download**, **Export → Recipe JSON**, `GET /api/presets/{preset_id}`, or from `recipe.json` in an export ZIP. Examples are in [`samples/`](../samples).

**Contents:** [Example](#example) · [Fields](#fields) · [Rules](#rules) · [Patterns and variants](#patterns-and-variants) · [Hidden parts](#hidden-parts) · [Uploaded motif](#uploaded-motif) · [Hashes](#hashes) · [Versions](#versions) · [Change a recipe with a program](#change-a-recipe-with-a-program)

## Example

Settings that are left out get their default value, so a recipe can be very short:

```json
{
  "name": "My rosette",
  "schema_version": "1.2.0",
  "parameters": {
    "global.base_shape": "circle",
    "global.width_mm": 300,
    "motif.primary": "compass_rosette",
    "symmetry.order": 12,
    "layout.ring_count": 3,
    "variation.seed": 42
  }
}
```

## Fields

| Field | Content | Changes the drawing |
|---|---|---|
| `name` | Name of the design | No |
| `schema_version` | Version of this format, now `1.2.0` | No |
| `engine_version`, `prng_version` | Versions that made the recipe | No |
| `preset_id` | Preset it started from, or `null` | No |
| `recipe_hash` | Check sum, written by the app and ignored when read | No |
| `parameters` | The 80 settings. [Parameter Dictionary](PARAMETER_DICTIONARY.md) | Yes |
| `locks` | `true` for each setting that automatic tools must not change | No |
| `envelope_options` | Outer shape on or off, orientation, layout. [List](PARAMETER_DICTIONARY.md#outer-shape-and-layout) | Yes |
| `multilayer` | Layers. [List](PARAMETER_DICTIONARY.md#layers) | Only with several layers |
| `algorithm_coefficients` | `variant` of a pattern, and the data of an uploaded motif | Yes |
| `construction_tree` | Parts that were hidden | Yes |
| `material_profile` | Material name, `kerf_calibrated`, cut speed, pierce delay, hourly rate | No |
| `export_profile` | Export choices, and `contour_lines` | No |
| `ancestry` | Hashes of the designs it came from | No |
| `layer_overrides`, `ring_overrides`, `ui_state` | Reserved. Stored and not used | No |

## Rules

- Lengths are in millimetres, angles in degrees. A key that ends in `_pct` is a percentage.
- Whole numbers must be written without a decimal point.
- An unknown setting, a value outside its limits, or a value that is not a number is refused. The error names every wrong field. Nothing is corrected silently.
- A shape other than a rectangle takes its height from the width. For a rectangle, the aspect ratio follows from width and height.
- The frame has to be narrower than 40% of the shorter side.
- The central opening has to fit inside the frame.

## Patterns and variants

`motif.primary` and `motif.secondary` hold the ID of a pattern from the [Pattern Gallery](PATTERN_GALLERY.md). A few patterns have variants that the app does not offer yet:

```json
"algorithm_coefficients": {"variant": "flower_of_life_lattice"}
```

`GET /api/capabilities` lists the `variants` of every pattern. Not every listed variant changes the drawing.

## Hidden parts

Only hidden parts are stored:

```json
"construction_tree": [
  {"id": "node_border", "name": "Border ornament", "op": "frame", "visible": false, "locked": false, "params": {}}
]
```

| `id` | Part |
|---|---|
| `node_primary`, `node_secondary` | Main and second pattern |
| `node_bridges` | Support bars |
| `node_border`, `node_corners` | Border and corner ornaments |

The outer shape is switched off with `"envelope_options": {"outer_shape": "off"}`.

## Uploaded motif

A design copied from a picture has `"motif.primary": "uploaded_motif"` and stores one repeating sector per ring zone under `algorithm_coefficients.uploaded`. This part is written by **Upload Design** and checked when the recipe is opened. It is not meant to be written by hand.

## Hashes

| Hash | Made from | Use |
|---|---|---|
| `recipe_hash` | All fields that can change the drawing | Is it the same recipe? |
| `geometry_hash` | The finished outline, rounded to 0.001 mm | Is it the same drawing? Returned by preview, validate, and the command line |

Both are SHA-256. Two different recipes can give the same `geometry_hash`, for example when a setting has no effect.

## Versions

Older recipes are converted when they are opened:

| From | What happens |
|---|---|
| 0.9 | Old names of shape and width are replaced |
| 1.0.0 | Settings that had no effect before 1.1.0 get neutral values, so the old drawing stays the same |
| 1.1.0 | The same for `symmetry.reflection`, `symmetry.alternating_rotation_deg`, and `interconnect.bridge_orientation`, which had no effect before 1.2.0 |

A recipe from a newer version of the app is refused with an explanation.

## Change a recipe with a program

```python
import json

with open("my-design.json") as f:
    recipe = json.load(f)

for repeats in (8, 12, 16):
    recipe["name"] = f"My design {repeats}"
    recipe["parameters"]["symmetry.order"] = repeats
    with open(f"my-design-{repeats}.json", "w") as f:
        json.dump(recipe, f, indent=2)
```

Check and export the files with the [command line](COMMAND_LINE.md) or the [API](API_GUIDE.md).

---

← [API Reference](API_REFERENCE.md) · [Docs Hub](README.md) · [AI Models](AI_MODELS.md) →
