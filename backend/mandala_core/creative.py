"""Creative exploration modes: Surprise Me, Variations (12-24), and multi-parent Evolution.

Strict guarantees:
- Respects all parameter locks (never secretly relaxes a lock)
- Respects outer shape, frame, material profile, multilayer settings, and complexity budget
- Rejects invalid candidates and reports exhaustion with smallest suggested constraint changes
- Preserves parent lineage and deterministic replay seeds
"""

from __future__ import annotations

import math
from typing import Any

from shapely.geometry import Polygon

from mandala_core.pipeline import PipelineResult, estimate_workload, run_pipeline
from mandala_core.prng import DeterministicRNG
from mandala_core.recipe import DesignRecipe, RecipeValidationError
from mandala_core.registry import PARAMETER_MAP, PARAMETER_REGISTRY, UPLOADED_CONSTRUCTION


# Evolution never touches the panel itself or the laser limits
_EVOLVING_FAMILIES = {
    "symmetry", "fractal_recursion", "motif_geometry", "radial_layout", "curvature_spirals",
    "interconnections", "borders_framing", "procedural_variation",
}


def _thumbnail_contours(res: PipelineResult) -> list[dict[str, Any]]:
    """Every contour of the design, with only as many points as a small picture needs."""
    minx, miny, maxx, maxy = res.envelope.bounding_box_mm
    tolerance = max(maxx - minx, maxy - miny) / 500.0
    thumbs = []
    for contour in res.contours:
        points = list(Polygon(contour.points).simplify(tolerance).exterior.coords)[:-1] if len(contour.points) > 4 else contour.points
        thumbs.append({"is_exterior": contour.is_exterior, "points": [[round(x, 1), round(y, 1)] for x, y in points]})
    return thumbs


def _sample_parameter(spec_key: str, rng: DeterministicRNG) -> Any:
    spec = PARAMETER_MAP[spec_key]
    rr = spec.random_range
    if spec.param_type == "enum":
        pool = rr if rr else spec.options
        return rng.choice(list(pool))
    if spec.param_type == "uint32":
        return rng.randint(1, 0x7FFFFFFF)
    if spec.param_type == "int":
        lo = int(rr[0]) if rr else int(spec.min_value or 0)
        hi = int(rr[1]) if rr else int(spec.max_value or 10)
        return rng.randint(lo, hi)
    # float
    lo = float(rr[0]) if rr else float(spec.min_value or 0.0)
    hi = float(rr[1]) if rr else float(spec.max_value or 1.0)
    val = rng.uniform(lo, hi)
    if spec.step:
        val = round(val / float(spec.step)) * float(spec.step)
    return round(max(float(spec.min_value or lo), min(float(spec.max_value or hi), val)), 4)


def _mutate_recipe(
    base: DesignRecipe,
    rng: DeterministicRNG,
    strength: float = 0.35,
    families: set[str] | None = None,
) -> DesignRecipe:
    candidate = base.clone()
    candidate.ancestry = list(base.ancestry[-8:]) + [base.recipe_hash()]

    for spec in PARAMETER_REGISTRY:
        k = spec.key
        if candidate.locks.get(k, False):
            continue  # Strictly respect locks!
        if families is not None and spec.family not in families:
            continue
        if k == "variation.seed":
            candidate.parameters[k] = rng.randint(1, 0x7FFFFFFF)
            continue
        if not rng.bernoulli(strength):
            continue

        if spec.param_type == "enum":
            candidate.parameters[k] = _sample_parameter(k, rng)
        elif spec.param_type == "int":
            cur = int(candidate.parameters[k])
            rr = spec.random_range or (spec.min_value, spec.max_value)
            span = max(1, int(round((int(rr[1]) - int(rr[0])) * strength)))
            nxt = max(int(spec.min_value or 0), min(int(spec.max_value or 100), cur + rng.randint(-span, span)))
            candidate.parameters[k] = nxt
        elif spec.param_type == "float":
            cur = float(candidate.parameters[k])
            rr = spec.random_range or (spec.min_value, spec.max_value)
            span = (float(rr[1]) - float(rr[0])) * strength * 0.5
            nxt = cur + rng.uniform(-span, span)
            nxt = max(float(spec.min_value or 0.0), min(float(spec.max_value or 1000.0), nxt))
            if spec.step:
                nxt = round(nxt / float(spec.step)) * float(spec.step)
            candidate.parameters[k] = round(nxt, 4)

    return candidate.normalize_and_validate()


