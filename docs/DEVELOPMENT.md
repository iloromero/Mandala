[Home](../README.md) › [Docs Hub](README.md) › **Architecture & Contributing**

# Development

How the program is built, where things are, and how to change and test it. The reasons behind the design are in the [Architecture Decision Record](ADR.md).

**Contents:** [Set up](#set-up) · [Overview](#overview) · [Folders](#folders) · [How a design is drawn](#how-a-design-is-drawn) · [How an upload is recreated](#how-an-upload-is-recreated) · [Interface](#interface) · [Tests](#tests) · [Documentation](#documentation) · [Common changes](#common-changes) · [Rules](#rules-that-must-hold)

## Set up

```bash
cd backend && uv sync --extra dev
.venv/bin/uvicorn mandala_api.main:app --reload --port 8000

cd frontend && npm install
npm run dev          # http://127.0.0.1:5173, passes /api on to port 8000
```

`npm run build` checks the types and writes `frontend/dist`, which the backend serves. A running app uses the new files at once.

Set `MANDALA_DATA_DIR` to another folder while you try things, so your real projects stay untouched.

## Overview

```mermaid
flowchart TB
    UI["frontend: React and TypeScript"] -->|"HTTP"| API["mandala_api: FastAPI"]
    CLI["mandala-cli"] --> CORE
    API --> CORE["mandala_core: geometry, checks, export"]
    API --> DB[("SQLite: projects")]
    API -.->|"optional"| LLM["Ollama, vLLM, llama.cpp, LM Studio, paid services"]
```

`mandala_core` knows nothing about the web, the database, or AI. It can be used as a Python library:

```python
from mandala_core.exporters import export_svg
from mandala_core.pipeline import run_pipeline
from mandala_core.presets import get_preset_recipe

recipe = get_preset_recipe("compass_12")
recipe.parameters["symmetry.order"] = 16
result = run_pipeline(recipe)
print(result.validation.status, result.geometry_hash)
svg = export_svg(result.contours, result.envelope.bounding_box_mm)
```

## Folders

### `backend/mandala_core`

| File | Purpose |
|---|---|
| `registry.py` | The 80 settings with limits, defaults, and help texts. The app, the API, and the documentation read them from here |
| `recipe.py` | The design document: checks, hashes, and conversion of old versions |
| `presets.py` | The ready-made designs |
| `constructions/` | The 75 patterns, in files by group, and `uploaded.py` for copied motifs |
| `pipeline.py` | Draws a design from start to finish |
| `envelopes.py` | The five outer shapes and the frame |
| `ring_layout.py`, `rib_style.py` | Ring spacing and turns; curve tension and round corners. They work for every pattern |
| `sector_symmetry.py` | Measures the repeats of a pattern; mirrors them, curves them, or turns every second one |
| `primitives.py` | Lines, rings, contours, and hashes |
| `manufacturing.py` | Checks, bridges, kerf, corner rounding, coupon |
| `even_bridges.py` | Evenly spread bridges for uploaded motifs |
| `multilayer.py` | Stacks of layers |
| `exporters.py` | SVG, DXF, PNG, ZIP |
| `creative.py` | Surprise Me, Vary, Evolve |
| `prng.py` | Random numbers that are the same on every computer |
| `composition.py` | Parts of a design that can be hidden |
| `upload_reader.py` | Reads uploaded files: material, outline, real size |
| `scene_locator.py`, `perspective.py` | Finds a design in a photo; removes the camera tilt |
| `reverse_engineer.py` | Searches for the pattern and settings that match an upload |
| `sector_trace.py`, `weave.py` | Copies a repeating sector; keeps band crossings |
| `gpu_backend.py` | Experimental, for benchmarks only |
| `manifest.py` | Versions, accuracy, and workload limits |
| `cli.py` | The command line |

### `backend/mandala_api`

| File | Purpose |
|---|---|
| `main.py` | The app and most addresses |
| `routers/reverse_engineer.py`, `match_jobs.py` | Uploads and their jobs, one at a time |
| `jobs.py` | Drawing jobs; gives up outdated requests |
| `storage.py` | Projects in SQLite |
| `model_discovery.py` | Finds AI servers and lists their models |
| `ai_adapter.py` | Requests to a model, checks of its answers, and the built-in alert repair |
| `design_naming.py` | Names for recreated designs |
| `errors.py` | The common form of errors |

### `frontend/src`

| File | Purpose |
|---|---|
| `App.tsx` | State of the page, top bar, status bar, undo |
| `api.ts`, `types.ts` | All requests, and the types of the answers |
| `settings.ts` | Settings of the browser, laser profiles, and their updates |
| `components/InspectorPanel.tsx`, `NumericControl.tsx` | Left panel |
| `components/CanvasViewport.tsx`, `Exploded3DView.tsx` | Drawing in 2D and 3D |
| `components/RightDrawer.tsx`, `LayersPanel.tsx` | Right panel |
| `components/RecreateDialog.tsx`, `SettingsModal.tsx` | Upload and settings windows |
| `utils/size.ts`, `units.ts` | Size measures, fitting to the laser bed, and typing of lengths |

### Other folders

`docs/` is this documentation, `samples/` has exported examples, and `references/` has drawings that the first presets were modelled on. The app does not load `references/`.

## How a design is drawn

`run_pipeline(recipe, draft)` runs these steps:

1. **Check** the recipe and estimate the workload.
2. **Outline:** the outer shape and the frame.
3. **Pattern:** the primary and secondary construction, with ring layout, rib style, medallions, rotation, offset, and support bars.
4. **Material:** everything is joined into one area, cut off at the edge, and its corners are rounded.
5. **Loose parts** get bridges, are removed, or are reported.
6. **Cut lines:** kerf, simplification, and short segments.
7. **Checks** and the geometry hash.

Outline and pattern are kept in a small cache. A draft uses coarser curves and skips the rounding.

The pipeline notes which settings are read. That list, `used_parameters`, is what the app uses to say *No effect on this design*.

## How an upload is recreated

`match_upload` in `reverse_engineer.py` runs the steps described in [Recreating a Design](UPLOAD_DESIGN.md#how-it-works), in several processes at low priority. Good to know:

- Candidates are drawn at full accuracy, because a draft changes the structure of many patterns.
- A file can be read in several ways. All readings take part, and the score decides.
- `width_for_bed` rounds down to whole tenths of a millimetre, so later rounding cannot make a panel larger than the bed.

## Interface

- The browser holds the design. Each change sends the complete recipe.
- While a slider moves, drafts are requested. Letting go requests the exact drawing.
- Presets are enlarged to the laser bed in the browser (`sizedToBed`). Stored presets never change, so their hashes stay the same.
- Raise `profileVersion` in `settings.ts`, and extend `upgraded`, when a default setting changes.

## Tests

```bash
cd backend
.venv/bin/pytest -q                                  # everything, about 5 minutes
.venv/bin/pytest -q tests/test_model_discovery.py    # one file
cd ../frontend && npx tsc --noEmit                   # types of the interface
```

| File | Covers |
|---|---|
| `test_core_and_geometry.py` | Settings, shapes, checks, export, repeatability |
| `test_generators_creative_api.py` | All patterns and presets, creative tools, AI rules, API |
| `test_ring_and_rib_settings.py` | Ring and rib settings, laser limits |
| `test_symmetry_and_bridges.py` | Reflection, alternating rotation, bridge directions |
| `test_reverse_engineer.py` | Uploads: reading, sizing, matching, copying |
| `test_design_naming.py`, `test_model_discovery.py` | Names, AI servers |
| `test_docs.py` | Links and completeness of this documentation |

The tests need no AI model and no network.

## Documentation

These pages are generated and must not be edited by hand: *Parameter Dictionary*, *Pattern Gallery*, *Presets*, *Capability Matrix*, and *API Reference*. After changing a setting, pattern, preset, or address:

```bash
cd backend && PYTHONPATH=. .venv/bin/python scripts/generate_reference_docs.py
```

`generate_docs_and_benchmarks.py` also renews `samples/` and the [Benchmarks](BENCHMARKS.md), which takes longer and depends on your computer.

`test_docs.py` fails when a link is broken, or when a setting, pattern, preset, or address is missing.

## Common changes

| Task | Where to start |
|---|---|
| Add a pattern | [Generator Authoring Guide](GENERATOR_AUTHORING.md) |
| Add a preset | `CURATED_PRESETS` in `presets.py` |
| Change a limit or help text | `registry.py` |
| Add a laser profile | `LASER_MACHINE_PRESETS` in `settings.ts` |
| Recognise another AI server | `SOFTWARE_BY_OWNER` and `USUAL_PORTS` in `model_discovery.py` |
| Add an address to the API | `main.py` or a file in `routers/`. Describe the address, every field, and every error |

## Rules that must hold

- **Repeatable.** The same recipe gives the same hash. Use `ctx.rng` for chance, never `random` or the time.
- **Old designs stay the same.** Presets and saved recipes must keep their drawing. If a change affects it, raise the schema version and convert old recipes.
- **Alerts are cleared by changing the drawing**, never by relaxing a limit or pretending a kerf was measured.
- **Nothing leaves the computer** unless the user set up a server for it.
- **Refuse, do not guess.** A wrong value gives an error that names the field.

---

← [AI Models](AI_MODELS.md) · [Docs Hub](README.md) · [Generator Authoring Guide](GENERATOR_AUTHORING.md) →
