"""Design DNA recipe model, unit parsing, strict validation, migrations, and canonical hashing."""

from __future__ import annotations

import copy
import hashlib
import json
import math
import re
from dataclasses import dataclass, field
from fractions import Fraction
from typing import Any

from mandala_core.constructions.uploaded import check_uploaded_motif
from mandala_core.manifest import ENGINE_VERSION, PRNG_VERSION, SCHEMA_VERSION
from mandala_core.prng import UINT32_MAX, validate_seed
from mandala_core.registry import (
    ALLOWED_BASE_SHAPES,
    MULTILAYER_SETTINGS_SCHEMA,
    PARAMETER_MAP,
    PARAMETER_REGISTRY,
    UPLOADED_CONSTRUCTION,
    get_default_envelope_options,
    get_default_locks,
    get_default_multilayer,
    get_default_parameters,
)

MM_PER_INCH = 25.4


def parse_length_to_mm(raw: str | float | int, default_unit: str = "mm") -> float:
    """Parse decimal mm, decimal inches, or fractional inches (e.g. '1/8', '1 1/4 in', '12"').

    Rejects non-finite, malformed, or unparseable strings with a clear ValueError.
    """
    if isinstance(raw, bool):
        raise ValueError("Boolean is not a valid numeric length")
    if isinstance(raw, (int, float)):
        val = float(raw)
        if not math.isfinite(val):
            raise ValueError("Length value must be finite")
        return val * MM_PER_INCH if default_unit == "in" else val

    text = str(raw).strip().lower()
    if not text:
        raise ValueError("Empty length value")

    unit = default_unit
    if text.endswith("mm"):
        unit = "mm"
        text = text[:-2].strip()
    elif text.endswith("cm"):
        unit = "cm"
        text = text[:-2].strip()
    elif text.endswith("in") or text.endswith('"') or text.endswith("inch") or text.endswith("inches"):
        unit = "in"
        text = re.sub(r'(inches|inch|in|")$', "", text).strip()

    # Handle mixed fraction like "1 1/8" or simple fraction "1/8"
    if "/" in text:
        parts = text.split()
        try:
            if len(parts) == 2:
                whole = float(parts[0])
                frac = float(Fraction(parts[1]))
                sign = -1.0 if whole < 0 else 1.0
                value = whole + sign * frac
            elif len(parts) == 1:
                value = float(Fraction(parts[0]))
            else:
                raise ValueError(f"Invalid fractional input: {raw!r}")
        except (ValueError, ZeroDivisionError) as exc:
            raise ValueError(f"Invalid fractional length {raw!r}: {exc}") from exc
    else:
        try:
            value = float(text)
        except ValueError as exc:
            raise ValueError(f"Invalid numeric length: {raw!r}") from exc

    if not math.isfinite(value):
        raise ValueError(f"Non-finite length value: {raw!r}")

    if unit == "in":
        return value * MM_PER_INCH
    if unit == "cm":
        return value * 10.0
    return value


class RecipeValidationError(ValueError):
    """Structured validation error with per-field explanations."""

    def __init__(self, message: str, field_errors: dict[str, str] | None = None) -> None:
        super().__init__(message)
        self.field_errors = field_errors or {}


