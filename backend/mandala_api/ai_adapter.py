"""Optional AI design translator (disabled by default).

Translates natural-language requests into strict, whitelisted JSON parameter proposals
validated completely outside the model against the 80-parameter registry, parameter locks,
the 5-outer-shape constraint, and complexity limits.

Supports:
- Disabled mode (default)
- Deterministic Mock adapter (for offline testing and the 5 required prompt examples)
- Local Ollama adapter (http://127.0.0.1:11434/api/chat)
- Local OpenAI-compatible adapter (vLLM, llama.cpp, LM Studio, e.g. http://127.0.0.1:8000/v1/chat/completions)
"""

from __future__ import annotations

import json
import math
import os
import re
from typing import Any
from urllib.parse import urlparse

import httpx

from mandala_core.pipeline import estimate_workload, run_pipeline
from mandala_core.presets import get_preset_recipe
from mandala_core.recipe import DesignRecipe, RecipeValidationError
from mandala_core.registry import ALLOWED_BASE_SHAPES, PARAMETER_MAP, UPLOADED_CONSTRUCTION, get_default_locks

ALLOWED_OPS = {"set", "set_multilayer", "select_preset", "generate_variations"}
LOCAL_ALLOWED_HOSTS = {"127.0.0.1", "localhost", "::1", "host.docker.internal"}


class AIProposalError(ValueError):
    """Raised when an AI proposal violates schema, locks, or safety rules."""


def is_ai_enabled() -> bool:
    return os.environ.get("MANDALA_AI_ENABLED", "false").strip().lower() in ("1", "true", "yes")


def _check_endpoint_allowed(url: str, allow_external: bool = False) -> None:
    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https"):
        raise AIProposalError(f"Disallowed AI endpoint scheme: {parsed.scheme}")
    host = (parsed.hostname or "").lower()
    if not allow_external and host not in LOCAL_ALLOWED_HOSTS:
        raise AIProposalError(
            f"Outbound AI request to '{host}' denied by default. Only local endpoints ({', '.join(sorted(LOCAL_ALLOWED_HOSTS))}) "
            "are allowed unless external opt-in is explicitly enabled."
        )


# UNCALIBRATED_KERF is about the laser, not the drawing: only a measured kerf clears it.
NON_GEOMETRY_ALERTS = {"UNCALIBRATED_KERF"}
# Upper bound on full-tolerance pipeline runs for one repair request (each takes 0.02-0.5 s).
MAX_REPAIR_EVALUATIONS = 60

AlertScore = tuple[int, int, float]
CLEAR: AlertScore = (0, 0, 0.0)


def _measure(recipe: DesignRecipe) -> tuple[AlertScore, int]:
    """Measure a recipe at export tolerance: its alert score and its number of rescue tabs.

    The score is (hard errors, alerts, total relative shortfall); lower is better. The shortfall
    lets a repair recognise progress that does not yet remove an alert. Rescue tabs are the bridges
    that auto-bridging adds to hold loose parts. No alert reports them, but a pattern that was
    solidly joined and now hangs from a few tabs makes a much weaker panel.
    """
    result = run_pipeline(recipe, draft=False, use_cache=False)
    findings = [f for f in result.validation.findings if f.code not in NON_GEOMETRY_ALERTS]
    shortfall = 0.0
    for f in findings:
        if f.measured_value is None or not f.required_value:
            shortfall += 1.0
        else:
            shortfall += abs(f.measured_value - f.required_value) / abs(f.required_value)
    hard = sum(1 for f in findings if f.severity == "hard_error")
    return (hard, len(findings), round(shortfall, 4)), len(result.bridges_added)


def _geometry_alert_score(recipe: DesignRecipe) -> AlertScore:
    return _measure(recipe)[0]


def _apply_patch(recipe: DesignRecipe, patch: dict[str, Any]) -> DesignRecipe | None:
    """Return a validated copy with the unlocked changes applied, or None if nothing changes."""
    cand = recipe.clone()
    changed = False
    for key, value in patch.items():
        if recipe.locks.get(key, False) or cand.parameters.get(key) == value:
            continue
        cand.parameters[key] = value
        changed = True
    if not changed:
        return None
    try:
        return cand.normalize_and_validate(strict_unknown=True)
    except RecipeValidationError:
        return None


