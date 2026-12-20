[Home](../README.md) › [Docs Hub](README.md) › **Architecture & Contributing**

# Architecture Decision Record — Mandala Studio

**On this page:** [Status](#status) · [Context](#context) · [Key Architectural Decisions](#key-architectural-decisions) · [Consequences](#consequences)

## Status
Accepted (v1.0.0)

## Context
Mandala Studio is a self-hosted, offline-capable, deterministic mathematical design application for creating original mandalas, decorative panels, and layered laser-cut artwork. The same recipe, seed, and engine version must produce identical canonical cut geometry offline without requiring a GPU, cloud service, or AI model.

## Key Architectural Decisions

### 1. Stack Selection
- **Headless Geometry Core (`backend/mandala_core`)**: Pure Python 3.11+ with NumPy, Shapely (GEOS), SciPy, ezdxf, Pillow, and CairoSVG. Zero UI, HTTP, or AI dependencies so it can be imported directly by tests, CLI, worker processes, and API.
- **API & Orchestration (`backend/mandala_api`)**: FastAPI with Pydantic v2 models, SQLite for local project/history/preset/calibration persistence, bounded async job runner with SSE progress streaming and revision-based cancellation.
- **Frontend Studio (`frontend/`)**: React 18 + TypeScript + Vite + Tailwind CSS + Three.js (for Exploded 3D layer preview). Uses high-DPI HTML5 2D Canvas for pan/zoom/overlay rendering at 60 fps and SVG/Canvas hybrid display with camera state preserved across edits.
- **Packaging**: Single-command CPU-only `docker compose up --build` binding to `127.0.0.1:8000` by default, plus native `uv` + `pnpm`/`npm` commands and an optional `docker-compose.gpu.yml` profile.

### 2. Three-Representation Geometry Pipeline
1. **Construction Primitives & Transforms**: Analytic circles, arcs, line segments, and sampled curves in double precision (mm), organized in an editable construction tree.
2. **Planar Retained Material Region**: Authoritative 2D planar solid (Shapely `Polygon` / `MultiPolygon` with holes) produced via a single explicit-precision GEOS Boolean pipeline (`precision_grid = 1e-4 mm`). Optional `pyclipper` adapter is isolated for benchmarking and never mixed mid-pipeline.
3. **Validated Machine Contours**: Canonicalized, winding-normalized (CCW exteriors, CW holes, or SVG/DXF standard per exporter), quantized, and SHA-256 hashed cut paths with inner contours ordered before exterior contours.

### 3. Single Source of Truth Parameter Registry
One versioned registry (`mandala_core/registry.py`) defines **exactly 80 first-class design parameters** across 10 families (`7, 7, 9, 12, 8, 8, 7, 6, 10, 6`). Supplemental settings (12 multilayer parameters, view settings, backend choices, export options, algorithm-specific coefficients) are explicitly separated and documented outside the 80-parameter contract.

### 4. Determinism & Canonical Hashing
- **PRNG**: Explicit 64-bit SplitMix64 / PCG32 implementation in pure Python/NumPy with published test vectors.
- **Sub-seeds**: Derived via `SHA-256(f"{seed}:{prng_version}:{semantic_scope}")` so modifying one region never reshuffles unrelated regions.
- **Canonical Geometry Hash**: Contours sorted by nesting depth and lexicographic `(min_x, min_y, area, perimeter)` keys, ring start vertex rotated to canonical minimum point, quantized to `1e-3 mm` for canonical hash comparison, hashed with SHA-256.

### 5. CPU Authority & Optional CUDA Acceleration
- CPU is complete, fast, and authoritative for all Boolean topology, manufacturing validation, and canonical exports.
- Optional CUDA (`CuPy`) is isolated in `mandala_core/gpu_backend.py` for dense analytic field evaluation and batch parametric sampling only, with automatic CPU parity checking, graceful fallback on any error/OOM/timeout, and `Auto` defaulting to CPU unless a measured ≥20% median speedup with parity is verified on the local device.

### 6. Optional AI Interface
- Disabled by default (`MANDALA_AI_ENABLED=false`).
- Supports local Ollama, OpenAI-compatible local endpoints (vLLM, llama.cpp, LM Studio, SGLang), and a deterministic Mock adapter.
- Servers are found by asking every listening port of the local computer and the hosts named by the user. API keys are never sent while searching, because a key belongs to one server.
- See [AI Models](AI_MODELS.md).
- AI outputs only strict, size-limited JSON operation proposals validated outside the model against the 80-parameter registry, parameter locks, 5-shape constraint, and complexity limits.

### 7. Size of New and Recreated Designs
- Presets keep one stored size, so their hashes never change. The browser enlarges them to the laser bed when they are opened.
- Uploads are sized on the server, because the panel shape is only known after the file was read, and ribs, bridges, and minimum widths are fitted for the final size.
- A picture gets the largest size that fits the bed. A drawing with a real size keeps it when it fits. A width entered by the user always wins.

## Consequences
- Every design can be rendered, validated, and exported via CLI or API without a browser or GPU.
- Frontend and backend share exact parameter metadata from `GET /api/capabilities`, preventing drift.
- Reference scripts in `references/` remain untouched; all presets are rebuilt parametrically.

---

← [Capability Matrix](CAPABILITY_MATRIX.md) · [Docs Hub](README.md) · [Benchmarks](BENCHMARKS.md) →
