[Home](../README.md) › [Docs Hub](README.md) › **Architecture & Contributing**

# Performance Benchmarks (Measured)

- Platform: `Linux` (`x86_64`), Python `3.13`
- Methodology: 30 distinct rotation edits per fixture, warm stage cache, both draft and full refined validation.

| Fixture | Openings | Cold Refined (ms) | Draft p50 (ms) | Draft p95 (ms) | Refined p50 (ms) | Refined p95 (ms) | Peak Python RAM (MB) |
|---|---:|---:|---:|---:|---:|---:|---:|
| `stella` | 521 | 662.0 | 294.1 | 364.2 | 530.0 | 639.1 | 5.61 |
| `luna` | 601 | 1514.0 | 650.0 | 735.6 | 1511.4 | 1633.6 | 9.0 |
| `felce` | 265 | 399.3 | 226.5 | 237.9 | 427.2 | 454.6 | 3.43 |
| `compass_12` | 60 | 92.1 | 51.2 | 58.1 | 94.7 | 105.6 | 1.42 |

## Optional CUDA Field Benchmark (256x256 Interference Field)

```json
{
  "grid_size": 256,
  "cuda_status": {
    "available": false,
    "device_name": null,
    "driver_version": null,
    "active_in_auto": false,
    "fallback_reason": "CuPy/CUDA unavailable (ModuleNotFoundError); running authoritative CPU backend."
  },
  "cpu_cold_ms": 3.719,
  "cpu_p50_ms": 3.566,
  "cpu_p95_ms": 3.634,
  "gpu_verified": false,
  "gpu_recommended_for_auto": false,
  "note": "CUDA/CuPy not installed; GPU backend labeled unverified and Auto remains on CPU."
}
```


## CPU vs GPU (reference discrete NVIDIA GPU, CuPy)

Interference field harness (`mandala_core/gpu_backend.py`), results equal to 2e-15:

| Grid | CPU p50 (ms) | GPU p50 (ms) |
|---:|---:|---:|
| 256 | 3.55 | 0.38 |
| 512 | 13.9 | 0.49 |
| 1024 | 77.8 | 1.08 |
| 2048 | 312 | 5.06 |

The GPU is fast, but the engine hardly uses dense fields. Time for one full-tolerance design:

| Design | Total (ms) | Dense field (ms) |
|---|---:|---:|
| `stella` | 457 | 0 |
| `luna` | 1223 | 0 |
| `algo_interference_field` | 372 | 0.9 |
| `algo_reaction_diffusion` | 191 | 28.8 |

Nearly all the time is polygon geometry (GEOS) and cutting checks, which run on the CPU only.

Upload Design: scoring a candidate takes 2.3 ms on the CPU and 0.05 ms on the GPU (batches of 64), and rotating the sectors of a motif 556 ms against 1.6 ms. Drawing the candidates (5 to 540 ms each) dominates, so moving scoring and rotation to the GPU would save roughly one second of a 20 to 60 second search. CuPy is therefore not installed in the app.

---

← [Architecture Decision Record](ADR.md) · [Docs Hub](README.md)