def _changed_operations(before: DesignRecipe, after: DesignRecipe) -> list[dict[str, Any]]:
    return [
        {"op": "set", "key": k, "value": v}
        for k, v in after.parameters.items()
        if before.parameters.get(k) != v
    ]


def _repair_patches(p: dict[str, Any]) -> list[dict[str, Any]]:
    """Candidate design edits for the current parameters, gentlest first.

    Only the drawing is edited. Manufacturing limits (mfg.*) are never touched, because relaxing
    a limit would hide an alert without making the part any easier to cut.
    """
    depth = int(p["recursion.max_depth"])
    order = int(p["symmetry.order"])
    rings = int(p["layout.ring_count"])
    subdivisions = int(p["motif.internal_subdivisions"])
    width = float(p["layout.ring_material_width_mm"])
    bridge = float(p["interconnect.bridge_width_mm"])
    extent = float(p["recursion.min_child_extent_mm"])
    rounding = float(p["interconnect.junction_rounding_mm"])
    frame = float(p["frame.material_width_mm"])

    def raised(value: float, step: float, cap: float) -> float:
        """Increase value up to cap; a value already above cap is kept, never reduced."""
        return round(max(value, min(cap, value + step)), 2)

    def wider(mm: float) -> float:
        return raised(width, mm, 12.0)

    return [
        # Small adjustments that keep the motif
        {"layout.ring_material_width_mm": wider(0.15), "interconnect.bridge_width_mm": raised(bridge, 0.4, 12.0)},
        {"layout.ring_material_width_mm": wider(0.4)},
        {"interconnect.junction_rounding_mm": raised(rounding, 0.4, 2.0)},
        {"interconnect.junction_rounding_mm": round(min(rounding, max(0.2, rounding - 0.4)), 2)},
        {"frame.material_width_mm": raised(frame, 1.5, 20.0)},
        {"frame.material_width_mm": round(min(frame, max(4.0, frame - 1.5)), 2)},
        {"frame.border_ornament": "plain"},
        {"frame.treatment": "matching_outline"},
        # Less fine detail
        {
            "recursion.max_depth": max(0, depth - 1),
            "layout.ring_material_width_mm": wider(0.15),
            "interconnect.bridge_width_mm": raised(bridge, 0.4, 12.0),
        },
        {
            "recursion.max_depth": max(0, depth - 1),
            "recursion.min_child_extent_mm": raised(extent, 6.0, 30.0),
            "motif.internal_subdivisions": max(1, subdivisions - 1),
        },
        {"recursion.max_depth": max(0, depth - 2), "layout.ring_material_width_mm": wider(0.1)},
        {"layout.ring_material_width_mm": wider(1.0)},
        {"layout.ring_material_width_mm": round(min(width, max(2.2, width - 0.6)), 2)},
        # Fewer repeats: changes the look most, so tried last
        {"layout.ring_count": max(1, rings - 1)},
        {"symmetry.order": min(order, max(4, order - 2))},
        {
            "recursion.max_depth": max(0, min(1, depth - 1)),
            "symmetry.order": min(order, max(4, order - 2)),
            "layout.ring_count": max(1, rings - 1),
            "layout.ring_material_width_mm": wider(0.3),
        },
        {
            "recursion.max_depth": 0,
            "symmetry.order": min(order, 6),
            "layout.ring_count": max(1, min(2, rings)),
            "layout.ring_material_width_mm": wider(0.4),
            "interconnect.bridge_width_mm": raised(bridge, 0.5, 12.0),
        },
        {"motif.secondary": "none"},
    ]