@dataclass
class DesignRecipe:
    """Versioned Design DNA document for deterministic reproduction."""

    name: str = "Stella"
    schema_version: str = SCHEMA_VERSION
    engine_version: str = ENGINE_VERSION
    prng_version: str = PRNG_VERSION
    preset_id: str | None = "stella"
    parameters: dict[str, Any] = field(default_factory=get_default_parameters)
    locks: dict[str, bool] = field(default_factory=get_default_locks)
    envelope_options: dict[str, Any] = field(default_factory=get_default_envelope_options)
    multilayer: dict[str, Any] = field(default_factory=get_default_multilayer)
    layer_overrides: list[dict[str, Any]] = field(default_factory=list)
    ring_overrides: dict[str, dict[str, Any]] = field(default_factory=dict)
    algorithm_coefficients: dict[str, Any] = field(default_factory=dict)
    construction_tree: list[dict[str, Any]] = field(default_factory=list)
    ancestry: list[str] = field(default_factory=list)
    material_profile: dict[str, Any] = field(
        default_factory=lambda: {
            "name": "3.175 mm Baltic Birch (Uncalibrated)",
            "kerf_calibrated": False,
            "laser_speed_mm_s": None,
            "pierce_delay_s": None,
            "hourly_rate": None,
        }
    )
    export_profile: dict[str, Any] = field(
        default_factory=lambda: {
            "svg_stroke_width_mm": 0.2,
            "dxf_profile": "modern",
            "png_dpi": 300,
            "png_background": "transparent",
        }
    )
    ui_state: dict[str, Any] = field(default_factory=dict)

    def normalize_and_validate(self, strict_unknown: bool = True) -> DesignRecipe:
        """Validate all 80 parameters, cross-field constraints, and derived dimensions."""
        field_errors: dict[str, str] = {}
        defaults = get_default_parameters()

        if strict_unknown:
            unknown = set(self.parameters.keys()) - set(PARAMETER_MAP.keys())
            if unknown:
                for k in sorted(unknown):
                    field_errors[k] = f"Unknown parameter key '{k}' not in 80-parameter registry."

        normalized: dict[str, Any] = {}
        for spec in PARAMETER_REGISTRY:
            key = spec.key
            val = self.parameters.get(key, defaults[key])

            if spec.param_type == "enum":
                if not isinstance(val, str) or val not in spec.options:
                    if key == "global.base_shape":
                        field_errors[key] = (
                            f"Unsupported base shape '{val}'. Only the 5 standard shapes are permitted: "
                            f"{', '.join(ALLOWED_BASE_SHAPES)}."
                        )
                    else:
                        field_errors[key] = f"Invalid option '{val}'. Allowed: {', '.join(spec.options[:10])}..."
                else:
                    normalized[key] = val
            elif spec.param_type == "uint32":
                try:
                    normalized[key] = validate_seed(val)
                except ValueError as exc:
                    field_errors[key] = str(exc)
            elif spec.param_type == "int":
                if isinstance(val, bool) or not isinstance(val, int):
                    field_errors[key] = f"Expected integer for '{key}', got {type(val).__name__}."
                elif (spec.min_value is not None and val < spec.min_value) or (
                    spec.max_value is not None and val > spec.max_value
                ):
                    field_errors[key] = (
                        f"Value {val} out of legal domain [{spec.min_value}, {spec.max_value}] {spec.units}."
                    )
                else:
                    normalized[key] = int(val)
            elif spec.param_type == "float":
                if isinstance(val, bool) or not isinstance(val, (int, float)):
                    field_errors[key] = f"Expected number for '{key}', got {type(val).__name__}."
                else:
                    fval = float(val)
                    if not math.isfinite(fval):
                        field_errors[key] = f"Non-finite number for '{key}'."
                    elif (spec.min_value is not None and fval < spec.min_value) or (
                        spec.max_value is not None and fval > spec.max_value
                    ):
                        field_errors[key] = (
                            f"Value {fval} out of legal domain [{spec.min_value}, {spec.max_value}] {spec.units}."
                        )
                    else:
                        normalized[key] = round(fval, 6)

        if field_errors:
            raise RecipeValidationError(
                f"Recipe validation failed with {len(field_errors)} error(s).",
                field_errors=field_errors,
            )

        # Cross-parameter consistency: constrained shapes derive height & aspect_ratio
        shape = normalized["global.base_shape"]
        if shape != "rectangle":
            normalized["global.height_mm"] = normalized["global.width_mm"]
            normalized["global.aspect_ratio"] = 1.0
        else:
            w = normalized["global.width_mm"]
            h = normalized["global.height_mm"]
            normalized["global.aspect_ratio"] = round(w / max(h, 1e-6), 6)

        # Physical feasibility cross-checks
        frame_w = normalized["frame.material_width_mm"]
        min_dim = min(normalized["global.width_mm"], normalized["global.height_mm"])
        if frame_w * 2.5 >= min_dim:
            field_errors["frame.material_width_mm"] = (
                f"Frame width ({frame_w} mm) is too large for panel dimension ({min_dim} mm)."
            )
        if normalized["layout.central_opening_mm"] * 2.1 >= min_dim - 2 * frame_w:
            field_errors["layout.central_opening_mm"] = (
                "Central opening radius exceeds available interior panel space."
            )
        if normalized["mfg.kerf_compensation"] == "internal_engine" and normalized["mfg.kerf_mm"] < 0:
            field_errors["mfg.kerf_mm"] = "Kerf must be non-negative."

        if normalized["motif.primary"] == UPLOADED_CONSTRUCTION:
            problem = check_uploaded_motif(self.algorithm_coefficients.get("uploaded"))
            if problem:
                field_errors["motif.primary"] = problem

        # Validate saved designs and AI proposals against the same layer controls.
        for setting in MULTILAYER_SETTINGS_SCHEMA:
            key = setting["key"]
            value = self.multilayer.get(key, setting["default"])
            field = f"multilayer.{key}"
            if setting["type"] == "enum":
                if value not in setting["options"]:
                    field_errors[field] = f"Unknown option for {setting['label']}."
            elif (type(value) not in (int, float)
                  or (setting["type"] == "int" and type(value) is not int)
                  or not setting["min"] <= value <= setting["max"]):
                kind = "an integer" if setting["type"] == "int" else "a number"
                field_errors[field] = f"{setting['label']} must be {kind} from {setting['min']} to {setting['max']}."

        if field_errors:
            raise RecipeValidationError(
                f"Cross-parameter validation failed with {len(field_errors)} error(s).",
                field_errors=field_errors,
            )

        self.parameters = normalized
        # Ensure all 80 lock keys exist
        full_locks = get_default_locks()
        for k, v in self.locks.items():
            if k in full_locks:
                full_locks[k] = bool(v)
        self.locks = full_locks
        return self

    def geometry_payload(self) -> dict[str, Any]:
        """Return only geometry-affecting fields (excludes UI state and display names)."""
        return {
            "schema_version": self.schema_version,
            "engine_version": self.engine_version,
            "prng_version": self.prng_version,
            "preset_id": self.preset_id,
            "parameters": {k: self.parameters[k] for k in sorted(self.parameters)},
            # The usual outer shape is left out, so designs saved before this option keep their hash
            "envelope_options": {
                k: self.envelope_options[k]
                for k in sorted(self.envelope_options)
                if not (k == "outer_shape" and self.envelope_options[k] == "on")
            },
            "multilayer": {k: self.multilayer[k] for k in sorted(self.multilayer)},
            "layer_overrides": self.layer_overrides,
            "ring_overrides": self.ring_overrides,
            "algorithm_coefficients": {
                k: self.algorithm_coefficients[k] for k in sorted(self.algorithm_coefficients)
            },
            "construction_tree": self.construction_tree,
        }

    def recipe_hash(self) -> str:
        """Deterministic SHA-256 hash of geometry-affecting recipe state."""
        canonical = json.dumps(self.geometry_payload(), sort_keys=True, separators=(",", ":"))
        return hashlib.sha256(canonical.encode("utf-8")).hexdigest()

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "schema_version": self.schema_version,
            "engine_version": self.engine_version,
            "prng_version": self.prng_version,
            "preset_id": self.preset_id,
            "recipe_hash": self.recipe_hash(),
            "parameters": copy.deepcopy(self.parameters),
            "locks": copy.deepcopy(self.locks),
            "envelope_options": copy.deepcopy(self.envelope_options),
            "multilayer": copy.deepcopy(self.multilayer),
            "layer_overrides": copy.deepcopy(self.layer_overrides),
            "ring_overrides": copy.deepcopy(self.ring_overrides),
            "algorithm_coefficients": copy.deepcopy(self.algorithm_coefficients),
            "construction_tree": copy.deepcopy(self.construction_tree),
            "ancestry": list(self.ancestry),
            "material_profile": copy.deepcopy(self.material_profile),
            "export_profile": copy.deepcopy(self.export_profile),
            "ui_state": copy.deepcopy(self.ui_state),
        }

    def clone(self) -> DesignRecipe:
        return DesignRecipe.from_dict(self.to_dict())

    @classmethod
    def from_dict(cls, data: dict[str, Any], migrate: bool = True) -> DesignRecipe:
        """Load and optionally migrate a Design DNA dictionary."""
        raw = copy.deepcopy(data)
        version = raw.get("schema_version", SCHEMA_VERSION)
        if version != SCHEMA_VERSION:
            if not migrate:
                raise RecipeValidationError(
                    f"Unsupported recipe schema_version '{version}'. Expected '{SCHEMA_VERSION}'."
                )
            raw = migrate_recipe_dict(raw)

        defaults_ml = get_default_multilayer()
        layers = raw.get("multilayer", {})
        if not isinstance(layers, dict):
            raise RecipeValidationError("Invalid layer settings.", {"multilayer": "Expected an object."})
        defaults_ml.update(layers)
        defaults_env = get_default_envelope_options()
        defaults_env.update(raw.get("envelope_options", {}))

        recipe = cls(
            name=str(raw.get("name", "Untitled Mandala")),
            schema_version=SCHEMA_VERSION,
            engine_version=str(raw.get("engine_version", ENGINE_VERSION)),
            prng_version=str(raw.get("prng_version", PRNG_VERSION)),
            preset_id=raw.get("preset_id"),
            parameters=raw.get("parameters", get_default_parameters()),
            locks=raw.get("locks", get_default_locks()),
            envelope_options=defaults_env,
            multilayer=defaults_ml,
            layer_overrides=raw.get("layer_overrides", []),
            ring_overrides=raw.get("ring_overrides", {}),
            algorithm_coefficients=raw.get("algorithm_coefficients", {}),
            construction_tree=raw.get("construction_tree", []),
            ancestry=raw.get("ancestry", []),
            material_profile=raw.get(
                "material_profile",
                {
                    "name": "3.175 mm Baltic Birch (Uncalibrated)",
                    "kerf_calibrated": False,
                    "laser_speed_mm_s": None,
                    "pierce_delay_s": None,
                    "hourly_rate": None,
                },
            ),
            export_profile=raw.get(
                "export_profile",
                {
                    "svg_stroke_width_mm": 0.2,
                    "dxf_profile": "modern",
                    "png_dpi": 300,
                    "png_background": "transparent",
                },
            ),
            ui_state=raw.get("ui_state", {}),
        )
        return recipe.normalize_and_validate(strict_unknown=True)