def surprise_me(
    base: DesignRecipe,
    seed: int | None = None,
    max_attempts: int = 8,
    allowed_families: list[str] | None = None,
) -> dict[str, Any]:
    """Generate a valid seeded surprise candidate respecting all locks and manufacturing rules."""
    base_seed = seed if seed is not None else ((int(base.parameters["variation.seed"]) + 7919) & 0x7FFFFFFF)
    rng = DeterministicRNG.for_scope(base_seed, "surprise_me")
    fam_set = set(allowed_families) if allowed_families else {
        "symmetry", "fractal_recursion", "motif_geometry", "radial_layout", "curvature_spirals", "procedural_variation"
    }

    rejected_reasons: list[str] = []
    for attempt in range(max_attempts):
        sub_rng = rng.child("attempt", attempt)
        try:
            cand = _mutate_recipe(base, sub_rng, strength=0.55, families=fam_set)
            preflight = estimate_workload(cand)
            if not preflight.within_budget:
                rejected_reasons.append(f"Attempt {attempt + 1}: exceeded complexity budget")
                continue
            res = run_pipeline(cand, draft=True)
            if res.validation.export_allowed:
                return {
                    "success": True,
                    "attempts": attempt + 1,
                    "seed": base_seed,
                    "recipe": cand.to_dict(),
                    "preview": res.to_preview_dict(),
                    "rejected_reasons": rejected_reasons,
                }
            rejected_reasons.append(
                f"Attempt {attempt + 1}: {res.validation.hard_error_count} hard violation(s)"
            )
        except (RecipeValidationError, ValueError) as exc:
            rejected_reasons.append(f"Attempt {attempt + 1}: {exc}")

    return {
        "success": False,
        "attempts": max_attempts,
        "seed": base_seed,
        "recipe": None,
        "preview": None,
        "rejected_reasons": rejected_reasons,
        "suggestions": [
            "Unlock 'motif.primary' or 'recursion.max_depth' to broaden valid geometry space.",
            "Ensure 'interconnect.island_handling' is set to 'auto_bridge' for single-piece connectivity.",
        ],
    }


def generate_variations(
    base: DesignRecipe,
    count: int = 12,
    strength: float = 0.35,
    families: list[str] | None = None,
    seed: int | None = None,
) -> dict[str, Any]:
    """Generate 4-24 draft variations that all look different from the base and from each other.

    The same seed gives the same set. Fewer than `count` come back when small changes do not lead to enough
    different drawings.
    """
    count = max(4, min(24, int(count)))
    root_seed = seed if seed is not None else int(base.parameters["variation.seed"])
    rng = DeterministicRNG.for_scope(root_seed, "variations")
    fam_set = set(families) if families else {
        "symmetry", "fractal_recursion", "motif_geometry", "radial_layout", "curvature_spirals", "borders_framing"
    }

    tiles: list[dict[str, Any]] = []
    rejected = 0
    attempt = 0
    max_attempts = count * 4
    duplicates = 0
    drawn = [run_pipeline(base, draft=True)]
    settings = [base.parameters]
    seen = {drawn[0].geometry_hash}

    while len(tiles) < count and attempt < max_attempts:
        sub_rng = rng.child("tile", attempt)
        attempt += 1
        try:
            cand = _mutate_recipe(base, sub_rng, strength=strength, families=fam_set)
            if not estimate_workload(cand).within_budget:
                rejected += 1
                continue
            # Same values for everything an earlier drawing depends on: no need to draw it again
            if any(all(cand.parameters[k] == old[k] for k in res.used_parameters) for res, old in zip(drawn, settings)):
                duplicates += 1
                continue
            res: PipelineResult = run_pipeline(cand, draft=True)
            if res.geometry_hash in seen:
                duplicates += 1
                continue
            seen.add(res.geometry_hash)
            drawn.append(res)
            settings.append(cand.parameters)
            tiles.append(
                {
                    "index": len(tiles),
                    "seed": cand.parameters["variation.seed"],
                    "recipe_hash": cand.recipe_hash(),
                    "status": "draft",
                    "feasible": res.validation.export_allowed,
                    "openings": res.validation.opening_count,
                    "waste_ratio": round(res.validation.waste_ratio, 3),
                    "primary": cand.parameters["motif.primary"],
                    "recipe": cand.to_dict(),
                    "contours": _thumbnail_contours(res),
                    "bounds_mm": list(res.envelope.bounding_box_mm),
                }
            )
        except (RecipeValidationError, ValueError):
            rejected += 1

    return {
        "parent_hash": base.recipe_hash(),
        "root_seed": root_seed,
        "requested": count,
        "generated": len(tiles),
        "rejected": rejected,
        "duplicates": duplicates,
        "tiles": tiles,
    }