def _verified_alert_repair(recipe: DesignRecipe) -> tuple[list[dict[str, Any]], str]:
    """Edit unlocked design parameters until the full validator reports no geometry alerts.

    Each round tries the candidate edits gentlest first and stops at the first one that clears
    everything. Otherwise it keeps the best improvement and continues from there, so several
    small edits can add up. Edits that cut the pattern loose from its frame are rejected. Every step is measured with the same pipeline run the studio uses.
    """
    current = recipe.clone().normalize_and_validate(strict_unknown=True)
    if current.parameters["motif.primary"] == UPLOADED_CONSTRUCTION:
        current.locks["symmetry.order"] = True  # a nine-petal upload must stay a nine-petal design
    base, base_tabs = _measure(current)
    best = base
    if base == CLEAR:
        return [], "The geometry has no cutting alerts to fix."

    evaluations = 0
    tried = {current.recipe_hash()}
    while best != CLEAR and evaluations < MAX_REPAIR_EVALUATIONS:
        patches = _repair_patches(current.parameters)
        if best[0] > 0:
            patches.insert(0, {
                "interconnect.island_handling": "auto_bridge",
                "interconnect.bridge_count": max(4, int(current.parameters["interconnect.bridge_count"])),
                "interconnect.bridge_width_mm": max(3.2, float(current.parameters["interconnect.bridge_width_mm"])),
            })
        step: DesignRecipe | None = None
        for patch in patches:
            cand = _apply_patch(current, patch)
            if cand is None or cand.recipe_hash() in tried:
                continue
            if evaluations >= MAX_REPAIR_EVALUATIONS:
                break
            tried.add(cand.recipe_hash())
            evaluations += 1
            score, tabs = _measure(cand)
            # Tabs are the right fix only for parts that are already loose.
            if tabs > base_tabs and base[0] == 0:
                continue
            if score < best:
                best, step = score, cand
                if best == CLEAR:
                    break
        if step is None:
            break
        current = step

    ops = _changed_operations(recipe, current)
    if best == CLEAR:
        return ops, "Adjusted the design and re-checked it at full tolerance: all geometry alerts are cleared."
    defaults = get_default_locks()  # size and laser limits are always locked, so they are not worth mentioning
    locked = " Some parameters are locked; unlocking them gives the repair more to work with." if any(on and not defaults.get(key) for key, on in recipe.locks.items()) else ""
    if ops:
        return ops, (
            f"Partial fix: {base[1]} geometry alert(s) before, {best[1]} after, and what remains is closer to its limit. "
            f"No further automatic edit helps.{locked}"
        )
    return [], (
        "No automatic edit improves these alerts, so nothing was changed. Try a simpler motif, "
        f"a larger panel, or fewer repeats.{locked}"
    )


def _verified_polish(recipe: DesignRecipe) -> tuple[list[dict[str, Any]], str]:
    """Propose cosmetic framing and fillet changes that add no geometry alert and no rescue tabs."""
    p = recipe.parameters
    rounding = float(p["interconnect.junction_rounding_mm"])
    rim_mm = float(p["frame.material_width_mm"])
    fillet = {"interconnect.junction_rounding_mm": round(max(rounding, min(1.6, max(1.0, rounding + 0.2))), 2)}
    rim = {"frame.material_width_mm": round(max(rim_mm, min(14.0, max(7.0, rim_mm + 1.0))), 1)}
    border: dict[str, Any] = {}
    if p.get("frame.treatment") == "matching_outline":
        border = {"frame.treatment": "nested", "frame.band_count": 2}
    elif p.get("frame.border_ornament") == "plain":
        border = {"frame.border_ornament": "bead"}

    base, base_tabs = _measure(recipe)
    for patch, what in (
        (fillet | rim | border, "a richer border, a stronger frame rim and smoother junctions"),
        (rim | border, "a richer border and a stronger frame rim"),
        (fillet | border, "a richer border and smoother junctions"),
        (border, "a richer border"),
        (fillet | rim, "a stronger frame rim and smoother junctions"),
        (rim, "a stronger frame rim"),
        (fillet, "smoother junctions"),
    ):
        cand = _apply_patch(recipe, patch)
        if cand is None:
            continue
        score, tabs = _measure(cand)
        if score <= base and tabs <= base_tabs:
            return _changed_operations(recipe, cand), f"Proposed {what}. Checked at full tolerance: no new geometry alerts."
    return [], "Nothing was changed: every automatic polish is already applied, adds a cutting alert or weakens the joints to the frame."


