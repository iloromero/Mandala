"""Bridges for uploaded motifs, spread evenly around the centre.

A drawing on paper has loose parts: dots, swirls, rings inside rings. Cut from a sheet they would fall out. Parts that
are copies of each other get the same bridge at the same place, and rings are held by a few spokes at equal distances.
"""

from __future__ import annotations

import math
from typing import Any

import numpy as np
import shapely
from scipy.spatial import cKDTree
from shapely.affinity import rotate
from shapely.geometry import LineString, MultiPolygon, Point, Polygon

from mandala_core.manufacturing import bridge_line, far_side_line

ROUNDS = 10
SPOKES = 8  # a ring is held in at most this many places
LARGE_MM2 = 25.0  # a part of this size can ask for a second bridge
MOST_FOR_ALL = 12  # up to this many repeats, every repeat gets a spoke


def _copies(parts: list[Any], centres: np.ndarray, zones: list[tuple[float, int]]) -> list[list[tuple[int, float]]]:
    """Group parts that are turned copies of each other: lists of (part, angle from the first one in degrees)."""
    tree = cKDTree(centres)
    areas = np.array([g.area for g in parts])
    groups, done = [], np.zeros(len(parts), dtype=bool)
    for i, centre in enumerate(centres):
        if done[i]:
            continue
        group = [(i, 0.0)]
        away = float(np.hypot(*centre))
        order = next((n for outer, n in zones if away <= outer), 1)
        if order > 1 and away > 1.0:
            turns = 2 * math.pi * np.arange(1, order) / order
            c, s = np.cos(turns), np.sin(turns)
            near, found = tree.query(np.column_stack([c * centre[0] - s * centre[1], s * centre[0] + c * centre[1]]))
            alike = (near < 0.6) & (np.abs(areas[found] - areas[i]) < 0.1 * areas[i] + 0.2) & ~done[found]
            if alike.all() and len(set(found.tolist()) | {i}) == order:
                group += [(int(j), math.degrees(a)) for j, a in zip(found, turns, strict=True)]
        for j, _ in group:
            done[j] = True
        groups.append(group)
    return groups


def _spread(order: int) -> np.ndarray:
    """Angles of a moderate number of spokes that all meet the same spot of a repeat, as evenly spaced as possible."""
    even = [n for n in range(4, MOST_FOR_ALL + 1) if order % n == 0]
    count = order if order <= MOST_FOR_ALL else min(even, key=lambda n: abs(n - SPOKES)) if even else SPOKES
    return 2 * math.pi * np.round(np.arange(count) * order / count) / order


def _spoke(inner: Any, outer: Any, angle: float, reach: float) -> LineString | None:
    """Shortest radial line at `angle` that leads from one part that goes around the centre to the next."""
    ray = LineString([(0.0, 0.0), (reach * math.cos(angle), reach * math.sin(angle))])
    gaps = [g for g in shapely.get_parts(ray.difference(shapely.union_all([inner, outer]))) if g.length > 1e-6]
    joining = [g for g in gaps if g.distance(inner) < 1e-6 and g.distance(outer) < 1e-6]
    return min(joining, key=lambda g: g.length) if joining else None


def _tilted(spoke: LineString, inner: Any, outer: Any, orientation: str) -> LineString:
    """The same spoke in the wanted direction, from the place where it leaves the inner part."""
    if orientation not in ("diagonal", "tangential"):
        return spoke
    start = min((Point(spoke.coords[0]), Point(spoke.coords[-1])), key=inner.distance)
    line = bridge_line(inner, outer, orientation, starts=[start])
    return line if line.distance(start) < 0.01 else spoke


def _far_side(
    parts: list[Any], index: int, line: LineString, tree: Any, width: float, longest: float, orientation: str
) -> list[LineString]:
    """A second bridge on the side of a loose part that lies opposite its first one, when something is near enough there."""
    part, (x, y) = parts[index], line.coords[0]
    centre = part.centroid
    opposite = Point(2 * centre.x - x, 2 * centre.y - y)
    others = [i for i in tree.query(opposite, predicate="dwithin", distance=longest + math.sqrt(part.area)) if i != index]
    if not others:
        return []
    other = min(others, key=lambda i: opposite.distance(parts[i]))
    target = shapely.shortest_line(opposite, parts[other]).coords[-1]
    second = far_side_line(part, parts[other], orientation, (x, y)) or LineString(
        [shapely.shortest_line(part, Point(target)).coords[0], target]
    )
    apart = math.hypot(second.coords[0][0] - x, second.coords[0][1] - y)
    return [second] if 1e-6 < second.length < longest and apart > width else []


