"""Optional isolated CUDA acceleration backend (CuPy) with CPU parity checks and benchmark harness.

CPU is always complete, authoritative, and default for topology, manufacturing, and export.
CUDA is only used for dense analytic field evaluation when:
1. CuPy & a CUDA device are detected,
2. Output passes numerical parity against CPU within tolerance,
3. Measured median latency reduction is >= 20% over CPU with no tail regression.
Otherwise Auto stays on CPU without losing work.
"""

from __future__ import annotations

import time
from typing import Any

import numpy as np


def detect_cuda_status() -> dict[str, Any]:
    """Independently detect server-side CUDA availability via optional CuPy."""
    try:
        import cupy as cp  # type: ignore

        count = cp.cuda.runtime.getDeviceCount()
        if count <= 0:
            return {
                "available": False,
                "device_name": None,
                "driver_version": None,
                "active_in_auto": False,
                "fallback_reason": "No CUDA devices detected.",
            }
        props = cp.cuda.runtime.getDeviceProperties(0)
        name = props["name"].decode("utf-8") if isinstance(props["name"], bytes) else str(props["name"])
        return {
            "available": True,
            "device_name": name,
            "device_count": count,
            "memory_mb": round(props["totalGlobalMem"] / (1024 * 1024), 1),
            "active_in_auto": False,  # Requires measured benchmark >= 20% speedup
            "fallback_reason": "Auto defaults to CPU until local benchmark verifies >=20% speedup with parity.",
        }
    except Exception as exc:
        return {
            "available": False,
            "device_name": None,
            "driver_version": None,
            "active_in_auto": False,
            "fallback_reason": f"CuPy/CUDA unavailable ({type(exc).__name__}); running authoritative CPU backend.",
        }


def evaluate_interference_field_cpu(grid_size: int = 512, waves: int = 8, freq: float = 0.08) -> np.ndarray:
    """Reference CPU dense analytic wave interference field evaluation."""
    coords = np.linspace(-150.0, 150.0, grid_size, dtype=np.float64)
    xx, yy = np.meshgrid(coords, coords)
    field = np.zeros_like(xx)
    for k in range(waves):
        ang = k * np.pi / waves
        field += np.cos(freq * (xx * np.cos(ang) + yy * np.sin(ang)))
    return field / waves


def evaluate_interference_field_gpu(
    grid_size: int = 512,
    waves: int = 8,
    freq: float = 0.08,
    simulate_fault: bool = False,
) -> tuple[np.ndarray, str, str | None]:
    """Evaluate dense interference field on CUDA if available, with safe CPU fallback."""
    if simulate_fault:
        return (
            evaluate_interference_field_cpu(grid_size, waves, freq),
            "cpu",
            "Simulated GPU fault triggered safe fallback to CPU.",
        )
    try:
        import cupy as cp  # type: ignore

        coords = cp.linspace(-150.0, 150.0, grid_size, dtype=cp.float64)
        xx, yy = cp.meshgrid(coords, coords)
        field = cp.zeros_like(xx)
        for k in range(waves):
            ang = k * np.pi / waves
            field += cp.cos(freq * (xx * np.cos(ang) + yy * np.sin(ang)))
        field /= waves
        cp.cuda.Stream.null.synchronize()
        host_arr = cp.asnumpy(field)
        return host_arr, "cuda", None
    except Exception as exc:
        return (
            evaluate_interference_field_cpu(grid_size, waves, freq),
            "cpu",
            f"CUDA fallback to CPU: {type(exc).__name__}: {exc}",
        )


def benchmark_field_backends(grid_size: int = 512, runs: int = 7) -> dict[str, Any]:
    """Benchmark warm/cold CPU vs optional CUDA including host/device transfers and parity check."""
    status = detect_cuda_status()

    # CPU cold + warm runs
    t0 = time.perf_counter()
    cpu_ref = evaluate_interference_field_cpu(grid_size=grid_size)
    cpu_cold_ms = (time.perf_counter() - t0) * 1000.0

    cpu_times: list[float] = []
    for _ in range(runs):
        ts = time.perf_counter()
        evaluate_interference_field_cpu(grid_size=grid_size)
        cpu_times.append((time.perf_counter() - ts) * 1000.0)

    result: dict[str, Any] = {
        "grid_size": grid_size,
        "cuda_status": status,
        "cpu_cold_ms": round(cpu_cold_ms, 3),
        "cpu_p50_ms": round(float(np.median(cpu_times)), 3),
        "cpu_p95_ms": round(float(np.percentile(cpu_times, 95)), 3),
        "gpu_verified": False,
        "gpu_recommended_for_auto": False,
    }

    if not status["available"]:
        result["note"] = "CUDA/CuPy not installed; GPU backend labeled unverified and Auto remains on CPU."
        return result

    t0 = time.perf_counter()
    gpu_arr, used, err = evaluate_interference_field_gpu(grid_size=grid_size)
    gpu_cold_ms = (time.perf_counter() - t0) * 1000.0
    if used != "cuda":
        result["gpu_error"] = err
        return result

    max_abs_err = float(np.max(np.abs(cpu_ref - gpu_arr)))
    parity_ok = max_abs_err < 1e-10

    gpu_times: list[float] = []
    for _ in range(runs):
        ts = time.perf_counter()
        evaluate_interference_field_gpu(grid_size=grid_size)
        gpu_times.append((time.perf_counter() - ts) * 1000.0)

    gpu_p50 = float(np.median(gpu_times))
    gpu_p95 = float(np.percentile(gpu_times, 95))
    speedup_pct = ((result["cpu_p50_ms"] - gpu_p50) / max(result["cpu_p50_ms"], 1e-6)) * 100.0
    recommended = parity_ok and speedup_pct >= 20.0 and gpu_p95 <= result["cpu_p95_ms"] * 1.05

    result.update(
        {
            "gpu_cold_ms": round(gpu_cold_ms, 3),
            "gpu_p50_ms": round(gpu_p50, 3),
            "gpu_p95_ms": round(gpu_p95, 3),
            "max_abs_parity_error": max_abs_err,
            "parity_ok": parity_ok,
            "median_speedup_pct": round(speedup_pct, 2),
            "gpu_verified": parity_ok,
            "gpu_recommended_for_auto": recommended,
        }
    )
    return result