def repair_model_proposal(
    proposal: dict[str, Any],
    recipe: DesignRecipe,
    findings: list[dict[str, Any]] | None,
) -> dict[str, Any]:
    """Replace a language model's alert fix with the verified repair when it leaves geometry alerts.

    A model cannot measure the geometry, so its answer is checked the same way as the built-in one.
    """
    if all(str(f.get("code", "")).upper() in NON_GEOMETRY_ALERTS for f in findings or []):
        return proposal
    candidate = validate_and_preview_proposal(proposal, recipe).get("proposed_recipe")
    if candidate and _geometry_alert_score(DesignRecipe.from_dict(candidate, migrate=True)) == CLEAR:
        return proposal
    ops, summary = _verified_alert_repair(recipe)
    return {
        "base_recipe_hash": recipe.recipe_hash(),
        "summary": f"The model's suggestion did not clear the alerts, so the built-in repair was used. {summary}",
        "operations": ops,
        "rejected_requests": [],
        "alternatives": [],
    }


def mock_translate_prompt(
    prompt: str,
    recipe: DesignRecipe,
    findings: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Deterministic local mock translator covering the 5 required specification prompts, verified alert fixes, and design improvements."""
    text = prompt.strip()
    low = text.lower()
    ops: list[dict[str, Any]] = []
    warnings: list[str] = []
    alternatives: list[str] = []
    summary_parts: list[str] = []
    findings = findings or []

    # Reject prompt injection attempts
    if any(tok in low for tok in ("ignore previous", "run shell", "exec(", "import os", "drop table", "delete all")):
        return {
            "base_recipe_hash": recipe.recipe_hash(),
            "summary": "Rejected unsafe or non-design instruction.",
            "operations": [],
            "rejected_requests": ["Prompt contains disallowed non-design or execution instructions."],
            "alternatives": ["Describe only geometry, motif, symmetry, frame, or layer adjustments."],
        }

    # Example 5: Freeform outline & ignore manufacturing constraints -> explicit rejection + alternatives
    if "freeform" in low or "custom outline" in low or "ignore manufacturing" in low:
        rejected = []
        alts = []
        if "freeform" in low or "custom outline" in low:
            rejected.append("Freeform/custom outer outlines are not supported; only Circle, Square, Rectangle, Hexagon, and Octagon are permitted.")
            alts.append("Use a Circle or Octagon outer frame with an organic interior motif such as Felce (lsystem_botanical).")
        if "ignore manufacturing" in low:
            rejected.append("Ignoring hard manufacturing constraints is not permitted; exports require valid cut geometry.")
            alts.append("Switch connectivity to 'multiple_allowed' for decorative inlay work, or adjust min bridge/opening targets explicitly.")
        return {
            "base_recipe_hash": recipe.recipe_hash(),
            "summary": "Requested unsupported outer shape or constraint bypass; proposed safe alternatives instead.",
            "operations": [],
            "rejected_requests": rejected,
            "alternatives": alts,
        }

    # Alert-driven verified AI repair / laser-cut optimization
    if any(tok in low for tok in ("fix current alerts", "fix alerts", "high_cut_density", "high cut density", "thin_web", "narrow_opening", "disconnected_islands", "uncalibrated_kerf", "easier to laser cut", "improve the current design", "improve design")):
        codes = {str(f.get("code", "")).upper() for f in findings}
        if "kerf" in low:
            codes.add("UNCALIBRATED_KERF")
        wants_repair = bool(codes - NON_GEOMETRY_ALERTS) or any(
            tok in low
            for tok in ("high_cut_density", "high cut density", "thin_web", "thin web", "narrow_opening", "narrow opening", "island")
        )
        if wants_repair:
            ops, summary = _verified_alert_repair(recipe)
            summary_parts.append(summary)
        elif "improve" in low or "easier to laser cut" in low:
            ops, summary = _verified_polish(recipe)
            summary_parts.append(summary)

        if "UNCALIBRATED_KERF" in codes:
            alternatives.append(
                "UNCALIBRATED_KERF stays until you enter your laser's measured kerf: cut the 50×30 mm Kerf Coupon, "
                "measure it, then enter the value in Settings → Laser & Material. No design change can clear it."
            )

        return {
            "base_recipe_hash": recipe.recipe_hash(),
            "summary": " ".join(summary_parts) or "The geometry has no cutting alerts to fix.",
            "operations": ops,
            "rejected_requests": warnings,
            "alternatives": alternatives,
        }

    # Example 1: "Keep the 12-inch square and corner rosettes. Make the middle more botanical and increase depth by one."
    if "botanical" in low and ("depth" in low or "middle" in low):
        cur_depth = int(recipe.parameters.get("recursion.max_depth", 3))
        ops.append({"op": "set", "key": "motif.secondary", "value": "lsystem_botanical"})
        ops.append({"op": "set", "key": "recursion.max_depth", "value": min(8, cur_depth + 1)})
        ops.append({"op": "set", "key": "frame.corner_treatment", "value": "rosette"})
        summary_parts.append(f"Added botanical secondary motif and increased recursion depth to {min(8, cur_depth + 1)} while preserving 12-inch square and corner rosettes.")

    # Example 2: "Generate 16 variations of Luna with fewer cuts. Keep the frame and bridge limits locked."
    elif "variation" in low and "luna" in low:
        m_cnt = re.search(r"(\d+)\s+variation", low)
        count = int(m_cnt.group(1)) if m_cnt else 16
        ops.append({"op": "select_preset", "preset_id": "luna"})
        ops.append({"op": "set", "key": "recursion.max_depth", "value": 0})
        ops.append({"op": "set", "key": "symmetry.order", "value": 6})
        ops.append({"op": "generate_variations", "count": min(24, max(4, count))})
        summary_parts.append(f"Selected Luna with reduced cut density and will generate up to {min(24, max(4, count))} variations after approval while keeping frame and bridge limits locked.")

    # Example 3: "Use a 16 x 9 inch rectangle with mirrored hexagonal cells and a continuous border."
    elif "16" in low and "9" in low and "rectangle" in low:
        ops.extend(
            [
                {"op": "set", "key": "global.base_shape", "value": "rectangle"},
                {"op": "set", "key": "global.width_mm", "value": 406.4},
                {"op": "set", "key": "global.height_mm", "value": 228.6},
                {"op": "set", "key": "motif.primary", "value": "voronoi_cells"},
                {"op": "set", "key": "symmetry.order", "value": 6},
                {"op": "set", "key": "symmetry.reflection", "value": "whole_sector"},
                {"op": "set", "key": "frame.treatment", "value": "matching_outline"},
                {"op": "set", "key": "frame.material_width_mm", "value": 8.0},
            ]
        )
        summary_parts.append("Configured a 16x9 inch (406.4x228.6 mm) rectangle with mirrored 6-fold cellular geometry and a continuous 8 mm border.")

    # Example 4: "Prepare seven 1/8-inch layers. Introduce circles on layer three and make the back solid."
    elif ("seven" in low or "7" in low) and "layer" in low:
        ops.extend(
            [
                {"op": "set_multilayer", "key": "layer_count", "value": 7},
                {"op": "set_multilayer", "key": "thickness_per_layer_mm", "value": 3.175},
                {"op": "set_multilayer", "key": "motif_visibility", "value": "layer3_circles"},
                {"op": "set_multilayer", "key": "backing_style", "value": "solid_silhouette"},
                {"op": "set_multilayer", "key": "registration_placement", "value": "off"},
            ]
        )
        summary_parts.append("Prepared 7 layers at 3.175 mm (1/8 in; 22.225 mm total) with accent circles on layer 3 and a solid backing silhouette.")

    else:
        # Generic safe parameter hints
        m_ord = re.search(r"(\d+)\s*[- ]*(fold|order|petals|points)", low)
        if m_ord:
            n = max(1, min(72, int(m_ord.group(1))))
            ops.append({"op": "set", "key": "symmetry.order", "value": n})
            summary_parts.append(f"Adjusted symmetry order to {n}.")
        if "hexagon" in low:
            ops.append({"op": "set", "key": "global.base_shape", "value": "hexagon"})
            summary_parts.append("Switched base shape to regular hexagon.")
        elif "octagon" in low:
            ops.append({"op": "set", "key": "global.base_shape", "value": "octagon"})
            summary_parts.append("Switched base shape to regular octagon.")
        elif "circle" in low:
            ops.append({"op": "set", "key": "global.base_shape", "value": "circle"})
            summary_parts.append("Switched base shape to circle.")

        if not ops:
            ops.append({"op": "set", "key": "symmetry.order", "value": min(16, int(recipe.parameters["symmetry.order"]) + 2)})
            summary_parts.append("Proposed a gentle symmetry increment for your review.")

    return {
        "base_recipe_hash": recipe.recipe_hash(),
        "summary": " ".join(summary_parts),
        "operations": ops,
        "rejected_requests": warnings,
        "alternatives": [],
    }


async def call_local_llm_adapter(
    provider: str,
    endpoint_url: str,
    model_name: str,
    prompt: str,
    recipe: DesignRecipe,
    allow_external: bool = False,
    api_key: str | None = None,
    findings: list[dict[str, Any]] | None = None,
    timeout_s: float = 120.0,
) -> dict[str, Any]:
    """Call local Ollama or OpenAI-compatible (vLLM / llama.cpp / LM Studio / Paid API with opt-in) endpoint."""
    _check_endpoint_allowed(endpoint_url, allow_external=allow_external)

    system_msg = (
        "You are a parameter translator for Mandala Studio. Output ONLY valid JSON with keys: "
        '"base_recipe_hash", "summary", "operations" (list of {"op":"set","key":...,"value":...} '
        'or {"op":"set_multilayer","key":...,"value":...} or {"op":"select_preset","preset_id":...}), '
        '"rejected_requests", "alternatives". Never output code, shell commands, or unknown parameter keys. '
        f"Allowed base shapes: {list(ALLOWED_BASE_SHAPES)}."
    )
    user_payload = json.dumps(
        {
            "base_recipe_hash": recipe.recipe_hash(),
            "current_key_values": {
                k: recipe.parameters[k]
                for k in (
                    "global.base_shape", "global.width_mm", "global.height_mm", "symmetry.order",
                    "recursion.max_depth", "recursion.min_child_extent_mm", "motif.primary",
                    "motif.secondary", "layout.ring_material_width_mm", "interconnect.bridge_width_mm",
                    "frame.material_width_mm", "frame.treatment",
                )
            },
            "locked_keys": [k for k, v in recipe.locks.items() if v],
            "active_alerts": findings or [],
            "request": prompt,
        }
    )

    async with httpx.AsyncClient(timeout=timeout_s) as client:
        if provider == "ollama":
            resp = await client.post(
                endpoint_url,
                json={
                    "model": model_name,
                    "stream": False,
                    "format": "json",
                    "messages": [
                        {"role": "system", "content": system_msg},
                        {"role": "user", "content": user_payload},
                    ],
                },
            )
            resp.raise_for_status()
            content = resp.json().get("message", {}).get("content", "{}")
        else:
            headers = {"Content-Type": "application/json"}
            effective_key = (api_key or "").strip() or os.environ.get("MANDALA_AI_API_KEY", "").strip()
            if effective_key:
                headers["Authorization"] = f"Bearer {effective_key}"
            resp = await client.post(
                endpoint_url,
                headers=headers,
                json={
                    "model": model_name,
                    "response_format": {"type": "json_object"},
                    "messages": [
                        {"role": "system", "content": system_msg},
                        {"role": "user", "content": user_payload},
                    ],
                },
            )
            resp.raise_for_status()
            content = resp.json()["choices"][0]["message"]["content"]

    # Servers without a reasoning parser put the model's thoughts in front of the answer
    content = str(content or "").rpartition("</think>")[2].strip()
    if not content:
        raise AIProposalError("The model gave no answer. A reasoning model may have used up its output limit; try again or pick another model.")
    if len(content) > 16_000:
        raise AIProposalError("AI proposal exceeded 16 KB size limit.")
    start, end = content.find("{"), content.rfind("}")
    try:
        return json.loads(content[start : end + 1] if start >= 0 else content)
    except json.JSONDecodeError as exc:
        raise AIProposalError(f"Malformed JSON returned by model: {exc}") from exc


def validate_and_preview_proposal(
    proposal: dict[str, Any],
    base_recipe: DesignRecipe,
) -> dict[str, Any]:
    """Enforce all registry, lock, 5-shape, finiteness, and complexity rules OUTSIDE the model."""
    if not isinstance(proposal, dict):
        raise AIProposalError("Proposal must be a JSON object.")

    prop_hash = proposal.get("base_recipe_hash")
    if prop_hash and prop_hash != base_recipe.recipe_hash():
        raise AIProposalError("Stale AI proposal: base_recipe_hash does not match current recipe.")

    ops = proposal.get("operations", [])
    if not isinstance(ops, list) or len(ops) > 32:
        raise AIProposalError("Proposal operations must be a list of at most 32 operations.")

    candidate = base_recipe.clone()
    before_after: list[dict[str, Any]] = []
    conflicts: list[str] = []
    variation_request: dict[str, Any] | None = None

    for op_item in ops:
        if not isinstance(op_item, dict):
            conflicts.append("Ignored malformed non-object operation.")
            continue
        op = op_item.get("op")
        if op not in ALLOWED_OPS:
            conflicts.append(f"Rejected disallowed operation '{op}'.")
            continue

        if op == "select_preset":
            pid = str(op_item.get("preset_id", ""))
            try:
                preset_r = get_preset_recipe(pid)
                # Preserve locked fields from base_recipe!
                for k, v in preset_r.parameters.items():
                    if not base_recipe.locks.get(k, False):
                        candidate.parameters[k] = v
                candidate.preset_id = pid
                before_after.append({"key": "preset_id", "before": base_recipe.preset_id, "after": pid})
            except KeyError:
                conflicts.append(f"Unknown preset_id '{pid}'.")

        elif op == "set":
            key = str(op_item.get("key", ""))
            val = op_item.get("value")
            if key not in PARAMETER_MAP:
                conflicts.append(f"Rejected unknown parameter key '{key}'.")
                continue
            if base_recipe.locks.get(key, False):
                conflicts.append(f"Blocked edit to locked parameter '{key}' (kept {base_recipe.parameters[key]}).")
                continue
            if isinstance(val, float) and not math.isfinite(val):
                conflicts.append(f"Rejected non-finite float for '{key}'.")
                continue
            if key == "global.base_shape" and val not in ALLOWED_BASE_SHAPES:
                conflicts.append(f"Rejected unsupported shape '{val}'. Only {list(ALLOWED_BASE_SHAPES)} allowed.")
                continue
            old_val = candidate.parameters.get(key)
            candidate.parameters[key] = val
            before_after.append({"key": key, "before": old_val, "after": val})

        elif op == "set_multilayer":
            key = str(op_item.get("key", ""))
            val = op_item.get("value")
            if key not in candidate.multilayer:
                conflicts.append(f"Rejected unknown multilayer key '{key}'.")
                continue
            old_val = candidate.multilayer[key]
            candidate.multilayer[key] = val
            before_after.append({"key": f"multilayer.{key}", "before": old_val, "after": val})

        elif op == "generate_variations":
            variation_request = {"count": max(4, min(24, int(op_item.get("count", 16))))}

    # Validate candidate strictly
    try:
        candidate.normalize_and_validate(strict_unknown=True)
    except RecipeValidationError as exc:
        conflicts.extend(f"{k}: {m}" for k, m in exc.field_errors.items())
        return {
            "accepted": False,
            "summary": str(proposal.get("summary", "")),
            "before_after": before_after,
            "conflicts": conflicts,
            "rejected_requests": list(proposal.get("rejected_requests", [])),
            "alternatives": list(proposal.get("alternatives", [])),
            "proposed_recipe": None,
            "preview": None,
        }

    preflight = estimate_workload(candidate)
    if not preflight.within_budget:
        conflicts.append("Proposed changes exceed complexity budget.")
        return {
            "accepted": False,
            "summary": str(proposal.get("summary", "")),
            "before_after": before_after,
            "conflicts": conflicts,
            "rejected_requests": list(proposal.get("rejected_requests", [])),
            "alternatives": list(proposal.get("alternatives", [])),
            "proposed_recipe": None,
            "preview": None,
        }

    preview_res = run_pipeline(candidate, draft=True)
    return {
        "accepted": len(before_after) > 0 or variation_request is not None,
        "summary": str(proposal.get("summary", "")),
        "before_after": before_after,
        "conflicts": conflicts,
        "rejected_requests": list(proposal.get("rejected_requests", [])),
        "alternatives": list(proposal.get("alternatives", [])),
        "variation_request": variation_request,
        "proposed_recipe": candidate.to_dict(),
        "preview": preview_res.to_preview_dict(),
    }
