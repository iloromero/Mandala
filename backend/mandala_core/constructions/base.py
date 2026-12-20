"""Base classes and plugin registry for Mandala Studio mathematical constructions."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable, Literal

import shapely
from shapely.geometry import Polygon

from mandala_core.prng import DeterministicRNG

ConstructionRole = Literal["primary_layout", "motif", "inlay", "border", "infill", "recursive_child"]


@dataclass
class ConstructionContext:
    """Inputs passed to every mathematical construction generator."""

    radius_mm: float
    inner_bounds: tuple[float, float, float, float]
    inner_polygon: Polygon
    params: dict[str, Any]
    rng: DeterministicRNG
    chord_error_mm: float = 0.05
    draft: bool = False
    coefficients: dict[str, Any] = field(default_factory=dict)
    effective_depth: int = 0
    skipped_branches: int = 0
    node_count: int = 0
    max_nodes: int = 4000


@dataclass
class ConstructionOutput:
    """Result from a mathematical construction generator."""

    solid: Any  # Shapely Polygon / MultiPolygon of material ribs
    construction_lines: list[list[tuple[float, float]]] = field(default_factory=list)
    # Where a band passes over another: its edges across the crossing. Drawn, never cut.
    weave_lines: list[list[tuple[float, float]]] = field(default_factory=list)
    effective_depth: int = 0
    skipped_branches: int = 0
    notes: list[str] = field(default_factory=list)


GeneratorFn = Callable[[ConstructionContext], ConstructionOutput]


@dataclass(frozen=True)
class ConstructionSpec:
    """Metadata and callable for a registered mathematical construction."""

    id: str
    name: str
    group: str  # "foundation" | "circle_systems" | "parametric_curves" | "spiral_botanical" | "recursive_paths" | "tilings" | "ornament" | "non_euclidean_fields"
    tier: Literal["foundation", "extended"]
    equation_ref: str
    expected_symmetry: str
    roles: tuple[ConstructionRole, ...]
    complexity_weight: float
    stopping_rule: str
    generator: GeneratorFn
    variants: tuple[str, ...] = ()
    default_preset_overrides: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "name": self.name,
            "group": self.group,
            "tier": self.tier,
            "equation_ref": self.equation_ref,
            "expected_symmetry": self.expected_symmetry,
            "roles": list(self.roles),
            "complexity_weight": self.complexity_weight,
            "stopping_rule": self.stopping_rule,
            "variants": list(self.variants),
            "implemented": True,
        }


CONSTRUCTION_REGISTRY: dict[str, ConstructionSpec] = {}


def register_construction(spec: ConstructionSpec) -> ConstructionSpec:
    CONSTRUCTION_REGISTRY[spec.id] = spec
    return spec


def orientation_turn(params: dict[str, Any], angle_deg: float, index: int, lobes: int = 1) -> float:
    """Degrees to turn a placed motif around its own centre. `angle_deg` is the direction it points in from the middle.

    A motif with several equal lobes looks the same after a quarter or half turn, so it turns by part of a lobe instead.
    """
    orientation = params.get("motif.orientation", "radial")
    if lobes > 1 and orientation in ("tangential", "alternating", "follow_curve"):
        half = 180.0 / lobes
        return {"tangential": half, "alternating": half if index % 2 else 0.0, "follow_curve": half / 2.0}[orientation]
    if orientation == "tangential":
        return 90.0
    if orientation == "upright":
        return 90.0 - angle_deg
    if orientation == "alternating":
        return 180.0 if index % 2 else 0.0
    if orientation == "follow_curve":
        return 45.0  # leans like the arm of a spiral
    return 0.0


def safe_union(parts: list[Any]) -> Any:
    """Deterministically union a list of non-empty Shapely geometries."""
    valid = [p for p in parts if p is not None and not p.is_empty]
    if not valid:
        return Polygon()
    res = shapely.union_all(valid)
    if not res.is_valid:
        res = shapely.make_valid(res)
    return res
