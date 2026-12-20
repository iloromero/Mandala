[← Back to Project Home](../README.md)

# Mandala Studio Documentation

Everything you need to install, design, calibrate, cut, automate, and extend Mandala Studio.

### Quick Paths

- **New to Mandala Studio?** Start with [Installation and Operation](INSTALLATION.md) → [User Guide](USER_GUIDE.md) → [Presets](PRESETS.md).
- **Ready to cut on your laser?** Read [Cutting Checks and Laser Settings](MANUFACTURING.md) → [Calibration Guide](CALIBRATION_GUIDE.md) → [Export Formats](EXPORT_FORMATS.md).
- **Automating or integrating?** Jump to [Command Line](COMMAND_LINE.md), [API Guide](API_GUIDE.md), or [Recipe Format](RECIPE_FORMAT.md).
- **Contributing or adding a pattern?** See [Development](DEVELOPMENT.md) and [Generator Authoring Guide](GENERATOR_AUTHORING.md).

---

## 1. Start Here

| Page | What you find there |
|---|---|
| [Installation and Operation](INSTALLATION.md) | Docker, native setup, Linux service, LAN access, backup, updates, and environment variables |
| [User Guide](USER_GUIDE.md) | End-to-end walkthrough from your first design to the finished cut, with pictures |
| [Interface Reference](INTERFACE_REFERENCE.md) | Every button, field, view, and panel on every screen |

## 2. Design & Explore

| Page | What you find there |
|---|---|
| [Presets](PRESETS.md) | All 22 ready-made designs with pictures |
| [Pattern Gallery](PATTERN_GALLERY.md) | All 75 mathematical patterns with pictures, formulas, and key settings |
| [Parameter Dictionary](PARAMETER_DICTIONARY.md) | All 80 settings: meaning, limits, defaults, and which patterns use them |
| [Creative Tools](CREATIVE_TOOLS.md) | Surprise Me, Vary, Evolve, locks, and repeatable randomness |
| [Recreating a Design](UPLOAD_DESIGN.md) | Upload a photo, SVG, or DXF and rebuild it as an editable recipe |
| [Layers](LAYERS.md) | Multi-layer shadowboxes (1–12 sheets), alignment holes, and Exploded 3D |

## 3. Prepare & Cut

| Page | What you find there |
|---|---|
| [Cutting Checks and Laser Settings](MANUFACTURING.md) | Alerts, measurements, auto-bridging, kerf compensation, and laser profiles |
| [Calibration Guide](CALIBRATION_GUIDE.md) | Step-by-step kerf and 1:1 screen scale calibration |
| [Export Formats](EXPORT_FORMATS.md) | SVG, DXF, PNG, and All Layers ZIP contents and CAM import tips |

## 4. Automate & Connect

| Page | What you find there |
|---|---|
| [Command Line](COMMAND_LINE.md) | Validate, benchmark, and batch-export with `mandala-cli` |
| [API Guide](API_GUIDE.md) | Common workflows over HTTP with `curl` and Python examples |
| [API Reference](API_REFERENCE.md) | Complete reference for every endpoint, parameter, and response schema |
| [Recipe Format](RECIPE_FORMAT.md) | Portable `recipe.json` schema and deterministic rules |
| [AI Models](AI_MODELS.md) | Optional local or remote model servers (Ollama, vLLM, llama.cpp, LM Studio) and privacy details |

## 5. Architecture & Contributing

| Page | What you find there |
|---|---|
| [Development](DEVELOPMENT.md) | Codebase layout, dev servers, tests, and common changes |
| [Generator Authoring Guide](GENERATOR_AUTHORING.md) | How to write and register a new mathematical pattern |
| [Capability Matrix](CAPABILITY_MATRIX.md) | Technical summary table of all 75 constructions |
| [Architecture Decision Record](ADR.md) | Core design choices and trade-offs |
| [Benchmarks](BENCHMARKS.md) | Measured CPU performance and optional CUDA field comparison |
