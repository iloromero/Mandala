"""Construction plugin registry loader for Foundation (18) and Extended mathematical families."""

from __future__ import annotations

from typing import Any

from mandala_core.constructions.base import (
    CONSTRUCTION_REGISTRY,
    ConstructionContext,
    ConstructionOutput,
    ConstructionSpec,
    register_construction,
)
from mandala_core.constructions.foundation import register_foundation_constructions
from mandala_core.constructions.uploaded import register_uploaded_motif

_INITIALIZED = False


def ensure_constructions_loaded() -> None:
    global _INITIALIZED
    if _INITIALIZED:
        return
    register_foundation_constructions()
    register_uploaded_motif()
    # Load extended construction modules when available
    for mod_name, fn_name in (
        ("mandala_core.constructions.extended_circles", "register_extended_circles"),
        ("mandala_core.constructions.extended_curves", "register_extended_curves"),
        ("mandala_core.constructions.extended_spirals", "register_extended_spirals"),
        ("mandala_core.constructions.extended_paths", "register_extended_paths"),
        ("mandala_core.constructions.extended_tilings", "register_extended_tilings"),
        ("mandala_core.constructions.extended_ornament", "register_extended_ornament"),
        ("mandala_core.constructions.extended_fields", "register_extended_fields"),
    ):
        try:
            mod = __import__(mod_name, fromlist=[fn_name])
            getattr(mod, fn_name)()
        except ImportError:
            pass
    _INITIALIZED = True


def get_construction(construction_id: str) -> ConstructionSpec | None:
    ensure_constructions_loaded()
    return CONSTRUCTION_REGISTRY.get(construction_id)


def list_constructions(include_uploaded: bool = False) -> list[dict[str, Any]]:
    """List the mathematical constructions; optionally also the one that repeats an uploaded motif."""
    ensure_constructions_loaded()
    return [spec.to_dict() for spec in CONSTRUCTION_REGISTRY.values() if include_uploaded or spec.group != "uploaded"]


__all__ = [
    "CONSTRUCTION_REGISTRY",
    "ConstructionContext",
    "ConstructionOutput",
    "ConstructionSpec",
    "ensure_constructions_loaded",
    "get_construction",
    "list_constructions",
    "register_construction",
]