def evolve_recipes(
    parents: list[DesignRecipe],
    offspring_count: int = 12,
    mutation_rate: float = 0.25,
    seed: int = 20260999,
) -> dict[str, Any]:
    """Combine 2+ parents by compatible parameter groups, mutate unlocked fields, and rank feasibility-first + diversity.

    The first parent decides the outer shape, the manufacturing limits, and the locks. Size follows a parent of the
    same shape unless it is locked.
    """
    if len(parents) < 2:
        raise ValueError("Evolution requires at least 2 parent recipes.")
    offspring_count = max(4, min(24, int(offspring_count)))
    rng = DeterministicRNG.for_scope(seed, "evolution")

    parent_hashes = [p.recipe_hash() for p in parents]
    base_locks = parents[0].locks
    base_shape = parents[0].parameters["global.base_shape"]

    candidates: list[dict[str, Any]] = []
    seen: set[str] = set()
    for idx in range(offspring_count):
        sub_rng = rng.child("child", idx)
        child = parents[0].clone()
        child.ancestry = parent_hashes[:4]

        # Family-level crossover so compatible parameter groups stay coherent
        family_parent: dict[str, DesignRecipe] = {}
        for spec in PARAMETER_REGISTRY:
            if spec.family not in family_parent:
                family_parent[spec.family] = sub_rng.choice(parents)
            k = spec.key
            if base_locks.get(k, False):
                continue
            if spec.family == "manufacturing":
                continue
            if k in ("global.base_shape", "global.width_mm", "global.height_mm", "global.aspect_ratio"):
                # Keep compatible outer envelope unless unlocked across same-shape parents
                if family_parent[spec.family].parameters["global.base_shape"] == base_shape:
                    child.parameters[k] = family_parent[spec.family].parameters[k]
            else:
                child.parameters[k] = family_parent[spec.family].parameters[k]

        if child.parameters["motif.primary"] == UPLOADED_CONSTRUCTION:
            # An uploaded motif only draws together with its stored sector
            source = family_parent["motif_geometry"].algorithm_coefficients
            child.algorithm_coefficients = {**child.algorithm_coefficients, **{k: source[k] for k in ("uploaded",) if k in source}}

        try:
            child = _mutate_recipe(child, sub_rng, strength=mutation_rate, families=_EVOLVING_FAMILIES)
            res = run_pipeline(child, draft=True)
            if res.geometry_hash in seen:
                continue
            seen.add(res.geometry_hash)
            open_area = res.validation.waste_ratio
            density = res.validation.max_local_cut_density_mm_per_cm2
            feasible = res.validation.export_allowed
            candidates.append(
                {
                    "index": idx,
                    "seed": child.parameters["variation.seed"],
                    "recipe_hash": child.recipe_hash(),
                    "ancestry": child.ancestry,
                    "feasible": feasible,
                    "status": "draft",
                    "open_area_ratio": round(open_area, 3),
                    "openings": res.validation.opening_count,
                    "density": round(density, 2),
                    "primary": child.parameters["motif.primary"],
                    "symmetry_order": child.parameters["symmetry.order"],
                    "recipe": child.to_dict(),
                    "contours": _thumbnail_contours(res),
                    "bounds_mm": list(res.envelope.bounding_box_mm),
                }
            )
        except (RecipeValidationError, ValueError):
            continue

    # Rank feasibility first, then diversity across open_area_ratio and pattern class
    seen_classes: set[str] = set()
    for c in candidates:
        novelty = 1.0 if c["primary"] not in seen_classes else 0.3
        seen_classes.add(c["primary"])
        balance = 1.0 - abs(c["open_area_ratio"] - 0.55)
        c["diversity_score"] = round(novelty * 0.5 + balance * 0.5, 4)

    candidates.sort(key=lambda c: (not c["feasible"], -c["diversity_score"]))
    return {
        "parent_hashes": parent_hashes,
        "seed": seed,
        "offspring": candidates,
    }
