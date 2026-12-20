"""Names for recreated designs that describe their geometry.

A vision model looks at the drawing together with facts from the engine. Without a model, or when it fails, the name
is built from the facts alone, so a design always gets a usable name.
"""

from __future__ import annotations

import base64
import json
import re
from collections.abc import Iterable
from dataclasses import dataclass, field
from typing import Any

import httpx

from mandala_core.constructions import ensure_constructions_loaded
from mandala_core.constructions.base import CONSTRUCTION_REGISTRY
from mandala_core.constructions.uploaded import UPLOADED_ID
from mandala_core.exporters import export_png
from mandala_core.pipeline import run_pipeline
from mandala_core.recipe import DesignRecipe

OLLAMA_URL = "http://127.0.0.1:11434"
PICTURE_PX = 768
MAX_NAME_CHARS = 60
MAX_NAME_WORDS = 5
ALTERNATIVES = 5

FOLDS = {
    2: "Twofold", 3: "Threefold", 4: "Fourfold", 5: "Fivefold", 6: "Sixfold", 7: "Sevenfold", 8: "Eightfold", 9: "Ninefold",
    10: "Tenfold", 11: "Elevenfold", 12: "Twelvefold", 16: "Sixteenfold", 18: "Eighteenfold", 20: "Twentyfold", 24: "Twenty-Four-Fold",
}  # fmt: skip

PROMPT = """Analyze the attached geometric artwork and propose distinctive names that reflect its underlying geometry, mathematical structure, symmetry, and visual character. Black is material, white is cut out.

Naming principles:
1. Identify the dominant geometric characteristics, including rotational symmetry, concentric structures, radial patterns, tessellations, interlocking curves, recursive elements, and repeating motifs.
2. Draw inspiration from mathematics, geometry, architecture, nature, and classical ornamental design.
3. Prefer concise, elegant names of 2-4 words that evoke the design's geometry and visual identity.
4. Use precise geometric terminology where appropriate, such as radial, rosette, filigree, lattice, vortex, spiral, fractal, harmonic, concentric, interlace, or tessellation.
5. Avoid generic, overly poetic, mystical, or arbitrary names.
6. Do not claim mathematical properties, such as fractal structure, Fibonacci relationships, or exact symmetry orders, unless supported by the visible geometry or the measured facts.
7. Favor names that would work as distinctive titles in a collection of mathematical mandalas, geometric artwork, or laser-cut designs.

The user message lists facts measured by the geometry engine. They are reliable: never contradict them, also when the picture seems to show something else. Do not add theorems, people, or origins that the facts do not name.
Write English in plain words. Names hold words only: no digits, symbols, or notation such as D8 or C4.
Prioritize names that are memorable, geometrically meaningful, and distinctive enough to identify individual designs within a large collection.

Answer with one JSON object and nothing else:
{"recommended_name": "your strongest choice",
 "geometric_rationale": "one sentence explaining how the name reflects the design",
 "alternative_names": ["five additional names, each emphasizing a different geometric characteristic"],
 "technical_classification": "one or two sentences on the underlying geometric structure, distinguishing observable features from inferred mathematical construction"}"""

ANSWER_SCHEMA = {
    "type": "object",
    "properties": {
        "recommended_name": {"type": "string"},
        "geometric_rationale": {"type": "string"},
        "alternative_names": {"type": "array", "items": {"type": "string"}, "minItems": ALTERNATIVES, "maxItems": ALTERNATIVES},
        "technical_classification": {"type": "string"},
    },
    "required": ["recommended_name", "geometric_rationale", "alternative_names", "technical_classification"],
}


@dataclass
class DesignNames:
    """A name, its reasons, and other names to choose from."""

    name: str
    alternatives: list[str] = field(default_factory=list)
    rationale: str = ""
    classification: str = ""


class NamingError(ValueError):
    """The model's answer holds no usable name."""


def _repeats(recipe: DesignRecipe) -> list[int]:
    """Repeats around the centre, from the middle outwards; empty when the engine does not know them."""
    order = int(recipe.parameters["symmetry.order"])
    if recipe.parameters["motif.primary"] == UPLOADED_ID:
        data = recipe.algorithm_coefficients.get("uploaded") or {}
        base = int(data.get("order", 1))
        if base < 2:
            return [1]
        zones = data.get("zones") or [{"order": base}]
        return [max(1, round(int(z["order"]) * order / base)) if int(z["order"]) > 1 else 1 for z in zones]
    spec = CONSTRUCTION_REGISTRY.get(recipe.parameters["motif.primary"])
    return [order] if spec and spec.expected_symmetry == "Dihedral D_n" else []


