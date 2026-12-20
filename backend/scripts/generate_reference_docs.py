"""Write the reference pages in docs/ from the code, so they cannot drift from what the app does.

    cd backend && PYTHONPATH=. .venv/bin/python scripts/generate_reference_docs.py

Writes PARAMETER_DICTIONARY.md, CAPABILITY_MATRIX.md, PATTERN_GALLERY.md, PRESETS.md, API_REFERENCE.md, and the pictures in
docs/images/patterns and docs/images/presets. Takes about half a minute.
"""

from __future__ import annotations

import io
import json
import os
import re
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from typing import Any

from PIL import Image

from mandala_core.constructions import list_constructions
from mandala_core.exporters import export_png
from mandala_core.pipeline import run_pipeline
from mandala_core.presets import get_preset_recipe, list_presets
from mandala_core.registry import (
    ENVELOPE_OPTIONS_SCHEMA,
    FAMILY_LABELS,
    FAMILY_ORDER,
    MULTILAYER_SETTINGS_SCHEMA,
    PARAMETER_MAP,
    PARAMETER_REGISTRY,
    UPLOADED_CONSTRUCTION,
)

DOCS = Path(__file__).resolve().parent.parent.parent / "docs"
PICTURE_PX = 260
GENERATED = "*This page is generated from the code by `backend/scripts/generate_reference_docs.py`. Do not edit it by hand.*"

GROUPS = {
    "foundation": ("Foundation", "The patterns most presets are built on."),
    "circle_systems": ("Circle systems", "Circles that touch, overlap, or are nested."),
    "parametric_curves": ("Parametric curves", "Closed curves drawn from a formula."),
    "spiral_botanical": ("Spirals and plants", "Growth spirals, leaves, flowers, and branches."),
    "recursive_paths": ("Recursive paths", "Lines that replace each piece with a smaller copy of themselves."),
    "tilings": ("Tilings", "Shapes that cover the panel without gaps."),
    "ornament": ("Ornament", "Patterns from architecture and decorative art."),
    "non_euclidean_fields": ("Curved space and fields", "Hyperbolic geometry, waves, and simulated patterns."),
}
# Where a setting is used by every design, a list of patterns says nothing
COMMON_SHARE = 0.95
# Some settings are only read together with another one, so every pattern is also drawn with these symmetry types
SYMMETRY_PROBES = ("cyclic", "bilateral", "alternating_radial")
WITH_SECOND_PATTERN = {"symmetry.secondary_order", "symmetry.phase_deg", "variation.secondary_probability"}
FOR_LOOSE_PARTS = {"interconnect.required_connections"}
REMARKS = {
    "interconnect.bridge_orientation": "A bridge that would be blocked or much longer in this direction takes the shortest way instead.",
    "symmetry.reflection": "The number of repeats is measured in the drawing. Without repeats, or with an odd number, `whole_sector` makes the two "
    "halves of the panel mirror each other.",
    "symmetry.alternating_rotation_deg": "With an odd number of repeats, two neighbours stay as they are.",
    "interconnect.island_handling": "`auto_bridge` adds bridges, `remove_below_threshold` keeps only the largest piece, `report_only` and "
    "`suggest_bridges` leave the drawing as it is and report the loose parts.",
    "interconnect.required_connections": "From 2 on, every loose part larger than 25 mm² gets a second bridge on its other side.",
    "mfg.connectivity": "With `multiple_allowed`, loose parts no longer block the export. Use it for inlays.",
}


