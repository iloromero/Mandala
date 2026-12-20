"""Finding model servers, and using their answers."""

from __future__ import annotations

import json
import threading
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

import pytest
from fastapi.testclient import TestClient

from mandala_api import model_discovery
from mandala_api.main import app
from mandala_core.presets import get_preset_recipe

KEY = "server-key"


def _models(*names: str, owner: str) -> dict[str, Any]:
    return {"object": "list", "data": [{"id": n, "object": "model", "owned_by": owner} for n in names]}


OLLAMA_TAGS = {"models": [{"name": "qwen:latest"}]}
LLAMACPP_REFUSAL = {"error": {"message": "Invalid API Key", "type": "authentication_error", "code": 401}}


class Server:
    """A stand-in model server on a free port. Routes map a path to (status, JSON)."""

    def __init__(self, routes: dict[str, tuple[int, Any]], software: str = "test", key: str | None = None) -> None:
        self.keys_seen: list[str | None] = []
        outer = self

        class Handler(BaseHTTPRequestHandler):
            def _answer(self) -> None:
                self.rfile.read(int(self.headers.get("Content-Length") or 0))
                auth = self.headers.get("Authorization")
                outer.keys_seen.append(auth)
                status, body = routes.get(self.path, (404, {"error": "not found"}))
                if key and auth != f"Bearer {key}":
                    status, body = 401, LLAMACPP_REFUSAL
                data = body if isinstance(body, bytes) else json.dumps(body).encode()
                self.send_response(status)
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            do_GET = do_POST = _answer

            def version_string(self) -> str:
                return software

            def log_message(self, *_: Any) -> None:
                pass

        self.http = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.port = self.http.server_address[1]
        threading.Thread(target=self.http.serve_forever, daemon=True).start()


@pytest.fixture
def serve(monkeypatch: pytest.MonkeyPatch) -> Iterator[Any]:
    """Start stand-in servers. Only they are searched, so the test does not depend on what runs on this computer."""
    started: list[Server] = []
    monkeypatch.setattr(model_discovery, "USUAL_PORTS", ())
    monkeypatch.setattr(model_discovery, "_listening_ports", lambda: [s.port for s in started])

    def start(*args: Any, **kwargs: Any) -> Server:
        started.append(Server(*args, **kwargs))
        return started[-1]

    yield start
    for s in started:
        s.http.shutdown()
        s.http.server_close()


def _discover(**params: str) -> dict[str, Any]:
    res = TestClient(app).get("/api/ai/discover", params=params)
    assert res.status_code == 200, res.text
    return res.json()


def test_each_kind_of_server_is_recognised(serve: Any):
    vllm = serve({"/v1/models": (200, _models("deepseek", owner="vllm"))})
    # llama.cpp imitates Ollama's list too, and must not be taken for an Ollama
    llama = serve({"/v1/models": (200, _models("gemma.gguf", owner="llamacpp")), "/api/tags": (200, OLLAMA_TAGS)}, software="llama.cpp")
    ollama = serve({"/v1/models": (200, _models("qwen:latest", owner="library")), "/api/tags": (200, OLLAMA_TAGS)})
    other = serve({"/v1/models": (200, _models("phi", owner="someone"))})
    serve({"/v1/models": (200, b"<!DOCTYPE html>")})  # a web page that answers every address
    serve({"/v1/models": (200, {"models": [{"id": "embedder"}]})})
    serve({"/v1/models": (401, {"detail": "Not authenticated"})})  # a login page of any other program

    found = _discover()
    assert {s["base_url"].rpartition(":")[2]: s["software"] for s in found["servers"]} == {
        str(vllm.port): "vLLM",
        str(llama.port): "llama.cpp",
        str(ollama.port): "Ollama",
        str(other.port): "OpenAI-compatible server",
    }
    by_model = {m["model_name"]: m for m in found["models"]}
    assert found["count"] == len(by_model) == 4
    assert by_model["deepseek"]["endpoint_url"] == f"http://127.0.0.1:{vllm.port}/v1/chat/completions"
    assert by_model["gemma.gguf"]["provider"] == "openai_compatible"
    assert by_model["qwen:latest"]["endpoint_url"] == f"http://127.0.0.1:{ollama.port}/api/chat"
    assert all(m["local"] for m in found["models"])


