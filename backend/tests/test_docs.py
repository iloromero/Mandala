"""The documentation is complete and its links work."""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

from mandala_api.main import app
from mandala_core.constructions import list_constructions
from mandala_core.presets import list_presets
from mandala_core.registry import ENVELOPE_OPTIONS_SCHEMA, MULTILAYER_SETTINGS_SCHEMA, PARAMETER_REGISTRY

ROOT = Path(__file__).resolve().parent.parent.parent
DOCS = ROOT / "docs"
PAGES = sorted([ROOT / "README.md", *DOCS.glob("*.md")])


def _text(page: Path) -> str:
    """A page without its code blocks."""
    return re.sub(r"^```.*?^```", "", page.read_text(encoding="utf-8"), flags=re.MULTILINE | re.DOTALL)


def _anchors(page: Path) -> set[str]:
    """Link targets that GitHub makes from the headings of a page."""
    found: dict[str, int] = {}
    anchors = set()
    for heading in re.findall(r"^#{1,6} (.+)$", _text(page), flags=re.MULTILINE):
        plain = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", heading).replace("`", "").strip().lower()
        slug = re.sub(r"[^\w\- ]", "", plain).replace(" ", "-")
        anchors.add(f"{slug}-{found[slug]}" if slug in found else slug)
        found[slug] = found.get(slug, 0) + 1
    return anchors


@pytest.mark.parametrize("page", PAGES, ids=lambda p: p.name)
def test_links_and_pictures_exist(page: Path):
    text = _text(page)
    targets = re.findall(r"\]\(([^)\s]+)\)", text) + re.findall(r"src=\"([^\"]+)\"", text)
    broken = []
    for target in targets:
        if re.match(r"(https?|mailto):", target):
            continue
        path, _, anchor = target.partition("#")
        file = (page.parent / path).resolve() if path else page
        if not file.exists() or (anchor and file.suffix == ".md" and anchor not in _anchors(file)):
            broken.append(target)
    assert not broken


def test_every_page_is_listed_in_the_docs_hub():
    hub = (DOCS / "README.md").read_text(encoding="utf-8")
    assert [p.name for p in DOCS.glob("*.md") if p.name != "README.md" and f"]({p.name})" not in hub] == []


def test_reference_pages_cover_everything():
    """Fails after adding a setting, pattern, preset, or address: run scripts/generate_reference_docs.py again."""
    settings = (DOCS / "PARAMETER_DICTIONARY.md").read_text(encoding="utf-8")
    for p in PARAMETER_REGISTRY:
        assert f"`{p.key}` — {p.help}" in settings
    for s in (*MULTILAYER_SETTINGS_SCHEMA, *ENVELOPE_OPTIONS_SCHEMA):
        assert f"| `{s['key']}` |" in settings
    patterns = (DOCS / "PATTERN_GALLERY.md").read_text(encoding="utf-8")
    matrix = (DOCS / "CAPABILITY_MATRIX.md").read_text(encoding="utf-8")
    for c in list_constructions():
        assert f"`{c['id']}`" in patterns and f"`{c['id']}`" in matrix
    presets = (DOCS / "PRESETS.md").read_text(encoding="utf-8")
    for preset in list_presets(include_algorithm_presets=False):
        assert f"`{preset['id']}`" in presets


def test_api_reference_covers_every_address_and_field():
    reference = (DOCS / "API_REFERENCE.md").read_text(encoding="utf-8")
    openapi = app.openapi()
    for path, methods in openapi["paths"].items():
        for method, op in methods.items():
            assert f"### {method.upper()} {path}\n" in reference
            for p in op.get("parameters", []):
                assert f"| `{p['name']}` | {p['in']} |" in reference
    for name in ("RecipeRequest", "ExportRequest", "NameDesignRequest", "Body_start_reverse_engineer", "DiscoveredServer", "ListModelsResponse"):
        for field in openapi["components"]["schemas"][name]["properties"]:
            assert f"| `{field}` |" in reference, (name, field)


def test_example_recipe_in_the_documentation_works():
    from mandala_core.pipeline import run_pipeline
    from mandala_core.recipe import DesignRecipe

    page = (DOCS / "RECIPE_FORMAT.md").read_text(encoding="utf-8")
    example = re.search(r"```json\n(\{\n  \"name\".*?)\n```", page, flags=re.DOTALL)
    assert example
    assert run_pipeline(DesignRecipe.from_dict(json.loads(example.group(1)))).validation.export_allowed
