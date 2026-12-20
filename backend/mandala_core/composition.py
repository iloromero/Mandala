"""Editable construction tree with local coordinates, anchors, masks, operations, and cycle detection."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Literal

import shapely
from shapely.affinity import rotate, scale, translate

NodeOp = Literal[
    "envelope",
    "frame",
    "core",
    "pattern_region",
    "infill",
    "bridges",
    "finish",
    "repeat",
    "rotate",
    "mirror",
    "translate",
    "scale",
    "subdivide",
    "union",
    "subtract",
    "intersect",
    "trim",
    "offset",
    "inlay",
    "alternate",
]

VALID_NODE_OPS: set[str] = {
    "envelope", "frame", "core", "pattern_region", "infill", "bridges", "finish",
    "repeat", "rotate", "mirror", "translate", "scale", "subdivide",
    "union", "subtract", "intersect", "trim", "offset", "inlay", "alternate",
}


class CompositionTreeError(ValueError):
    """Raised when a construction tree has cycles or invalid node operations."""


def default_construction_tree(primary_id: str, secondary_id: str = "none") -> list[dict[str, Any]]:
    """Return the standard editable construction tree for a recipe."""
    nodes: list[dict[str, Any]] = [
        {"id": "node_envelope", "name": "Outer Envelope", "op": "envelope", "visible": True, "locked": True, "params": {}},
        {"id": "node_frame", "name": "Structural Frame", "op": "frame", "visible": True, "locked": False, "params": {}},
        {
            "id": "node_primary",
            "name": f"Primary: {primary_id}",
            "op": "pattern_region",
            "visible": True,
            "locked": False,
            "params": {"construction": primary_id, "scale": 1.0, "rotation_deg": 0.0, "blend": "union"},
        },
    ]
    if secondary_id and secondary_id != "none":
        nodes.append(
            {
                "id": "node_secondary",
                "name": f"Secondary: {secondary_id}",
                "op": "inlay",
                "visible": True,
                "locked": False,
                "params": {"construction": secondary_id, "scale": 0.52, "rotation_deg": 22.5, "blend": "union"},
            }
        )
    nodes.extend(
        [
            {"id": "node_bridges", "name": "Structural Bridges", "op": "bridges", "visible": True, "locked": False, "params": {}},
            {"id": "node_finish", "name": "Junction Fillet & Validation", "op": "finish", "visible": True, "locked": False, "params": {}},
        ]
    )
    return nodes


def validate_construction_tree(nodes: list[dict[str, Any]]) -> None:
    """Reject unknown operations, duplicate IDs, and parent reference cycles."""
    seen: set[str] = set()
    parent_map: dict[str, str | None] = {}
    for idx, node in enumerate(nodes):
        nid = str(node.get("id", f"node_{idx}"))
        if nid in seen:
            raise CompositionTreeError(f"Duplicate construction node id '{nid}'. Rename or remove duplicate.")
        seen.add(nid)
        op = node.get("op")
        if op not in VALID_NODE_OPS:
            raise CompositionTreeError(f"Unsupported construction operation '{op}' on node '{nid}'.")
        parent_map[nid] = node.get("parent_id")

    # Cycle detection via DFS
    for start in seen:
        visited: set[str] = set()
        curr: str | None = start
        while curr is not None:
            if curr in visited:
                raise CompositionTreeError(f"Cycle detected in construction tree involving node '{curr}'. Remove circular parent reference.")
            visited.add(curr)
            curr = parent_map.get(curr)


def apply_node_transform(geom: Any, op: str, params: dict[str, Any]) -> Any:
    """Apply a local coordinate transform operation to a Shapely geometry."""
    if geom is None or geom.is_empty:
        return geom
    if op == "rotate":
        return rotate(geom, float(params.get("angle_deg", 0.0)), origin=(0.0, 0.0))
    if op == "translate":
        return translate(geom, xoff=float(params.get("dx_mm", 0.0)), yoff=float(params.get("dy_mm", 0.0)))
    if op == "scale":
        s = max(0.05, min(5.0, float(params.get("factor", 1.0))))
        return scale(geom, xfact=s, yfact=s, origin=(0.0, 0.0))
    if op == "mirror":
        axis = params.get("axis", "x")
        return scale(geom, xfact=-1.0 if axis == "y" else 1.0, yfact=-1.0 if axis == "x" else 1.0, origin=(0.0, 0.0))
    if op == "offset":
        d = max(-10.0, min(10.0, float(params.get("distance_mm", 0.0))))
        return geom.buffer(d, join_style="round", quad_segs=8)
    if op == "repeat":
        n = max(1, min(36, int(params.get("count", 4))))
        return shapely.union_all([rotate(geom, i * 360.0 / n, origin=(0.0, 0.0)) for i in range(n)])
    return geom