def test_server_with_a_key_is_listed_and_the_key_goes_to_it_only(serve: Any, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("MANDALA_AI_API_KEY", "other-value")
    locked = serve({"/v1/models": (200, _models("gemma", owner="llamacpp"))}, key=KEY)
    server = _discover()["servers"][0]
    assert (server["software"], server["needs_key"], server["model_names"]) == ("llama.cpp", True, [])
    assert locked.keys_seen == [None]  # searching never sends a key

    client = TestClient(app)
    body = {"endpoint_url": server["endpoint_url"]}
    refused = client.post("/api/ai/models", json=body)
    assert (refused.status_code, refused.json()["message"]) == (502, "The server refused the API key.")
    assert client.post("/api/ai/models", json={**body, "api_key": KEY}).json() == {"model_names": ["gemma"]}


def test_named_hosts_with_a_port_and_without_an_answer(serve: Any, monkeypatch: pytest.MonkeyPatch):
    far = serve({"/v1/models": (401, {"detail": "Not authenticated"})})
    monkeypatch.setattr(model_discovery, "_listening_ports", lambda: [])
    found = _discover(extra_hosts=f"http://localhost:{far.port}/v1, 127.0.0.1:1, not a host, ")
    assert [(s["software"], s["needs_key"]) for s in found["servers"]] == [("OpenAI-compatible server", True)]
    assert found["no_answer"] == ["127.0.0.1:1", "not a host"]


def test_in_a_container_the_computer_around_it_is_asked_too(monkeypatch: pytest.MonkeyPatch):
    asked: list[str] = []

    async def ask(_client: Any, base_url: str, _port_named: bool) -> None:
        asked.append(base_url)

    monkeypatch.setattr(model_discovery, "_ask_server", ask)
    monkeypatch.setattr(model_discovery, "_in_container", lambda: False)
    _discover()
    assert not any("host.docker.internal" in url for url in asked)
    monkeypatch.setattr(model_discovery, "_in_container", lambda: True)
    _discover()
    assert "http://host.docker.internal:11434" in asked


def test_entries_are_split_into_addresses():
    usual = len(model_discovery.USUAL_PORTS)
    assert model_discovery._parse_host("10.0.0.5:9000") == (["http://10.0.0.5:9000"], True)
    assert model_discovery._parse_host("https://models.lan/v1") == (["https://models.lan:443"], True)
    urls, port_named = model_discovery._parse_host("10.0.0.5")
    assert len(urls) == usual and not port_named
    for bad in ("ftp://10.0.0.5", "10.0.0.5:notaport", "a b", "http://"):
        assert model_discovery._parse_host(bad) == ([], False)


def test_listing_models_of_another_computer_needs_the_opt_in():
    res = TestClient(app).post("/api/ai/models", json={"endpoint_url": "http://192.0.2.1:8000/v1/chat/completions"})
    assert (res.status_code, res.json()["code"]) == (400, "AI_PROPOSAL_REJECTED")


@pytest.mark.parametrize(
    ("content", "status"),
    [
        ('<think>Use "{n}" petals.</think>\n```json\n{"summary": "ok", "operations": [{"op": "set", "key": "symmetry.order", "value": 9}]}\n```', 200),
        (None, 400),  # a reasoning model that never reached its answer
        ("no JSON here", 400),
    ],
)
def test_answers_of_reasoning_models_are_read(serve: Any, content: str | None, status: int):
    server = serve({"/v1/chat/completions": (200, {"choices": [{"message": {"content": content}}]})})
    res = TestClient(app).post(
        "/api/ai/propose",
        json={
            "prompt": "nine repeats",
            "recipe": get_preset_recipe("compass_12").to_dict(),
            "provider": "openai_compatible",
            "endpoint_url": f"http://127.0.0.1:{server.port}/v1/chat/completions",
            "model_name": "m",
            "user_opt_in": True,
        },
    )
    assert res.status_code == status, res.text
    if status == 200:
        assert res.json()["proposed_recipe"]["parameters"]["symmetry.order"] == 9
