"""Find language model servers: Ollama, vLLM, llama.cpp, LM Studio, SGLang, and others with an OpenAI-compatible API.

On this computer every program that listens for connections is asked, so a server on an unusual port is found too.
Other computers are only asked when the user names them, on the usual ports or on the port given with the name.
An API key is never sent while searching: it belongs to one server, and the others must not see it.
"""

from __future__ import annotations

import asyncio
import re
from collections.abc import Iterable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

import httpx

from mandala_api.ai_adapter import LOCAL_ALLOWED_HOSTS

OLLAMA_PORT = 11434
# Ollama, vLLM and others, llama.cpp, LM Studio, SGLang, LiteLLM, text-generation-webui
USUAL_PORTS = (OLLAMA_PORT, 8000, 8001, 8002, 8080, 8081, 1234, 30000, 4000, 5000)
# Databases and remote desktops do not speak HTTP, and some of them log an HTTP request as an attack
NEVER_ASKED = frozenset({1433, 1521, 3306, 3389, 5432, 5672, 5900, 6379, 9042, 11211, 27017})
MAX_HOSTS = 16
MAX_PARALLEL = 40
ANSWER_LIMIT_S = 4.0

SOFTWARE_BY_OWNER = {"vllm": "vLLM", "llamacpp": "llama.cpp", "sglang": "SGLang", "organization_owner": "LM Studio"}
OTHER_SOFTWARE = "OpenAI-compatible server"


@dataclass
class ModelServer:
    """One server that answered."""

    software: str
    base_url: str
    models: list[str] = field(default_factory=list)
    needs_key: bool = False

    @property
    def host(self) -> str:
        return urlsplit(self.base_url).hostname or ""

    @property
    def is_local(self) -> bool:
        return self.host in LOCAL_ALLOWED_HOSTS

    @property
    def provider(self) -> str:
        return "ollama" if self.software == "Ollama" else "openai_compatible"

    @property
    def chat_url(self) -> str:
        return f"{self.base_url}/api/chat" if self.software == "Ollama" else f"{self.base_url}/v1/chat/completions"


def _listening_ports() -> list[int]:
    """Ports on which a program of this computer waits for connections; empty where the system does not tell (not Linux)."""
    ports: set[int] = set()
    for table, reachable in (
        ("/proc/net/tcp", ("00000000", "0100007F")),  # every address, 127.0.0.1
        ("/proc/net/tcp6", ("0" * 32,)),
    ):
        try:
            lines = Path(table).read_text(encoding="ascii").splitlines()[1:]
        except OSError:
            continue
        for line in lines:
            address, state = line.split()[1], line.split()[3]
            ip, port = address.split(":")
            if state == "0A" and ip in reachable:  # 0A means listening
                ports.add(int(port, 16))
    return sorted(p for p in ports if p >= 1024 and p not in NEVER_ASKED)


def _in_container() -> bool:
    return Path("/.dockerenv").exists()


def _parse_host(text: str) -> tuple[list[str], bool]:
    """Addresses to ask for an entry such as '192.168.1.20' or 'http://server:9000/v1', and whether it names the port."""
    parts = urlsplit(text if "://" in text else f"http://{text}")
    try:
        port = parts.port
    except ValueError:
        return [], False
    host = parts.hostname or ""
    if parts.scheme not in ("http", "https") or not re.fullmatch(r"[A-Za-z0-9._-]+", host):
        return [], False
    if port is None and parts.scheme == "https":
        port = 443
    return [f"{parts.scheme}://{host}:{p}" for p in ([port] if port else USUAL_PORTS)], port is not None


async def _get_json(client: httpx.AsyncClient, url: str) -> tuple[httpx.Response, Any] | None:
    """A JSON answer, or None. Some programs send an endless stream, so the whole request has a time limit."""
    try:
        res = await asyncio.wait_for(client.get(url), ANSWER_LIMIT_S)
        return res, res.json()
    except (httpx.HTTPError, httpx.InvalidURL, TimeoutError, ValueError):
        return None


def _names(entries: Any, key: str) -> list[str]:
    if not isinstance(entries, list):
        return []
    return [str(e[key]) for e in entries if isinstance(e, dict) and e.get(key)]


