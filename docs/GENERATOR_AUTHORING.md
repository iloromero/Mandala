[Home](../README.md) › [Docs Hub](README.md) › **Architecture & Contributing**

# Generator Authoring Guide

**On this page:** [1. Implement a Generator Function](#1-implement-a-generator-function) · [2. Register the `ConstructionSpec`](#2-register-the-constructionspec) · [3. Verification Requirements](#3-verification-requirements)

How to add a pattern. The structure of the program is described in [Development](DEVELOPMENT.md).

Every mathematical construction in Mandala Studio is a self-contained deterministic plugin registered in `mandala_core.constructions`.

## 1. Implement a Generator Function
Create a function accepting `ConstructionContext` and returning `ConstructionOutput`:

```python
from mandala_core.constructions.base import (
    ConstructionContext,
    ConstructionOutput,
    ConstructionSpec,
    register_construction,
    safe_union,
)
from mandala_core.primitives import stroke_polyline

def gen_my_rosette(ctx: ConstructionContext) -> ConstructionOutput:
    # 1. Read normalized parameters from ctx.params (always in mm / degrees)
    R = ctx.radius_mm * 0.94
    w = float(ctx.params.get("layout.ring_material_width_mm", 3.0))
    order = max(3, min(36, int(ctx.params.get("symmetry.order", 8))))

    # 2. Use ctx.rng exclusively for any stochastic behavior (never Python random or time)
    # 3. Respect ctx.draft to keep interactive previews fast
    parts = []
    # ... construct Shapely Polygons via stroke_polyline / ring_band ...

    return ConstructionOutput(
        solid=safe_union(parts),
        construction_lines=[],
        effective_depth=1,
        skipped_branches=0,
    )
```

## 2. Register the `ConstructionSpec`
Add the ID to `EXTENDED_CONSTRUCTIONS` in `mandala_core/registry.py` and call `register_construction`:

```python
register_construction(
    ConstructionSpec(
        id="my_rosette",
        name="My Mathematical Rosette",
        group="ornament",
        tier="extended",
        equation_ref="Document exact equation or algorithm reference here.",
        expected_symmetry="Dihedral D_n",
        roles=("primary_layout", "motif"),
        complexity_weight=1.1,
        stopping_rule="Symmetry order & radial extent",
        generator=gen_my_rosette,
        variants=("default",),
    )
)
```

## 3. Verification Requirements
Every new construction must pass:
1. Determinism test (identical SHA-256 canonical geometry hash across runs and processes).
2. Zero-depth and extreme-parameter safety (finite output, no uncaught exceptions).
3. Non-empty valid Shapely geometry bounded within `ctx.radius_mm` and compatible with single-piece framing.
4. Auto-generated `algo_<id>` preset renders cleanly via `mandala-cli validate --preset algo_<id>`.
5. Its picture and description are in the [Pattern Gallery](PATTERN_GALLERY.md), after running `scripts/generate_reference_docs.py`.

Draw ribs with `stroke_polyline` and `ring_band`. Ring layout, curve tension, and corner rounding then work for the new pattern without extra code.

---

← [Development](DEVELOPMENT.md) · [Docs Hub](README.md) · [Capability Matrix](CAPABILITY_MATRIX.md) →
