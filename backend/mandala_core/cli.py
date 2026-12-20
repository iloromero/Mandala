"""Headless CLI for Mandala Studio: render, validate, export, presets, benchmark, migrate."""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

import numpy as np

from mandala_core.exporters import PngSizeError, export_bounds, export_dxf, export_png, export_svg, export_zip_bundle
from mandala_core.gpu_backend import benchmark_field_backends
from mandala_core.multilayer import build_multilayer_stack
from mandala_core.pipeline import clear_pipeline_cache, run_pipeline
from mandala_core.presets import get_preset_recipe, list_presets
from mandala_core.recipe import DesignRecipe


def _load_recipe(recipe_path: str | None, preset_id: str | None) -> DesignRecipe:
    if recipe_path:
        data = json.loads(Path(recipe_path).read_text(encoding="utf-8"))
        return DesignRecipe.from_dict(data, migrate=True)
    return get_preset_recipe(preset_id or "stella")


def main(argv: list[str] | None = None) -> int:
    try:
        return _run(argv)
    except PngSizeError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2


def _run(argv: list[str] | None) -> int:
    parser = argparse.ArgumentParser(prog="mandala-cli", description="Mandala Studio headless geometry CLI")
    sub = parser.add_subparsers(dest="command", required=True)

    p_presets = sub.add_parser("presets", help="List available curated and algorithm presets")
    p_presets.add_argument("--json", action="store_true", dest="as_json")

    p_val = sub.add_parser("validate", help="Validate a recipe or preset and print report")
    p_val.add_argument("--recipe", type=str, default=None)
    p_val.add_argument("--preset", type=str, default="stella")

    p_exp = sub.add_parser("export", help="Export SVG, DXF, PNG, or ZIP without a browser")
    p_exp.add_argument("--recipe", type=str, default=None)
    p_exp.add_argument("--preset", type=str, default="stella")
    p_exp.add_argument("--format", choices=["svg", "dxf", "png", "zip"], default="svg")
    p_exp.add_argument("--out", type=str, required=True)
    p_exp.add_argument("--dpi", type=int, default=300)
    p_exp.add_argument("--dxf-profile", choices=["modern", "compatibility"], default="modern")

    p_bench = sub.add_parser("benchmark", help="Run CPU pipeline and optional CUDA benchmarks")
    p_bench.add_argument("--preset", type=str, default="stella")
    p_bench.add_argument("--edits", type=int, default=30)

    args = parser.parse_args(argv)

    if args.command == "presets":
        items = list_presets(include_algorithm_presets=False)
        if args.as_json:
            print(json.dumps(items, indent=2))
        else:
            for item in items:
                print(f"{item['id']:26s} [{item['shape']:9s}] {item['name']}")
        return 0

    if args.command == "validate":
        recipe = _load_recipe(args.recipe, args.preset)
        res = run_pipeline(recipe, draft=False)
        print(
            json.dumps(
                {
                    "recipe_hash": res.recipe_hash,
                    "geometry_hash": res.geometry_hash,
                    "compute_time_ms": round(res.compute_time_ms, 2),
                    "validation": res.validation.to_dict(),
                },
                indent=2,
            )
        )
        return 0 if res.validation.export_allowed else 2

    if args.command == "export":
        recipe = _load_recipe(args.recipe, args.preset)
        out_path = Path(args.out)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        show_weave = recipe.export_profile.get("contour_lines") is True
        stack = None
        if args.format == "zip" or recipe.multilayer["layer_count"] > 1:
            stack = build_multilayer_stack(recipe, draft=False)
            if not stack.stack_valid:
                print("ERROR: Export blocked by hard manufacturing violations in the stack.", file=sys.stderr)
                return 2
        if args.format == "zip":
            assert stack is not None
            layers_data = [
                {"contours": l.contours, "registration_holes": l.registration_holes, "color": l.color,
                 "weave_lines": l.weave_lines if show_weave else []}
                for l in stack.layers
            ]
            data = export_zip_bundle(
                project_slug=recipe.preset_id or "mandala",
                recipe_dict=recipe.to_dict(),
                layers_data=layers_data,
                bounds_mm=stack.envelope_bounds_mm,
                validation_summary=stack.to_dict(),
                dxf_profile=args.dxf_profile,
                png_dpi=args.dpi,
            )
            out_path.write_bytes(data)
        else:
            if stack is not None:
                sheet = stack.layers[0]
                bounds = export_bounds(stack.envelope_bounds_mm, [c for layer in stack.layers for c in layer.contours], 0.2)
                holes = sheet.registration_holes
            else:
                sheet = run_pipeline(recipe, draft=False)
                bounds = sheet.envelope.bounding_box_mm
                holes = None
            if not sheet.validation.export_allowed:
                print("ERROR: Export blocked by hard manufacturing violations.", file=sys.stderr)
                return 2
            weave = sheet.weave_lines if show_weave else []
            if args.format == "svg":
                out_path.write_text(export_svg(sheet.contours, bounds, weave_lines=weave), encoding="utf-8")
            elif args.format == "dxf":
                out_path.write_bytes(export_dxf(sheet.contours, profile=args.dxf_profile,
                                                registration_holes=holes, weave_lines=weave))
            elif args.format == "png":
                out_path.write_bytes(export_png(sheet.contours, bounds, dpi=args.dpi,
                                                mode="contour" if show_weave else "material", weave_lines=weave))
        print(f"Wrote {out_path} ({out_path.stat().st_size} bytes)")
        return 0

    if args.command == "benchmark":
        recipe = _load_recipe(None, args.preset)
        clear_pipeline_cache()
        t0 = time.perf_counter()
        cold = run_pipeline(recipe, draft=False, use_cache=True)
        cold_ms = (time.perf_counter() - t0) * 1000.0

        draft_times = []
        refined_times = []
        for i in range(args.edits):
            r = recipe.clone()
            r.parameters["global.rotation_deg"] = float((i * 7) % 360)
            td0 = time.perf_counter()
            run_pipeline(r, draft=True, use_cache=True)
            draft_times.append((time.perf_counter() - td0) * 1000.0)
            tr0 = time.perf_counter()
            run_pipeline(r, draft=False, use_cache=True)
            refined_times.append((time.perf_counter() - tr0) * 1000.0)

        report = {
            "preset": args.preset,
            "openings": cold.validation.opening_count,
            "cold_ms": round(cold_ms, 2),
            "draft_p50_ms": round(float(np.median(draft_times)), 2),
            "draft_p95_ms": round(float(np.percentile(draft_times, 95)), 2),
            "refined_p50_ms": round(float(np.median(refined_times)), 2),
            "refined_p95_ms": round(float(np.percentile(refined_times, 95)), 2),
            "gpu_field_benchmark": benchmark_field_backends(grid_size=256, runs=5),
        }
        print(json.dumps(report, indent=2))
        return 0

    return 1


if __name__ == "__main__":
    raise SystemExit(main())