def _plain_title(construction_name: str) -> str:
    """Construction name without nicknames and notation: 'Penrose P2/P3 Tiling' becomes 'Penrose Tiling'."""
    title = re.sub(r"\(.*?\)", "", construction_name)
    return " ".join(w for w in title.split() if not any(ch.isdigit() for ch in w))


def _own_symmetry(expected: str) -> str:
    """The fixed symmetry of a construction in words: 'Dihedral D_5 / D_10' becomes 'Its units repeat 5 or 10 times.'"""
    orders = [n for n in re.findall(r"[CD]_(\d+)", expected) if int(n) > 1]
    return f" Its units repeat {' or '.join(orders)} times around their centre." if orders else ""


def builtin_names(recipe: DesignRecipe) -> DesignNames:
    """Name a design from its recipe alone."""
    ensure_constructions_loaded()
    p = recipe.parameters
    shape = str(p["global.base_shape"]).capitalize()
    repeats = _repeats(recipe)
    main = max(repeats, default=0)
    fold = FOLDS.get(main, "Radial" if main > 1 else "")
    if p["motif.primary"] != UPLOADED_ID:
        title = _plain_title(CONSTRUCTION_REGISTRY[p["motif.primary"]].name)
        title = re.split(r" [&/] ", title)[0]
        names = [f"{fold} {title}", f"{shape} {title}", f"{title} Panel", f"{title} Tracery", f"{title} Filigree", f"Framed {title}"]
        classification = f"{_plain_title(CONSTRUCTION_REGISTRY[p['motif.primary']].name)} in a {shape.lower()} frame."
    elif main > 1:
        woven = bool((recipe.algorithm_coefficients.get("uploaded") or {}).get("weave"))
        nouns = ["Interlace"] if woven else []
        nouns += ["Concentric Rosette"] if len(set(repeats)) > 1 else []
        nouns += ["Filigree Rosette", "Radial Tracery", f"{shape} Rosette", "Openwork", "Radial Filigree", "Rosette Panel"]
        names = [f"{fold} {noun}" if fold != "Radial" else f"Radial {noun.replace('Radial ', '')}" for noun in nouns]
        classification = f"A motif that repeats {main} times around the centre of a {shape.lower()} frame."
    else:
        names = [f"{shape} {noun}" for noun in ("Filigree Panel", "Tracery", "Openwork", "Ornament", "Fretwork", "Filigree")]
        classification = f"A motif without an exact rotational repeat in a {shape.lower()} frame."
    names = [" ".join(n.split()) for n in names if len(n.split()) > 1]
    return DesignNames(names[0], names[1 : ALTERNATIVES + 1], "Built from the measured shape, repeats, and construction.", classification)


def geometry_facts(recipe: DesignRecipe) -> str:
    """What the engine knows about a design, as plain text for the model."""
    ensure_constructions_loaded()
    p = recipe.parameters
    repeats = _repeats(recipe)
    facts = [f"Outer frame: {p['global.base_shape']}."]
    if repeats == [1]:
        facts.append("The motif has no exact rotational repeat.")
    elif len(set(repeats)) > 1:
        facts.append(f"Concentric zones with different rotational repeats, from the centre outwards: {', '.join(map(str, repeats))}.")
    elif repeats:
        facts.append(f"The motif repeats {repeats[0]} times around the centre.")
    for key, role in (("motif.primary", "Main"), ("motif.secondary", "Second")):
        spec = CONSTRUCTION_REGISTRY.get(str(p[key]))
        if spec and spec.id != UPLOADED_ID:
            facts.append(f"{role} mathematical construction: {_plain_title(spec.name)}.{_own_symmetry(spec.expected_symmetry)}")
    if p["motif.primary"] == UPLOADED_ID:
        facts.append("The motif was traced from a picture, so its mathematical construction is unknown.")
        if (recipe.algorithm_coefficients.get("uploaded") or {}).get("weave"):
            facts.append("Its bands pass over and under each other.")
    return "\n".join(facts)


def draw_picture(recipe: DesignRecipe) -> bytes:
    """Draw the design as a PNG, material black on white."""
    result = run_pipeline(recipe, draft=False)
    minx, miny, maxx, maxy = bounds = result.envelope.bounding_box_mm
    width, height = maxx - minx, maxy - miny
    scale = PICTURE_PX / max(width, height)
    return export_png(
        result.contours,
        bounds,
        background="white",
        fill_color="#000000",
        custom_width_px=max(16, round(width * scale)),
        custom_height_px=max(16, round(height * scale)),
    )