def _locked_software(res: httpx.Response, body: Any) -> str | None:
    """Software of a server that asks for an API key, or None when it could be any kind of program."""
    if res.headers.get("server", "").lower() == "llama.cpp":
        return "llama.cpp"
    error = body.get("error") if isinstance(body, dict) else None
    if isinstance(error, dict) and error.get("type") == "authentication_error" and error.get("message") == "Invalid API Key":
        return "llama.cpp"
    return "vLLM" if error == "Unauthorized" else None


async def _ask_server(client: httpx.AsyncClient, base_url: str, port_named: bool) -> ModelServer | None:
    """Ask one address which models it has."""
    answer = await _get_json(client, f"{base_url}/v1/models")
    if answer is None:
        return None
    res, body = answer
    if res.status_code in (401, 403):
        software = _locked_software(res, body)
        if software or port_named:
            return ModelServer(software or OTHER_SOFTWARE, base_url, needs_key=True)
        return None
    entries = body.get("data") if isinstance(body, dict) else None
    if res.status_code == 200 and isinstance(entries, list):
        owners = {str(e.get("owned_by", "")).lower() for e in entries if isinstance(e, dict)}
        for owner, software in SOFTWARE_BY_OWNER.items():
            if owner in owners:
                return ModelServer(software, base_url, _names(entries, "id"))
        if res.headers.get("server", "").lower() == "llama.cpp":  # it also imitates Ollama's model list
            return ModelServer("llama.cpp", base_url, _names(entries, "id"))
    elif urlsplit(base_url).port != OLLAMA_PORT:  # an old Ollama has no /v1/models
        return None
    tags = await _get_json(client, f"{base_url}/api/tags")
    if tags and tags[0].status_code == 200 and isinstance(tags[1], dict) and isinstance(tags[1].get("models"), list):
        return ModelServer("Ollama", base_url, _names(tags[1]["models"], "name"))
    names = _names(entries, "id")
    return ModelServer(OTHER_SOFTWARE, base_url, names) if names else None


async def find_model_servers(extra_hosts: Iterable[str] = ()) -> tuple[list[ModelServer], list[str]]:
    """Search this computer and the named hosts. Returns the servers, and the named hosts where none answered."""
    own_ports = dict.fromkeys([*USUAL_PORTS, *_listening_ports()])
    # Address -> the user's entry that asks for it, and whether that entry names the port
    asked: dict[str, tuple[str | None, bool]] = {f"http://127.0.0.1:{p}": (None, False) for p in own_ports}
    if _in_container():  # inside a container, 127.0.0.1 is the container itself
        asked.update({f"http://host.docker.internal:{p}": (None, False) for p in USUAL_PORTS})
    hosts = list(dict.fromkeys(h.strip() for h in extra_hosts if h.strip()))[:MAX_HOSTS]
    for host in hosts:
        urls, port_named = _parse_host(host)
        for url in urls:
            asked[url.replace("://localhost:", "://127.0.0.1:")] = (host, port_named)

    gate = asyncio.Semaphore(MAX_PARALLEL)
    # The system's proxy is for the internet; these are local addresses
    async with httpx.AsyncClient(timeout=httpx.Timeout(2.5, connect=1.0), trust_env=False) as client:

        async def ask(url: str, port_named: bool) -> ModelServer | None:
            async with gate:
                return await _ask_server(client, url, port_named)

        answers = await asyncio.gather(*(ask(url, port_named) for url, (_, port_named) in asked.items()))
    servers = [s for s in answers if s]
    answered = {entry for (entry, _), s in zip(asked.values(), answers, strict=True) if s}
    return servers, [h for h in hosts if h not in answered]


async def list_server_models(endpoint_url: str, api_key: str | None = None) -> list[str]:
    """Model names of one server, given its chat address. The key goes to this server only."""
    ollama = endpoint_url.rstrip("/").endswith("/api/chat")
    if ollama:
        url = re.sub(r"/api/chat/?$", "/api/tags", endpoint_url)
    else:
        url = re.sub(r"(/chat/completions)?/?$", "", endpoint_url, count=1) + "/models"
    headers = {"Authorization": f"Bearer {api_key}"} if api_key and not ollama else {}
    async with httpx.AsyncClient(timeout=10.0) as client:
        res = await client.get(url, headers=headers)
        res.raise_for_status()
        body = res.json()
    if not isinstance(body, dict):
        raise ValueError("The server's answer is not a list of models.")
    return _names(body.get("models"), "name") if ollama else _names(body.get("data"), "id")