def _draw(preset_id: str) -> tuple[str, bytes, list[str], dict[str, Any]]:
    recipe = get_preset_recipe(preset_id)
    result = run_pipeline(recipe, draft=False)
    used = set(result.used_parameters)
    if preset_id.startswith("algo_"):
        for symmetry in SYMMETRY_PROBES:
            recipe.parameters["symmetry.type"] = symmetry
            used |= set(run_pipeline(recipe, draft=True).used_parameters)
    minx, miny, maxx, maxy = bounds = result.envelope.bounding_box_mm
    scale = PICTURE_PX * 2 / max(maxx - minx, maxy - miny)
    size = round((maxx - minx) * scale), round((maxy - miny) * scale)
    png = export_png(result.contours, bounds, background="white", custom_width_px=size[0], custom_height_px=size[1])
    small = Image.open(io.BytesIO(png)).convert("RGB").resize((size[0] // 2, size[1] // 2), Image.Resampling.LANCZOS)
    buf = io.BytesIO()
    small.quantize(16).save(buf, "PNG", optimize=True)
    report = result.validation
    facts = {
        "openings": report.opening_count,
        "cut_m": report.total_cut_length_mm / 1000,
        "width": result.envelope.width_mm,
        "height": result.envelope.height_mm,
    }
    return preset_id, buf.getvalue(), sorted(used), facts


def _cell(text: Any) -> str:
    """Text that is safe inside a Markdown table."""
    return " ".join(str(text).split()).replace("|", "\\|").replace("<", "&lt;")


def _anchor(heading: str) -> str:
    """The link GitHub gives a heading."""
    return re.sub(r"[^\w\- ]", "", heading.lower()).replace(" ", "-")


def _limits(spec: dict[str, Any], unit: str = "") -> str:
    if spec.get("type") == "uint32":
        return "0 to 4294967295"
    if spec.get("options"):
        return ", ".join(f"`{o}`" for o in spec["options"])
    return f"{spec['min']:g} to {spec['max']:g}{unit}"


def _unit(units: str) -> str:
    return {"none": "", "count": "", "ratio": "", "levels": "", "layers": "", "deg": "°", "%": " %"}.get(units, f" {units}")


def _dependency(dep: str) -> str:
    for sign, word in (("!=", "is not"), ("==", "is"), (">", "is above")):
        if sign in dep:
            key, value = dep.split(sign)
            return f"**{PARAMETER_MAP[key].label}** {word} `{value}`"
    return f"`{dep}`"


def write_parameters(used: dict[str, list[str]], names: dict[str, str]) -> None:
    lines = [
        "# Parameter Dictionary",
        "",
        GENERATED,
        "",
        "Every design is described by exactly 80 settings in 10 families, and a few more settings for layers and the outer shape. "
        "The *key* is the name used in recipe files and in the API.",
        "",
        "**How to read this page**",
        "",
        "- *Essential* settings are shown in the short list of the app. All others are under **All 80**.",
        "- *Locked at first* means that Surprise Me, Vary, Evolve, and the AI leave the setting alone until you open its lock.",
        "- *Used by* was measured: each pattern was drawn with its test preset and several symmetry types while the engine noted which "
        "settings it read. The app shows the same for the design on the canvas.",
        "",
        "**Families:** " + " · ".join(f"[{FAMILY_LABELS[f]}](#{_anchor(FAMILY_LABELS[f])})" for f in FAMILY_ORDER)
        + " · [Layers](#layers) · [Outer shape and layout](#outer-shape-and-layout)",
        "",
    ]
    for family in FAMILY_ORDER:
        lines += [f"## {FAMILY_LABELS[family]}", ""]
        for p in (p for p in PARAMETER_REGISTRY if p.family == family):
            spec = p.to_dict()
            unit = _unit(p.units)
            lines += [f"### {p.label}", "", f"`{p.key}` — {p.help}", ""]
            if p.key in ("motif.primary", "motif.secondary"):
                also = " and `none`" if p.key == "motif.secondary" else ""
                lines.append(f"- **Values:** the patterns in the [Pattern Gallery](PATTERN_GALLERY.md){also}")
            else:
                step = f", in steps of {p.step:g}" if p.step and not p.options and p.param_type != "uint32" else ""
                lines.append(f"- **Values:** {_limits(spec, unit)}{step}")
            lines.append(f"- **Default:** `{p.default}`{unit}")
            marks = [w for on, w in ((p.essential, "essential"), (p.default_locked, "locked at first")) if on]
            if marks:
                lines.append(f"- **In the app:** {', '.join(marks)}")
            if p.dependencies:
                lines.append(f"- **Only active when** {' and '.join(_dependency(d) for d in p.dependencies)}")
            users = [c for c, keys in used.items() if p.key in keys]
            if p.key == "global.aspect_ratio":
                users = list(used)
            if p.key in WITH_SECOND_PATTERN:
                also = f", and {', '.join(names[c] for c in users)}" if users else ""
                who = f"every design with a secondary construction{also}"
            elif p.key == "interconnect.bridge_orientation":
                who = "designs with support bars (**Bridge count** above 0) or loose parts"
            elif p.key in FOR_LOOSE_PARTS:
                who = "designs with loose parts"
            elif not users:
                who = "no pattern at present. The value is stored, but it does not change the drawing"
            elif len(users) >= COMMON_SHARE * len(used):
                who = "every design"
            elif len(users) > 12:
                who = f"{len(users)} of {len(used)} patterns, for example {', '.join(names[c] for c in users[:5])}"
            else:
                who = ", ".join(names[c] for c in users)
            if p.key in REMARKS:
                lines.append(f"- **Note:** {REMARKS[p.key]}")
            if p.key == "global.aspect_ratio":
                lines.append("- **Note:** It follows from width and height. Changing it changes the height.")
            else:
                lines.append(f"- **Used by:** {who}")
            lines.append("")
    lines += [
        "## Layers",
        "",
        "Stored under `multilayer` in the recipe and set in the **Layers** tab. What they do is explained in [Layers](LAYERS.md).",
        "",
        "| Key | Meaning | Values | Default |",
        "|---|---|---|---|",
    ]
    for s in MULTILAYER_SETTINGS_SCHEMA:
        note = " *(stored in old designs, has no effect)*" if s.get("unused") else ""
        lines.append(f"| `{s['key']}` | {s['label']}{note} | {_limits(s, _unit(s.get('units', 'none')))} | `{s['default']}` |")
    lines += [
        "",
        "## Outer shape and layout",
        "",
        "Stored under `envelope_options` in the recipe. They are at the top and at the bottom of the left panel.",
        "",
        "| Key | Meaning | Values | Default |",
        "|---|---|---|---|",
    ]
    for s in ENVELOPE_OPTIONS_SCHEMA:
        note = " *(stored in old designs, has no effect)*" if s.get("unused") else ""
        lines.append(f"| `{s['key']}` | {s['label']}{note} | {_limits(s)} | `{s['default']}` |")
    (DOCS / "PARAMETER_DICTIONARY.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def write_patterns(constructions: list[dict[str, Any]], used: dict[str, list[str]]) -> None:
    common = {k for k in PARAMETER_MAP if sum(k in keys for keys in used.values()) >= COMMON_SHARE * len(used)}
    lines = [
        "# Pattern Gallery",
        "",
        GENERATED,
        "",
        f"All {len(constructions)} patterns for **Primary construction**. Most of them can also be the **Secondary construction**, which "
        "fills the middle of the panel. Each picture shows the pattern with its test preset; the settings change it a lot.",
        "",
        "*Settings that shape it* lists what the pattern reads besides the settings every design uses, such as size, frame, rib width, and "
        "the laser limits. They are explained in the [Parameter Dictionary](PARAMETER_DICTIONARY.md).",
        "",
        "**Groups:** " + " · ".join(f"[{title}](#{_anchor(title)})" for title, _ in GROUPS.values()),
        "",
    ]
    for group, (title, about) in GROUPS.items():
        lines += [f"## {title}", "", about, "", "| Pattern | |", "|---|---|"]
        for c in (c for c in constructions if c["group"] == group):
            own = [PARAMETER_MAP[k].label for k in PARAMETER_MAP if k in used[c["id"]] and k not in common and not k.startswith("frame.")]
            about_it = [
                f"**{_cell(c['name'])}**",
                f"`{c['id']}`",
                f"*Mathematics:* {_cell(c['equation_ref'])}",
                f"*Symmetry:* {_cell(c['expected_symmetry'])}",
                f"*Settings that shape it:* {_cell(', '.join(own)) or 'only the common ones'}",
            ]
            lines.append(f"| <img src=\"images/patterns/{c['id']}.png\" width=\"200\" alt=\"{_cell(c['name'])}\"> | {'<br>'.join(about_it)} |")
        lines.append("")
    lines += [
        "## Uploaded motif",
        "",
        f"`{UPLOADED_CONSTRUCTION}` is not in the list of patterns. **Upload Design** uses it for a motif that was copied from a picture: one "
        "repeating sector is stored in the recipe, and the engine repeats it. See [Recreating a Design](UPLOAD_DESIGN.md).",
    ]
    (DOCS / "PATTERN_GALLERY.md").write_text("\n".join(lines) + "\n", encoding="utf-8")

    table = [
        "# Construction Capability Matrix",
        "",
        GENERATED,
        "",
        f"{len(constructions)} constructions: {sum(c['tier'] == 'foundation' for c in constructions)} foundation and "
        f"{sum(c['tier'] == 'extended' for c in constructions)} extended. With pictures: [Pattern Gallery](PATTERN_GALLERY.md).",
        "",
        "*Roles* says what a construction was designed for. *Weight* is its share in the workload estimate that keeps a design from "
        "becoming too heavy to calculate.",
        "",
        "| ID | Name | Tier | Group | Symmetry | Roles | Weight | Grows until | Equation or algorithm |",
        "|---|---|---|---|---|---|---:|---|---|",
    ]
    for c in constructions:
        row = [f"`{c['id']}`", c["name"], c["tier"], GROUPS[c["group"]][0], c["expected_symmetry"], ", ".join(c["roles"]).replace("_", " ")]
        row += [f"{c['complexity_weight']:g}", c["stopping_rule"], c["equation_ref"]]
        table.append("| " + " | ".join(_cell(v) for v in row) + " |")
    (DOCS / "CAPABILITY_MATRIX.md").write_text("\n".join(table) + "\n", encoding="utf-8")


def write_presets(presets: list[dict[str, Any]], facts: dict[str, dict[str, Any]], names: dict[str, str]) -> None:
    lines = [
        "# Presets",
        "",
        GENERATED,
        "",
        f"The {len(presets)} designs in the preset list of the top bar. Numbers are for the stored size. The app opens a preset as large as "
        "your laser bed allows, and its ribs grow with it.",
        "",
        "Over the API and the command line, every pattern also has a test preset named `algo_` and its ID, for example "
        "`algo_compass_rosette`.",
        "",
    ]
    for shape in dict.fromkeys(p["shape"] for p in presets):
        lines += [f"## {shape.capitalize()}", "", "| Preset | |", "|---|---|"]
        for p in (p for p in presets if p["shape"] == shape):
            f, params = facts[p["id"]], get_preset_recipe(p["id"]).parameters
            second = f" with {names[params['motif.secondary']]}" if params["motif.secondary"] != "none" else ""
            size = f"Ø {f['width']:.1f} mm" if shape == "circle" else f"{f['width']:.1f} × {f['height']:.1f} mm"
            about_it = [
                f"**{_cell(p['name'])}**",
                f"`{p['id']}`",
                _cell(p["description"]),
                f"*Pattern:* {_cell(names[params['motif.primary']] + second)}",
                f"*Size:* {size}, {f['openings']} openings, {f['cut_m']:.1f} m of cuts"
                + (f" on the front one of {p['layer_count']} layers" if p["layer_count"] > 1 else ""),
            ]
            lines.append(f"| <img src=\"images/presets/{p['id']}.png\" width=\"200\" alt=\"{_cell(p['name'])}\"> | {'<br>'.join(about_it)} |")
        lines.append("")
    (DOCS / "PRESETS.md").write_text("\n".join(lines), encoding="utf-8")


# --- API -------------------------------------------------------------------------------------------------------------


def _type(schema: dict[str, Any]) -> str:
    """A schema in a few words."""
    if "$ref" in schema:
        name = schema["$ref"].rpartition("/")[2]
        return f"[{name}](#{_anchor(name)})"
    if "anyOf" in schema:
        return " or ".join(_type(s) for s in schema["anyOf"])
    if "enum" in schema:
        return ", ".join(f"`{v}`" for v in schema["enum"])
    if "const" in schema:
        return f"`{schema['const']}`"
    if schema.get("type") == "array":
        return f"list of {_type(schema.get('items', {}))}"
    if schema.get("contentMediaType") or schema.get("format") == "binary":
        return "file"
    return {"integer": "whole number", "string": "text", "boolean": "true or false", "object": "object", "null": "null"}.get(
        schema.get("type", ""), schema.get("type", "any value")
    )


def _bounds(schema: dict[str, Any]) -> str:
    parts = [schema, *schema.get("anyOf", [])]
    found = {k: s[k] for s in parts for k in ("minimum", "maximum", "minLength", "maxLength", "minItems", "maxItems") if k in s}
    said = []
    for low, high, what in (("minimum", "maximum", ""), ("minLength", "maxLength", " characters"), ("minItems", "maxItems", " entries")):
        if low in found and high in found:
            said.append(f"{found[low]:g} to {found[high]:g}{what}")
        elif low in found:
            said.append(f"at least {found[low]:g}{what}")
        elif high in found:
            said.append(f"at most {found[high]:g}{what}")
    return f" ({'; '.join(said)})" if said else ""


def _fields(schema: dict[str, Any], with_default: bool) -> list[str]:
    required = set(schema.get("required", []))
    lines = ["| Field | Type | " + ("Default | " if with_default else "") + "Meaning |", "|---|---|" + ("---|" if with_default else "") + "---|"]
    for name, field in schema.get("properties", {}).items():
        default = "required" if name in required else f"`{json.dumps(field['default'])}`" if field.get("default") is not None else "empty"
        middle = f"{_cell(default)} | " if with_default else ""
        lines.append(f"| `{name}` | {_type(field)}{_bounds(field)} | {middle}{_cell(field.get('description', ''))} |")
    return lines


def write_api(openapi: dict[str, Any]) -> None:
    schemas = openapi["components"]["schemas"]
    tags: dict[str, list[tuple[str, str, dict[str, Any]]]] = {}
    for path, methods in openapi["paths"].items():
        for method, op in methods.items():
            tags.setdefault(op["tags"][0], []).append((method.upper(), path, op))
    titles = {"ai": "AI", "reverse-engineer": "Upload Design"}
    lines = [
        "# API Reference",
        "",
        GENERATED,
        "",
        "Every function of the app is available over HTTP. Start with the [API Guide](API_GUIDE.md) for examples. The running app has an "
        "interactive version of this page at `/docs` and the OpenAPI document at `/openapi.json`.",
        "",
        "| Method | Address | What it does |",
        "|---|---|---|",
    ]
    for ops in tags.values():
        lines += [f"| {m} | [`{path}`](#{_anchor(f'{m} {path}')}) | {_cell(op['summary'])} |" for m, path, op in ops]
    lines.append("")
    bodies: list[str] = []
    for tag, ops in tags.items():
        lines += [f"## {titles.get(tag, tag.capitalize())}", ""]
        for method, path, op in ops:
            lines += [f"### {method} {path}", "", f"**{op['summary']}.** {' '.join(op['description'].split())}", ""]
            if op.get("parameters"):
                lines += ["| Parameter | Where | Type | Default | Meaning |", "|---|---|---|---|---|"]
                for p in op["parameters"]:
                    s = p["schema"]
                    default = "required" if p.get("required") else f"`{json.dumps(s['default'])}`" if s.get("default") is not None else "empty"
                    about = _cell(p.get("description") or s.get("description") or "Identifier from an earlier answer.")
                    lines.append(f"| `{p['name']}` | {p['in']} | {_type(s)}{_bounds(s)} | {default} | {about} |")
                lines.append("")
            for kind, content in op.get("requestBody", {}).get("content", {}).items():
                name = content["schema"].get("$ref", content["schema"].get("allOf", [{}])[0].get("$ref", "")).rpartition("/")[2]
                lines += [f"Body (`{kind}`):", "", *_fields(schemas[name], with_default=True), ""]
            answers = []
            for status, answer in op["responses"].items():
                content = answer.get("content", {}).get("application/json", {}).get("schema", {})
                name = content.get("$ref", "").rpartition("/")[2]
                if status.startswith("2"):
                    if name and name not in bodies:
                        bodies.append(name)
                    answers.append(f"| {status} | {_type(content) if name else 'See the description.'} |")
                elif name != "HTTPValidationError":
                    answers.append(f"| {status} | {_cell(answer['description'])} |")
            lines += ["| Status | Answer |", "|---|---|", *answers, ""]
    lines += ["## Answers", "", "The objects that the addresses above return.", ""]
    for name in bodies:  # grows while it is walked through: objects inside objects
        found = re.findall(r'"#/components/schemas/(\w+)"', json.dumps(schemas[name]))
        bodies += [n for n in dict.fromkeys(found) if n not in bodies]
        lines += [f"### {name}", "", *_fields(schemas[name], with_default=False), ""]
    lines += ["### ErrorBody", "", "Returned with every error the app raises itself.", "", *_fields(schemas["ErrorBody"], with_default=False)]
    (DOCS / "API_REFERENCE.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def openapi_document() -> dict[str, Any]:
    from mandala_api.main import app

    return app.openapi()


def main() -> None:
    constructions = list_constructions()
    names = {c["id"]: c["name"] for c in constructions}
    presets = list_presets(include_algorithm_presets=False)
    ids = [p["id"] for p in presets] + [f"algo_{c['id']}" for c in constructions]
    for folder in ("patterns", "presets"):
        (DOCS / "images" / folder).mkdir(parents=True, exist_ok=True)
    used: dict[str, list[str]] = {}
    facts: dict[str, dict[str, Any]] = {}
    with ProcessPoolExecutor(max(1, min(12, (os.cpu_count() or 2) - 2))) as pool:
        for preset_id, png, keys, numbers in pool.map(_draw, ids):
            if preset_id.startswith("algo_"):
                used[preset_id.removeprefix("algo_")] = keys
                (DOCS / "images" / "patterns" / f"{preset_id.removeprefix('algo_')}.png").write_bytes(png)
            else:
                facts[preset_id] = numbers
                (DOCS / "images" / "presets" / f"{preset_id}.png").write_bytes(png)
    write_parameters(used, names)
    write_patterns(constructions, used)
    write_presets(presets, facts, names)
    write_api(openapi_document())
    print(f"Wrote 5 pages and {len(ids)} pictures to {DOCS}")


if __name__ == "__main__":
    main()