async def _can_see(client: httpx.AsyncClient, base_url: str, model: str) -> bool:
    res = await client.post(f"{base_url}/api/show", json={"model": model})
    res.raise_for_status()
    return {"vision", "completion"} <= set(res.json().get("capabilities") or [])


async def find_loaded_vision_model() -> str | None:
    """Name of a vision model that the local Ollama already holds in memory, or None.

    Only loaded models count: loading another one could push a model out that something else is using.
    """
    try:
        async with httpx.AsyncClient(timeout=3.0) as client:
            res = await client.get(f"{OLLAMA_URL}/api/ps")
            res.raise_for_status()
            for model in res.json().get("models") or []:
                if await _can_see(client, OLLAMA_URL, model["name"]):
                    return str(model["name"])
    except (httpx.HTTPError, ValueError, KeyError):
        pass
    return None


async def ask_model(
    provider: str, endpoint_url: str, model: str, facts: str, picture: bytes, api_key: str | None = None, timeout_s: float = 60.0
) -> DesignNames:
    """Ask a model for names. A model that cannot read pictures gets the facts only."""
    image = base64.b64encode(picture).decode("ascii")
    async with httpx.AsyncClient(timeout=timeout_s) as client:
        if provider == "ollama":
            user: dict[str, Any] = {"role": "user", "content": facts}
            if await _can_see(client, endpoint_url.split("/api/")[0], model):
                user["images"] = [image]
            body = {"model": model, "stream": False, "think": False, "format": ANSWER_SCHEMA}
            res = await client.post(endpoint_url, json={**body, "messages": [{"role": "system", "content": PROMPT}, user]})
            res.raise_for_status()
            return read_answer(res.json()["message"]["content"])

        headers = {"Authorization": f"Bearer {api_key}"} if api_key else {}
        with_picture = [
            {"type": "text", "text": facts},
            {"type": "image_url", "image_url": {"url": f"data:image/png;base64,{image}"}},
        ]
        for content in (with_picture, facts):
            messages = [{"role": "system", "content": PROMPT}, {"role": "user", "content": content}]
            body = {"model": model, "response_format": {"type": "json_object"}, "messages": messages}
            res = await client.post(endpoint_url, headers=headers, json=body)
            if res.status_code not in (400, 415, 422, 500):  # how servers answer a picture they cannot read
                break
        res.raise_for_status()
        return read_answer(res.json()["choices"][0]["message"]["content"])


def _clean_name(raw: Any) -> str:
    """One name without decoration, or an empty string when it is not usable."""
    name = " ".join(re.sub(r"[^\w\s'’&-]", " ", str(raw)).split()).strip("-&' ")
    usable = 2 < len(name) <= MAX_NAME_CHARS and len(name.split()) <= MAX_NAME_WORDS and not any(ch.isdigit() for ch in name)
    return name if usable else ""


def read_answer(text: Any) -> DesignNames:
    """Read the model's JSON and keep only usable, different names."""
    start, end = str(text).find("{"), str(text).rfind("}")
    try:
        data = json.loads(str(text)[start : end + 1])
    except json.JSONDecodeError as exc:
        raise NamingError("The model did not answer in the expected form.") from exc
    more = data.get("alternative_names")
    names: dict[str, str] = {}
    for raw in [data.get("recommended_name"), *(more if isinstance(more, list) else [])]:
        if raw and (name := _clean_name(raw)):
            names.setdefault(name.casefold(), name)
    if not names:
        raise NamingError("The model gave no usable name.")
    first, *others = names.values()
    said = [" ".join(str(data.get(key) or "").split())[:600] for key in ("geometric_rationale", "technical_classification")]
    return DesignNames(first, others[:ALTERNATIVES], *said)


def make_unique(names: DesignNames, taken: Iterable[str]) -> DesignNames:
    """Put a name first that no saved design has; number it when all of them are taken."""
    used = {t.strip().casefold() for t in taken}
    everything = [names.name, *names.alternatives]
    free = [n for n in everything if n.casefold() not in used]
    if not free:
        number = 2
        while f"{names.name} {number}".casefold() in used:
            number += 1
        free = [f"{names.name} {number}"]
    rationale = names.rationale if free[0] == names.name else ""  # the reasons belong to the first name only
    return DesignNames(free[0], free[1:], rationale, names.classification)