def bridge_evenly(
    geom: Polygon | MultiPolygon, zones: list[tuple[float, int]], bridge_width_mm: float, min_width_mm: float, envelope_outer: Polygon,
    required_connections: int = 1, orientation: str = "symmetry_aware",
) -> tuple[Any, list[dict[str, Any]]]:
    """Connect all parts. `zones` holds (outer radius in mm, repeats), from the centre outwards.

    With two `required_connections`, loose parts larger than 25 mm² are also held on their far side.
    """
    added: list[dict[str, Any]] = []
    middle = Point(0.0, 0.0)
    minx, miny, maxx, maxy = geom.bounds
    reach = math.hypot(maxx - minx, maxy - miny)

    for _ in range(ROUNDS):
        parts = [g for g in shapely.get_parts(geom) if g.geom_type == "Polygon" and g.area > 0.5]
        if len(parts) < 2:
            return (parts[0] if parts else geom), added
        around = [Polygon(g.exterior).contains(middle) for g in parts]
        centres = np.array([(0.0, 0.0) if a else g.centroid.coords[0] for a, g in zip(around, parts, strict=True)])
        tree = shapely.STRtree(parts)
        links: list[tuple[LineString, float]] = []  # the line and the size of the smaller part it holds

        loose = [i for i, a in enumerate(around) if not a]
        for group in _copies([parts[i] for i in loose], centres[loose], zones) if loose else []:
            first = loose[group[0][0]]
            other = int(tree.query_nearest(parts[first], exclusive=True, all_matches=False)[0])
            line = bridge_line(parts[first], parts[other], orientation)
            lines = [line]
            if required_connections >= 2 and parts[first].area > LARGE_MM2:
                lines += _far_side(parts, first, line, tree, bridge_width_mm, 0.15 * reach, orientation)
            links += [(rotate(one, angle, origin=(0.0, 0.0)), parts[first].area) for one in lines for _, angle in group]
        if not loose:
            # Only rings are left, one inside the other: spokes hold each to the next
            rings = sorted(parts, key=lambda g: math.hypot(g.bounds[2] - g.bounds[0], g.bounds[3] - g.bounds[1]))
            for inner, outer in zip(rings, rings[1:], strict=False):
                near = shapely.shortest_line(inner, outer)
                # The repeats on either side of the gap decide where spokes go; take those that need the shorter ones
                choices = []
                for x, y in (near.coords[0], near.coords[-1]):
                    order = next((n for edge, n in zones if math.hypot(x, y) <= edge), 1)
                    angles = math.atan2(y, x) + _spread(order if order > 2 else 4)
                    spokes = [s for s in (_spoke(inner, outer, float(t), reach) for t in angles) if s is not None]
                    if spokes:
                        choices.append((sum(s.length for s in spokes) / len(spokes), spokes))
                if choices:
                    spokes = min(choices, key=lambda c: c[0])[1]
                    links += [(_tilted(spoke, inner, outer, orientation), inner.area) for spoke in spokes]
                if not any(line.distance(inner) < 1e-6 for line, _ in links):
                    links.append((near, inner.area))

        new = []
        for line, size in links:
            (x0, y0), (x1, y1) = line.coords[0], line.coords[-1]
            length = line.length
            if length < 1e-6:
                direction = (1.0, 0.0)
            else:
                direction = ((x1 - x0) / length, (y1 - y0) / length)
            width = max(1.1 * min_width_mm, min(bridge_width_mm, 0.35 * math.sqrt(size)))
            over = max(0.45 * width, 0.8)
            ends = [(x0 - direction[0] * over, y0 - direction[1] * over), (x1 + direction[0] * over, y1 + direction[1] * over)]
            new.append(LineString(ends).buffer(width / 2, cap_style="flat").intersection(envelope_outer))
            added.append(
                {
                    "start_mm": [round(x0, 3), round(y0, 3)], "end_mm": [round(x1, 3), round(y1, 3)], "width_mm": round(width, 3),
                    "length_mm": round(length, 3), "orientation": orientation,
                }
            )  # fmt: skip
        geom = shapely.union_all([*parts, *new])
    return geom, added
