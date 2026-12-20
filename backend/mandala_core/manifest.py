"""Engine manifest, versioning, precision budgets, and platform metadata."""

from __future__ import annotations

import platform
import sys
from typing import Any

import numpy as np
import shapely

ENGINE_NAME = "mandala-studio-core"
ENGINE_VERSION = "1.2.0"
SCHEMA_VERSION = "1.2.0"
PRNG_VERSION = "splitmix64-pcg32-v1"

# Precision & error budget (all physical geometry in millimeters)
ROUNDING_GRID_MM = 1e-4          # GEOS / Shapely precision grid (0.0001 mm)
HASH_QUANTIZATION_MM = 1e-3      # Canonical geometry hash quantization (0.001 mm)
DEFAULT_CHORD_ERROR_MM = 0.05    # Default adaptive curve sampling chord deviation
DRAFT_CHORD_ERROR_MM = 0.25      # Draft interactive preview chord deviation
MAX_SEGMENTS_PER_CURVE = 2048
MAX_TOTAL_SEGMENTS = 120_000
MAX_RECURSION_NODES = 4_000
MAX_JOB_TIME_SECONDS = 30.0
CUT_DENSITY_WINDOW_MM = 10.0     # 10 mm x 10 mm = 1 cm^2 documented window


def get_platform_manifest() -> dict[str, Any]:
    """Return deterministic engine configuration and runtime platform versions."""
    return {
        "engine_name": ENGINE_NAME,
        "engine_version": ENGINE_VERSION,
        "schema_version": SCHEMA_VERSION,
        "prng_version": PRNG_VERSION,
        "units": "mm",
        "rounding_grid_mm": ROUNDING_GRID_MM,
        "hash_quantization_mm": HASH_QUANTIZATION_MM,
        "default_chord_error_mm": DEFAULT_CHORD_ERROR_MM,
        "cut_density_window_mm": CUT_DENSITY_WINDOW_MM,
        "max_total_segments": MAX_TOTAL_SEGMENTS,
        "max_recursion_nodes": MAX_RECURSION_NODES,
        "python_version": sys.version.split()[0],
        "platform": platform.platform(),
        "machine": platform.machine(),
        "dependencies": {
            "numpy": np.__version__,
            "shapely": shapely.__version__,
            "geos": shapely.geos_version_string,
        },
    }


ENGINE_MANIFEST = get_platform_manifest()
