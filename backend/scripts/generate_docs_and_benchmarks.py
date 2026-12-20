"""Renew the reference pages, the sample exports, and the benchmarks. The benchmarks depend on this computer."""

from __future__ import annotations

import json
import platform
import time
import tracemalloc
from pathlib import Path

import numpy as np
from generate_reference_docs import main as generate_docs

from mandala_core.exporters import audit_dxf_bytes, export_dxf, export_png, export_svg, export_zip_bundle
from mandala_core.gpu_backend import benchmark_field_backends
from mandala_core.multilayer import build_multilayer_stack
from mandala_core.pipeline import clear_pipeline_cache, run_pipeline
from mandala_core.presets import get_preset_recipe

ROOT = Path(__file__).resolve().parent.parent.parent


def generate_samples() -> None:
    samples = ROOT / "samples"
    samples.mkdir(parents=True, exist_ok=True)
    for pid in (
        "stella",
        "luna",
        "felce",
        "compass_12",
        "rect_botanical_2to1",
        "hex_honeycomb_snowflake",
        "oct_star_lattice",
    ):
        rec = get_preset_recipe(pid)
        res = run_pipeline(rec, draft=False)
        (samples / f"{pid}-recipe.json").write_text(json.dumps(rec.to_dict(), indent=2), encoding="utf-8")
        (samples / f"{pid}.svg").write_text(export_svg(res.contours, res.envelope.bounding_box_mm), encoding="utf-8")
        dxf_bytes = export_dxf(res.contours, profile="modern")
        audit = audit_dxf_bytes(dxf_bytes)
        assert audit["valid"], f"DXF audit failed for {pid}"
        (samples / f"{pid}.dxf").write_bytes(dxf_bytes)
        if pid in ("stella", "luna", "felce"):
            (samples / f"{pid}-preview.png").write_bytes(
                export_png(res.contours, res.envelope.bounding_box_mm, mode="material", dpi=150, background="#f5f0e6")
            )

    rec7 = get_preset_recipe("stella_7_layer")
    stack7 = build_multilayer_stack(rec7, draft=False)
    zip7 = export_zip_bundle(
        "stella-7-layer",
        rec7.to_dict(),
        [{"contours": l.contours, "registration_holes": l.registration_holes, "color": l.color} for l in stack7.layers],
        stack7.envelope_bounds_mm,
        stack7.to_dict(),
        png_dpi=100,
    )
    (samples / "stella-7-layer-bundle.zip").write_bytes(zip7)


def run_benchmarks() -> None:
    bench_rows = []
    for pid in ("stella", "luna", "felce", "compass_12"):
        rec = get_preset_recipe(pid)
        clear_pipeline_cache()
        tracemalloc.start()
        t0 = time.perf_counter()
        cold = run_pipeline(rec, draft=False, use_cache=True)
        cold_ms = (time.perf_counter() - t0) * 1000.0
        draft_t, ref_t = [], []
        for i in range(30):
            r2 = rec.clone()
            r2.parameters["global.rotation_deg"] = float((i * 11) % 360)
            td = time.perf_counter()
            run_pipeline(r2, draft=True, use_cache=True)
            draft_t.append((time.perf_counter() - td) * 1000.0)
            tr = time.perf_counter()
            run_pipeline(r2, draft=False, use_cache=True)
            ref_t.append((time.perf_counter() - tr) * 1000.0)
        _, peak_bytes = tracemalloc.get_traced_memory()
        tracemalloc.stop()
        bench_rows.append(
            {
                "preset": pid,
                "openings": cold.validation.opening_count,
                "cold_ms": round(cold_ms, 1),
                "draft_p50_ms": round(float(np.median(draft_t)), 1),
                "draft_p95_ms": round(float(np.percentile(draft_t, 95)), 1),
                "refined_p50_ms": round(float(np.median(ref_t)), 1),
                "refined_p95_ms": round(float(np.percentile(ref_t, 95)), 1),
                "peak_py_mb": round(peak_bytes / (1024 * 1024), 2),
            }
        )

    gpu_bench = benchmark_field_backends(grid_size=256, runs=5)
    blines = [
        "# Performance Benchmarks (Measured)\n",
        f"- Platform: `{platform.system()}` (`{platform.machine()}`), Python `{platform.python_version_tuple()[0]}.{platform.python_version_tuple()[1]}`",
        "- Methodology: 30 distinct rotation edits per fixture, warm stage cache, both draft and full refined validation.\n",
        "| Fixture | Openings | Cold Refined (ms) | Draft p50 (ms) | Draft p95 (ms) | Refined p50 (ms) | Refined p95 (ms) | Peak Python RAM (MB) |",
        "|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for b in bench_rows:
        blines.append(
            f"| `{b['preset']}` | {b['openings']} | {b['cold_ms']} | {b['draft_p50_ms']} | "
            f"{b['draft_p95_ms']} | {b['refined_p50_ms']} | {b['refined_p95_ms']} | {b['peak_py_mb']} |"
        )
    blines.append("\n## Optional CUDA Field Benchmark (256x256 Interference Field)\n")
    blines.append("```json\n" + json.dumps(gpu_bench, indent=2) + "\n```\n")
    page = ROOT / "docs" / "BENCHMARKS.md"
    _, heading, by_hand = page.read_text(encoding="utf-8").partition("## CPU vs GPU")  # measured once, not by this script
    page.write_text("\n".join(blines) + "\n\n" + heading + by_hand, encoding="utf-8")
    print("BENCHMARKS:", json.dumps(bench_rows, indent=2))
    print("GPU:", json.dumps(gpu_bench, indent=2))


if __name__ == "__main__":
    generate_docs()
    generate_samples()
    run_benchmarks()
    print("ALL DOCS, SAMPLES, AND BENCHMARKS GENERATED SUCCESSFULLY.")
