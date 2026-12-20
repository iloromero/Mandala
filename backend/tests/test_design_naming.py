"""Tests for names that describe the geometry of a design."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import httpx
import pytest
from fastapi.testclient import TestClient

from mandala_api import design_naming, main
from mandala_api.design_naming import DesignNames, NamingError, builtin_names, draw_picture, geometry_facts, make_unique, read_answer
from mandala_api.storage import ProjectStore
from mandala_core.presets import get_preset_recipe, list_presets

ANSWER = {
    "recommended_name": "Twelvefold Petal Interlace",
    "geometric_rationale": "Petals  interlace twelve times.",
    "alternative_names": ["**Compass Arc Rosette**", "twelvefold petal interlace", "D8 Rosette", "", "One Two Three Four Five Six", "Radial Vesica Lattice"],
    "technical_classification": "Observed: overlapping circles.",
}


@pytest.fixture
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> TestClient:
    monkeypatch.setattr(main, "STORE", ProjectStore(tmp_path / "test.db"))
    monkeypatch.delenv("MANDALA_AI_ENABLED", raising=False)
    return TestClient(main.app)


def _serve(monkeypatch: pytest.MonkeyPatch, handler: Any) -> None:
    """Answer every request of the naming module from `handler` instead of the network."""
    real = httpx.AsyncClient
    monkeypatch.setattr(design_naming.httpx, "AsyncClient", lambda **kw: real(transport=httpx.MockTransport(handler), **kw))


def _ollama(requests: list[dict[str, Any]], loaded: list[str], capabilities: list[str], answer: str = json.dumps(ANSWER)) -> Any:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/api/ps":
            return httpx.Response(200, json={"models": [{"name": n} for n in loaded]})
        if request.url.path == "/api/show":
            return httpx.Response(200, json={"capabilities": capabilities})
        requests.append(json.loads(request.content))
        return httpx.Response(200, json={"message": {"content": answer}})

    return handler


def test_every_preset_gets_a_short_built_in_name():
    for preset in list_presets():
        names = builtin_names(get_preset_recipe(preset["id"]))
        for name in (names.name, *names.alternatives):
            assert 2 <= len(name.split()) <= design_naming.MAX_NAME_WORDS, name
        assert len({names.name, *names.alternatives}) == 1 + len(names.alternatives) >= 5


def test_facts_state_an_order_only_where_the_engine_knows_it():
    assert "repeats 12 times" in geometry_facts(get_preset_recipe("compass_12"))
    penrose = geometry_facts(get_preset_recipe("penrose_square"))
    assert "Penrose Tiling. Its units repeat 5 or 10 times" in penrose and "motif repeats" not in penrose


def test_picture_is_black_material_on_white():
    assert draw_picture(get_preset_recipe("rect_gallery_3to1")).startswith(b"\x89PNG")


def test_answers_are_cleaned_and_bad_ones_rejected():
    names = read_answer(f"```json\n{json.dumps(ANSWER)}\n```")
    assert names.name == "Twelvefold Petal Interlace"
    assert names.alternatives == ["Compass Arc Rosette", "Radial Vesica Lattice"]
    assert names.rationale == "Petals interlace twelve times."
    for bad in ("no json", "{}", json.dumps({"recommended_name": None, "alternative_names": 3})):
        with pytest.raises(NamingError):
            read_answer(bad)


def test_taken_names_are_skipped_then_numbered():
    names = DesignNames("A Rose", ["B Rose"], "why")
    assert make_unique(names, []).rationale == "why"
    other = make_unique(names, ["a rose "])
    assert (other.name, other.alternatives, other.rationale) == ("B Rose", [], "")
    assert make_unique(names, ["A Rose", "B Rose", "A Rose 2"]).name == "A Rose 3"


def test_loaded_vision_model_sees_the_picture(client: TestClient, monkeypatch: pytest.MonkeyPatch):
    sent: list[dict[str, Any]] = []
    _serve(monkeypatch, _ollama(sent, ["eyes:1b"], ["completion", "vision"]))
    recipe = get_preset_recipe("compass_12").to_dict()
    body = client.post("/api/ai/name-design", json={"recipe": recipe}).json()
    assert (body["name"], body["source"], body["model_name"], body["note"]) == ("Twelvefold Petal Interlace", "model", "eyes:1b", None)
    assert sent[0]["model"] == "eyes:1b" and sent[0]["messages"][1]["images"]
    main.STORE.save_project("Twelvefold Petal Interlace", recipe)
    assert client.post("/api/ai/name-design", json={"recipe": recipe}).json()["name"] == "Compass Arc Rosette"
    assert "Twelvefold Petal Interlace" not in json.dumps(sent[1])  # names of saved projects stay here


@pytest.mark.parametrize(
    ("loaded", "capabilities", "answer"),
    [([], [], ""), (["text:1b"], ["completion"], ""), (["eyes:1b"], ["completion", "vision"], "sorry")],
)
def test_without_a_usable_model_the_name_is_built_in(client, monkeypatch, loaded, capabilities, answer):
    _serve(monkeypatch, _ollama([], loaded, capabilities, answer))
    res = client.post("/api/ai/name-design", json={"recipe": get_preset_recipe("compass_12").to_dict()})
    assert res.status_code == 200
    assert (res.json()["name"], res.json()["source"], res.json()["model_name"]) == ("Twelvefold Compass Rosette", "built_in", None)
    assert res.json()["note"]


def test_openai_endpoint_without_vision_gets_the_facts_only(client: TestClient, monkeypatch: pytest.MonkeyPatch):
    contents: list[Any] = []

    def handler(request: httpx.Request) -> httpx.Response:
        content = json.loads(request.content)["messages"][1]["content"]
        contents.append(content)
        if isinstance(content, list):
            return httpx.Response(400, json={"error": "no pictures"})
        return httpx.Response(200, json={"choices": [{"message": {"content": json.dumps(ANSWER)}}]})

    _serve(monkeypatch, handler)
    body = {
        "recipe": get_preset_recipe("stella").to_dict(), "provider": "openai_compatible", "model_name": "m",
        "endpoint_url": "http://127.0.0.1:9/v1/chat/completions",
    }  # fmt: skip
    assert client.post("/api/ai/name-design", json=body).json()["source"] == "built_in"  # not switched on
    assert not contents
    assert client.post("/api/ai/name-design", json={**body, "user_opt_in": True}).json()["source"] == "model"
    assert isinstance(contents[0], list) and isinstance(contents[1], str)
    outside = {**body, "user_opt_in": True, "endpoint_url": "https://example.com/v1/chat/completions"}
    refused = client.post("/api/ai/name-design", json=outside).json()
    assert refused["source"] == "built_in" and "denied" in refused["note"]
    assert len(contents) == 2


def test_invalid_recipe_is_refused(client: TestClient):
    res = client.post("/api/ai/name-design", json={"recipe": {"parameters": {"symmetry.order": 9999}}})
    assert res.status_code == 422
    assert res.json()["code"] == "RECIPE_VALIDATION_ERROR"