_UNUSED_BEFORE_1_1: dict[str, Any] = {
    "symmetry.secondary_order": 0,
    "recursion.child_count": 2,
    "motif.corner_rounding_mm": 0.0,
    "motif.orientation": "radial",
    "layout.ring_spacing_mm": 0.0,
    "layout.ring_growth_ratio": 1.0,
    "layout.angular_shift_per_ring_deg": 0.0,
    "layout.distribution": "uniform",
    "curvature.tension": 0.5,
    "mfg.min_segment_length_mm": 0.0,
    "variation.scale_jitter": 0.0,
    "variation.rotation_jitter_deg": 0.0,
    "variation.secondary_probability": 0.0,
}


_UNUSED_BEFORE_1_2: dict[str, Any] = {
    "symmetry.reflection": "as_drawn",
    "symmetry.alternating_rotation_deg": 0.0,
    "interconnect.bridge_orientation": "symmetry_aware",
}


def migrate_recipe_dict(data: dict[str, Any]) -> dict[str, Any]:
    """Explicit schema migration from older Design DNA versions."""
    version = str(data.get("schema_version", "0.9.0"))
    migrated = copy.deepcopy(data)
    if version in ("0.9.0", "0.9.1"):
        # Legacy key rename example: shape -> global.base_shape
        params = migrated.setdefault("parameters", {})
        if "shape" in params and "global.base_shape" not in params:
            params["global.base_shape"] = params.pop("shape")
        if "width" in params and "global.width_mm" not in params:
            params["global.width_mm"] = params.pop("width")
        version = "1.0.0"
    if version == "1.0.0":
        # These settings were stored but never used before 1.1.0. Their neutral values keep the old drawing.
        params = migrated.setdefault("parameters", {})
        params.update(_UNUSED_BEFORE_1_1)
        rounding = float(params.get("interconnect.junction_rounding_mm", 0.8))
        params["mfg.min_internal_radius_mm"] = min(float(params.get("mfg.min_internal_radius_mm", 0.5)), rounding)
        version = "1.1.0"
    if version == "1.1.0":
        # The same for three settings that were first used in 1.2.0
        migrated.setdefault("parameters", {}).update(_UNUSED_BEFORE_1_2)
        migrated["schema_version"] = SCHEMA_VERSION
        migrated["engine_version"] = ENGINE_VERSION
        return migrated
    raise RecipeValidationError(
        f"Cannot migrate recipe from unknown schema_version '{version}' to '{SCHEMA_VERSION}'."
    )
