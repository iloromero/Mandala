"""Mandala Studio FastAPI server with OpenAPI standard compliance, SSE jobs, exports, and SQLite storage."""

from __future__ import annotations

import asyncio
import json
import logging
import os
import re
import uuid
from pathlib import Path
from typing import Annotated, Any, Literal

from fastapi import APIRouter, FastAPI, HTTPException, Path as PathParam, Query, Request
import httpx
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from mandala_api.ai_adapter import (
    AIProposalError,
    _check_endpoint_allowed,
    call_local_llm_adapter,
    is_ai_enabled,
    mock_translate_prompt,
    repair_model_proposal,
    validate_and_preview_proposal,
)
from mandala_api.design_naming import (
    OLLAMA_URL,
    NamingError,
    ask_model,
    builtin_names,
    draw_picture,
    find_loaded_vision_model,
    geometry_facts,
    make_unique,
)
from mandala_api.errors import ApiError, ErrorBody
from mandala_api.jobs import JobScheduler
from mandala_api.model_discovery import ModelServer, find_model_servers, list_server_models
from mandala_api.routers.reverse_engineer import router as reverse_engineer_router
from mandala_api.storage import ProjectStore
from mandala_core.constructions import list_constructions
from mandala_core.creative import evolve_recipes, generate_variations, surprise_me
from mandala_core.exporters import PngSizeError, export_bounds, export_dxf, export_png, export_svg, export_zip_bundle
from mandala_core.gpu_backend import benchmark_field_backends, detect_cuda_status
from mandala_core.manifest import ENGINE_MANIFEST, ENGINE_VERSION
from mandala_core.manufacturing import build_calibration_coupon
from mandala_core.multilayer import build_multilayer_stack
from mandala_core.pipeline import get_cache_stats, run_pipeline
from mandala_core.presets import get_preset_recipe, list_presets
from mandala_core.recipe import DesignRecipe, RecipeValidationError, parse_length_to_mm
from mandala_core.registry import get_registry_payload

DATA_DIR = Path(os.environ.get("MANDALA_DATA_DIR", str(Path(__file__).resolve().parent.parent / "data")))
STORE = ProjectStore(DATA_DIR / "mandala_studio.db")
log = logging.getLogger("uvicorn.error")
SCHEDULER = JobScheduler(max_workers=2)


def _safe_slug(name: str) -> str:
    slug = re.sub(r"[^a-zA-Z0-9_-]+", "-", name.strip().lower()).strip("-")
    return slug[:48] or "mandala"


# ---------------------------------------------------------------------------
# Pydantic request / response schemas (every field documented per api-endpoint-standard)
# ---------------------------------------------------------------------------
class ServiceInfoResponse(BaseModel):
    name: str = Field(description="Service name.")
    version: str = Field(description="Service semantic version.")
    description: str = Field(description="Concise service overview.")
    docs: str = Field(description="Path to interactive Swagger UI documentation.")
    openapi: str = Field(description="Path to OpenAPI JSON schema.")
    health: str = Field(description="Path to health check endpoint.")
    hint: str = Field(description="Suggested first API call for a new client.")


class HealthResponse(BaseModel):
    status: str = Field(description="Health status string ('ok').")
    engine_version: str = Field(description="Geometry core engine version.")


class RecipeRequest(BaseModel):
    recipe: dict[str, Any] = Field(description="Design DNA JSON recipe dictionary.")
    draft: bool = Field(default=False, description="True for fast interactive draft, False for full validated tolerance.")
    revision: int = Field(default=1, ge=0, description="Monotonic client edit revision for cancellation and stale rejection.")
    client_id: str | None = Field(default=None, description="Optional per-tab client session ID for revision scoping.")
    backend: Literal["auto", "cpu", "cuda"] = Field(default="auto", description="Requested compute backend.")


class ExportRequest(BaseModel):
    recipe: dict[str, Any] = Field(description="Verified Design DNA recipe to export.")
    format: Literal["svg", "dxf", "png", "zip"] = Field(description="Target export file format.")
    layer_index: int | None = Field(default=None, ge=1, le=12, description="Optional 1-based layer index for single-layer export.")
    stroke_width_mm: float = Field(default=0.2, ge=0.05, le=2.0, description="SVG hairline stroke width in mm.")
    dxf_profile: Literal["modern", "compatibility"] = Field(default="modern", description="DXF entity profile.")
    png_mode: Literal["material", "contour"] = Field(default="material", description="PNG render style.")
    png_dpi: int = Field(default=300, ge=72, le=1200, description="PNG resolution in DPI. Each image is limited to 64 million pixels.")
    png_background: str = Field(default="transparent", description="PNG background ('transparent', 'white', or hex color).")
    allow_diagnostic: bool = Field(default=False, description="Allow clearly marked red diagnostic SVG even when hard errors exist.")


class ProjectSaveRequest(BaseModel):
    id: str | None = Field(default=None, description="Existing project ID to update, or null to create a new project.")
    name: str = Field(min_length=1, max_length=120, description="Human-readable project name.")
    recipe: dict[str, Any] = Field(description="Design DNA recipe dictionary.")
    is_favorite: bool = Field(default=False, description="Whether project is starred as a favorite.")
    is_template: bool = Field(default=False, description="Whether project is saved as a reusable template.")
    history_label: str = Field(default="Saved revision", description="Label recorded in project revision history.")


class SurpriseRequest(BaseModel):
    recipe: dict[str, Any] = Field(description="Base Design DNA recipe whose locks and shape are respected.")
    seed: int | None = Field(default=None, description="Optional unsigned 32-bit seed for reproducible Surprise Me.")
    allowed_families: list[str] | None = Field(default=None, description="Optional subset of parameter families to sample.")


class VariationsRequest(BaseModel):
    recipe: dict[str, Any] = Field(description="Parent Design DNA recipe.")
    count: int = Field(default=12, ge=4, le=24, description="Number of variations to generate (4-24).")
    strength: float = Field(default=0.35, ge=0.05, le=1.0, description="Mutation strength in [0.05, 1.0].")
    families: list[str] | None = Field(default=None, description="Optional participating parameter families.")
    seed: int | None = Field(default=None, description="Optional root seed.")


class EvolutionRequest(BaseModel):
    parents: list[dict[str, Any]] = Field(min_length=2, description="Two or more parent Design DNA recipes.")
    offspring_count: int = Field(default=12, ge=4, le=24, description="Number of offspring to generate.")
    mutation_rate: float = Field(default=0.25, ge=0.05, le=0.9, description="Unlocked field mutation probability.")
    seed: int = Field(default=20260999, ge=0, description="Deterministic seed for crossover and mutation.")


class AIProposeRequest(BaseModel):
    prompt: str = Field(min_length=1, max_length=2000, description="Natural-language design adjustment request.")
    recipe: dict[str, Any] = Field(description="Current Design DNA recipe.")
    findings: list[dict[str, Any]] | None = Field(default=None, description="Optional active validation findings for alert-driven AI fixes.")
    provider: Literal["mock", "ollama", "openai_compatible"] = Field(default="mock", description="AI translator provider.")
    endpoint_url: str = Field(default="http://127.0.0.1:11434/api/chat", description="Local or external OpenAI-compatible provider endpoint URL.")
    model_name: str = Field(default="llama3.2", description="Model identifier for Ollama or OpenAI-compatible server.")
    api_key: str | None = Field(default=None, description="Optional bearer token for paid/external endpoints (never logged or saved in recipes).")
    allow_external: bool = Field(default=False, description="Explicit opt-in required for non-localhost endpoints.")
    user_opt_in: bool = Field(default=False, description="Explicit per-request opt-in from Settings UI to use a configured live endpoint.")


class NameDesignRequest(BaseModel):
    recipe: dict[str, Any] = Field(description="Design DNA recipe of the design to name.")
    provider: Literal["mock", "ollama", "openai_compatible"] = Field(
        default="mock",
        description="Where to ask for names. 'mock' means no endpoint is set up: a vision model that the local Ollama already has in memory is used, if there is one.",
    )
    endpoint_url: str = Field(default=f"{OLLAMA_URL}/api/chat", description="Chat endpoint of the provider; ignored for 'mock'.")
    model_name: str = Field(default="llama3.2", description="Model identifier at that endpoint; ignored for 'mock'.")
    api_key: str | None = Field(default=None, description="Optional bearer token for paid/external endpoints (never logged or saved).")
    allow_external: bool = Field(default=False, description="Explicit opt-in required for non-localhost endpoints.")
    user_opt_in: bool = Field(default=False, description="Explicit per-request opt-in from Settings UI to use a configured live endpoint.")


class NameDesignResponse(BaseModel):
    name: str = Field(description="Recommended name, different from the names of all saved projects.", examples=["Twelvefold Petal Interlace"])
    alternatives: list[str] = Field(description="Up to five other names that no saved project has.")
    rationale: str = Field(description="One sentence on how the name reflects the geometry; empty when another name had to be chosen because the first was taken.")
    classification: str = Field(description="Short technical description of the geometric structure.")
    source: Literal["model", "built_in"] = Field(description="'model' when an AI model chose the names, 'built_in' when they were built from the recipe.")
    model_name: str | None = Field(description="Model that chose the names, or null for built-in names.")
    note: str | None = Field(description="Why no model was used, or null.")


class DiscoveredModel(BaseModel):
    provider: Literal["ollama", "openai_compatible"] = Field(description="Value for `provider` in other /api/ai calls.")
    software: str = Field(description="Server software: Ollama, vLLM, llama.cpp, LM Studio, SGLang, or 'OpenAI-compatible server'.", examples=["vLLM"])
    label: str = Field(description="Software, address, and model in one line.", examples=["vLLM (127.0.0.1:8000): my-model"])
    endpoint_url: str = Field(description="Chat address for `endpoint_url` in other /api/ai calls.", examples=["http://127.0.0.1:8000/v1/chat/completions"])
    model_name: str = Field(description="Model identifier at that server.")
    host: str = Field(description="Computer that answered.")
    local: bool = Field(description="True for this computer. Other computers need `allow_external` in later calls.")


class DiscoveredServer(BaseModel):
    provider: Literal["ollama", "openai_compatible"] = Field(description="Value for `provider` in other /api/ai calls.")
    software: str = Field(description="Server software, as in `models`.")
    base_url: str = Field(description="Address without a path.", examples=["http://127.0.0.1:8080"])
    endpoint_url: str = Field(description="Chat address for `endpoint_url` in other /api/ai calls.")
    local: bool = Field(description="True for this computer.")
    needs_key: bool = Field(description="True when the server lists its models only with an API key; see POST /api/ai/models.")
    model_names: list[str] = Field(description="Models of this server; empty when it needs a key or holds no model.")


class DiscoverModelsResponse(BaseModel):
    models: list[DiscoveredModel] = Field(description="Every model found, one entry each.")
    count: int = Field(description="Number of entries in `models`.")
    servers: list[DiscoveredServer] = Field(description="Every server that answered, also those that need an API key.")
    no_answer: list[str] = Field(description="Entries of `extra_hosts` where no model server answered.")


class ListModelsRequest(BaseModel):
    endpoint_url: str = Field(description="Chat address of the server (ending in /api/chat or /v1/chat/completions).", examples=["http://127.0.0.1:8080/v1/chat/completions"])
    api_key: str | None = Field(default=None, description="Optional bearer token, sent to this server only (never logged or saved).")
    allow_external: bool = Field(default=False, description="Explicit opt-in required for non-localhost endpoints.")


class ListModelsResponse(BaseModel):
    model_names: list[str] = Field(description="Model identifiers the server offers.")


class ParseUnitRequest(BaseModel):
    raw: str = Field(description="Raw length string such as '1/8', '12 in', or '304.8 mm'.")
    default_unit: Literal["mm", "in"] = Field(default="mm", description="Unit assumed when no suffix is supplied.")


# ---------------------------------------------------------------------------
# FastAPI application setup
# ---------------------------------------------------------------------------
app = FastAPI(
    title="Mandala Studio API",
    version=ENGINE_VERSION,
    description=(
        "Local-first, deterministic mathematical geometry API for creating original mandalas, "
        "decorative panels, and multilayer laser-cut artwork with verified SVG, DXF, PNG, and ZIP exports."
    ),
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://127.0.0.1:5173", "http://localhost:5173", "http://127.0.0.1:8000", "http://localhost:8000"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.exception_handler(PngSizeError)
async def png_size_handler(_req: Request, exc: PngSizeError) -> JSONResponse:
    body = ErrorBody(code="PNG_TOO_LARGE", message=str(exc), request_id=uuid.uuid4().hex[:12],
                     field_errors={"png_dpi": str(exc)})
    return JSONResponse(status_code=422, content=body.model_dump())


@app.exception_handler(RecipeValidationError)
async def recipe_validation_handler(_req: Request, exc: RecipeValidationError) -> JSONResponse:
    body = ErrorBody(
        code="RECIPE_VALIDATION_ERROR",
        message=str(exc),
        request_id=uuid.uuid4().hex[:12],
        field_errors=exc.field_errors,
    )
    return JSONResponse(status_code=422, content=body.model_dump())


@app.exception_handler(AIProposalError)
async def ai_error_handler(_req: Request, exc: AIProposalError) -> JSONResponse:
    body = ErrorBody(
        code="AI_PROPOSAL_REJECTED",
        message=str(exc),
        request_id=uuid.uuid4().hex[:12],
    )
    return JSONResponse(status_code=400, content=body.model_dump())


@app.exception_handler(ApiError)
async def api_error_handler(_req: Request, exc: ApiError) -> JSONResponse:
    body = ErrorBody(code=exc.code, message=exc.message, request_id=uuid.uuid4().hex[:12])
    return JSONResponse(status_code=exc.status_code, content=body.model_dump())


# --- Service discovery & health ---
@app.get(
    "/api/info",
    tags=["system"],
    summary="Describe Mandala Studio API service",
    operation_id="get_api_info",
)
async def get_api_info() -> ServiceInfoResponse:
    """Return service metadata, documentation links, health route, and suggested first call. Idempotent, no side effects."""
    return ServiceInfoResponse(
        name="Mandala Studio API",
        version=ENGINE_VERSION,
        description="Deterministic mathematical mandala and laser-cut panel design engine.",
        docs="/docs",
        openapi="/openapi.json",
        health="/health",
        hint="GET /api/capabilities",
    )


@app.get(
    "/health",
    tags=["system"],
    summary="Check service health",
    operation_id="get_health",
)
async def get_health() -> HealthResponse:
    """Return liveness status and active geometry engine version. Idempotent, no side effects."""
    return HealthResponse(status="ok", engine_version=ENGINE_VERSION)


# --- Capabilities & Presets Router ---
cap_router = APIRouter(prefix="/api", tags=["capabilities"])


@cap_router.get(
    "/capabilities",
    summary="Fetch 80-parameter registry, constructions, and backend status",
    operation_id="get_capabilities",
)
async def get_capabilities() -> dict[str, Any]:
    """Return the canonical 80-parameter registry, supplemental multilayer/envelope schemas, all registered constructions, engine manifest, cache stats, CUDA detection status, and AI enabled state. Read-only and idempotent."""
    return {
        "manifest": ENGINE_MANIFEST,
        "registry": get_registry_payload(),
        "constructions": list_constructions(include_uploaded=True),
        "cuda": detect_cuda_status(),
        "cache": get_cache_stats(),
        "ai_enabled": is_ai_enabled(),
    }


@cap_router.get(
    "/presets",
    summary="List curated and algorithm test presets",
    operation_id="list_all_presets",
)
async def list_all_presets(
    include_algorithms: Annotated[bool, Query(description="Include one auto-generated test preset per construction algorithm.")] = True,
) -> dict[str, Any]:
    """Return curated multi-shape presets (including Stella, Luna, Felce, Compass 12, and 7-layer stack) and optional per-algorithm test presets. Read-only."""
    return {"presets": list_presets(include_algorithm_presets=include_algorithms)}


@cap_router.get(
    "/presets/{preset_id}",
    summary="Load full Design DNA recipe for a preset",
    operation_id="get_preset_by_id",
    responses={404: {"model": ErrorBody, "description": "Preset ID not found."}},
)
async def get_preset_by_id(
    preset_id: Annotated[str, PathParam(description="Preset identifier from the preset catalog.")],
) -> dict[str, Any]:
    """Return the normalized Design DNA recipe for the requested preset ID. Read-only."""
    try:
        recipe = get_preset_recipe(preset_id)
        return {"recipe": recipe.to_dict()}
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@cap_router.post(
    "/units/parse",
    summary="Parse decimal or fractional length into millimeters",
    operation_id="parse_unit_length",
    responses={422: {"model": ErrorBody, "description": "Invalid length input."}},
)
async def parse_unit_length(req: ParseUnitRequest) -> dict[str, Any]:
    """Parse mm, decimal inch, or fractional inch (e.g. '1/8') strings into exact millimeters without silent clamping. Pure computation."""
    try:
        mm = parse_length_to_mm(req.raw, default_unit=req.default_unit)
        return {"mm": round(mm, 6), "inches": round(mm / 25.4, 6)}
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


# --- Geometry, Validation, Multilayer & Export Router ---
geo_router = APIRouter(prefix="/api", tags=["geometry"])


@geo_router.post(
    "/preview",
    summary="Generate deterministic 2D preview and validation",
    operation_id="generate_preview",
    responses={422: {"model": ErrorBody, "description": "Invalid recipe parameters."}},
)
async def generate_preview(req: RecipeRequest) -> dict[str, Any]:
    """Run the deterministic 3-representation geometry pipeline in draft or refined mode and return canonical contours, construction lines, envelope metrics, validation findings, and `used_parameters` (the settings this drawing depends on; the others have no effect on it). `parameter_notes` explains settings whose current value changes nothing here or was limited. Uses bounded in-memory stage cache; no disk writes."""
    recipe = DesignRecipe.from_dict(req.recipe, migrate=True)
    job = SCHEDULER.create_job(recipe.recipe_hash(), req.revision, client_id=req.client_id)
    done = await SCHEDULER.run_job(job, lambda: run_pipeline(recipe, draft=req.draft, backend_preference=req.backend).to_preview_dict())
    if done.state == "cancelled":
        return {"job": done.summary(), "cancelled": True, "preview": None}
    if done.state == "failed":
        raise HTTPException(status_code=500, detail=done.error or "Geometry pipeline failed")
    return {"job": done.summary(), "cancelled": False, "preview": done.result}


@geo_router.post(
    "/validate",
    summary="Run full refined manufacturing validation",
    operation_id="validate_design",
    responses={422: {"model": ErrorBody, "description": "Invalid recipe parameters."}},
)
def validate_design(req: RecipeRequest) -> dict[str, Any]:
    """Run full-tolerance geometry generation and manufacturing validation (connectivity, web clearance, opening clearance, local cut density, kerf calibration). Read-only and repeatable without authentication. Invalid parameters return 422."""
    recipe = DesignRecipe.from_dict(req.recipe, migrate=True)
    res = run_pipeline(recipe, draft=False, backend_preference=req.backend)
    return {"preview": res.to_preview_dict()}


@geo_router.post(
    "/multilayer",
    summary="Generate aligned 1-12 physical layers and stack validation",
    operation_id="generate_multilayer",
    responses={422: {"model": ErrorBody, "description": "Invalid recipe or layer parameters."}},
)
async def generate_multilayer(req: RecipeRequest) -> dict[str, Any]:
    """Compute aligned multilayer physical stack (1-12 layers) with nesting containment, glue overlap area, registration holes, and per-layer validation. Read-only."""
    recipe = DesignRecipe.from_dict(req.recipe, migrate=True)
    stack = await asyncio.to_thread(build_multilayer_stack, recipe, req.draft)
    return {"stack": stack.to_dict()}


@geo_router.post(
    "/jobs/{job_id}/cancel",
    summary="Cancel a running or queued geometry job",
    operation_id="cancel_geometry_job",
)
async def cancel_geometry_job(
    job_id: Annotated[str, PathParam(description="Geometry job identifier returned by preview.")],
) -> dict[str, Any]:
    """Mark an active geometry job as cancelled so obsolete work stops promptly."""
    return {"job_id": job_id, "cancelled": SCHEDULER.cancel_job(job_id)}


@geo_router.get(
    "/jobs/{job_id}/events",
    summary="Stream job progress via Server-Sent Events (SSE)",
    operation_id="stream_job_progress",
)
async def stream_job_progress(
    job_id: Annotated[str, PathParam(description="Geometry job identifier returned by preview.")],
) -> StreamingResponse:
    """Stream JSON progress events for a geometry job until completion, cancellation, or failure."""
    async def event_gen():
        async for ev in SCHEDULER.stream_job_events(job_id):
            yield f"event: {ev['event']}\ndata: {json.dumps(ev['data'])}\n\n"

    return StreamingResponse(event_gen(), media_type="text/event-stream")


@geo_router.post(
    "/export",
    summary="Download verified SVG, DXF, PNG, or multilayer ZIP bundle",
    operation_id="export_design",
    responses={
        409: {"model": ErrorBody, "description": "Export blocked by hard manufacturing violations."},
        422: {"model": ErrorBody, "description": "Invalid recipe parameters or PNG over 64 million pixels."},
    },
)
def export_design(req: ExportRequest) -> Response:
    """Generate and return a direct browser download in SVG, DXF, PNG, or multilayer ZIP format from full-tolerance verified geometry. No authentication is required. Repeated downloads do not modify saved projects. Invalid parameters return 422. Hard manufacturing violations block manufacturing exports with 409 unless diagnostic SVG is explicitly requested. When the recipe's `export_profile.contour_lines` is true, lines showing which band passes over another are added on their own layer (SVG group `Weave` in blue, DXF layer `WEAVE`): they are marks to engrave, and cutting them would split the panel."""
    recipe = DesignRecipe.from_dict(req.recipe, migrate=True)
    slug = _safe_slug(recipe.name)
    show_weave = recipe.export_profile.get("contour_lines") is True

    if req.format == "zip":
        stack = build_multilayer_stack(recipe, draft=False)
        if not stack.stack_valid:
            raise HTTPException(
                status_code=409,
                detail="Export blocked: one or more layers have hard manufacturing violations.",
            )
        layers_data = [
            {"contours": l.contours, "registration_holes": l.registration_holes, "color": l.color, "weave_lines": l.weave_lines if show_weave else []}
            for l in stack.layers
        ]
        zip_bytes = export_zip_bundle(
            project_slug=slug,
            recipe_dict=recipe.to_dict(),
            layers_data=layers_data,
            bounds_mm=stack.envelope_bounds_mm,
            validation_summary=stack.to_dict(),
            stroke_width_mm=req.stroke_width_mm,
            dxf_profile=req.dxf_profile,
            png_dpi=min(req.png_dpi, 300),
        )
        return Response(
            content=zip_bytes,
            media_type="application/zip",
            headers={"Content-Disposition": f'attachment; filename="{slug}-bundle.zip"'},
        )

    if req.layer_index is not None and int(recipe.multilayer.get("layer_count", 1)) > 1:
        stack = build_multilayer_stack(recipe, draft=False)
        idx = min(req.layer_index, len(stack.layers)) - 1
        layer = stack.layers[idx]
        contours = layer.contours
        bounds = export_bounds(stack.envelope_bounds_mm, [c for sheet in stack.layers for c in sheet.contours], req.stroke_width_mm)
        export_ok = layer.validation.export_allowed
        reg_holes = layer.registration_holes
        weave = layer.weave_lines
        file_stem = f"layer-{idx + 1:02d}-{slug}"
    else:
        res = run_pipeline(recipe, draft=False)
        contours = res.contours
        bounds = res.envelope.bounding_box_mm
        export_ok = res.validation.export_allowed
        reg_holes = None
        weave = res.weave_lines
        file_stem = slug
    weave = weave if show_weave else []

    if not export_ok and req.format in ("svg", "dxf") and not (req.format == "svg" and req.allow_diagnostic):
        raise HTTPException(
            status_code=409,
            detail="Manufacturing export blocked by hard geometry or connectivity violations. Resolve issues or download a diagnostic SVG.",
        )

    if req.format == "svg":
        is_diag = (not export_ok) and req.allow_diagnostic
        svg_str = export_svg(contours, bounds, stroke_width_mm=req.stroke_width_mm, diagnostic=is_diag, weave_lines=weave)
        suffix = "-diagnostic.svg" if is_diag else ".svg"
        return Response(
            content=svg_str.encode("utf-8"),
            media_type="image/svg+xml",
            headers={"Content-Disposition": f'attachment; filename="{file_stem}{suffix}"'},
        )

    if req.format == "dxf":
        dxf_bytes = export_dxf(contours, profile=req.dxf_profile, registration_holes=reg_holes, weave_lines=weave)
        return Response(
            content=dxf_bytes,
            media_type="application/dxf",
            headers={"Content-Disposition": f'attachment; filename="{file_stem}.dxf"'},
        )

    # PNG (allowed even with warnings/errors for visual review)
    png_bytes = export_png(
        contours,
        bounds,
        mode=req.png_mode,
        dpi=req.png_dpi,
        background=req.png_background,
        stroke_width_mm=req.stroke_width_mm,
        weave_lines=weave,
    )
    return Response(
        content=png_bytes,
        media_type="image/png",
        headers={"Content-Disposition": f'attachment; filename="{file_stem}-{req.png_mode}.png"'},
    )


@geo_router.get(
    "/calibration/coupon.svg",
    summary="Download 50x30 mm kerf calibration coupon SVG",
    operation_id="download_calibration_coupon",
)
async def download_calibration_coupon(
    kerf_mm: Annotated[float, Query(ge=0.0, le=1.5, description="Optional kerf test value in mm.")] = 0.0,
    mode: Annotated[Literal["off", "external_cam", "internal_engine"], Query(description="Compensation mode.")] = "off",
) -> Response:
    """Generate a known 50x30 mm rectangle with a 20x10 mm inner hole for physical scale and kerf calibration."""
    poly, contours = build_calibration_coupon(kerf_mm=kerf_mm, kerf_compensation=mode)
    svg_str = export_svg(contours, poly.bounds, stroke_width_mm=0.2)
    return Response(
        content=svg_str.encode("utf-8"),
        media_type="image/svg+xml",
        headers={"Content-Disposition": 'attachment; filename="mandala-calibration-coupon-50x30mm.svg"'},
    )


@geo_router.get(
    "/benchmarks/gpu",
    summary="Run CPU vs optional CUDA field benchmark",
    operation_id="run_gpu_benchmark",
)
async def run_gpu_benchmark(
    grid_size: Annotated[int, Query(ge=64, le=1024, description="Square field grid dimension.")] = 256,
) -> dict[str, Any]:
    """Run warm/cold CPU vs optional CUDA benchmark with parity verification and safe fallback."""
    return benchmark_field_backends(grid_size=grid_size, runs=5)


# --- Creative Modes Router ---
creative_router = APIRouter(prefix="/api/creative", tags=["creative"])


@creative_router.post(
    "/surprise",
    summary="Generate a lock-respecting Surprise Me design",
    operation_id="creative_surprise_me",
)
async def creative_surprise_me(req: SurpriseRequest) -> dict[str, Any]:
    """Sample a bounded seeded candidate respecting all locks, outer shape, frame, and manufacturing checks."""
    recipe = DesignRecipe.from_dict(req.recipe, migrate=True)
    return await asyncio.to_thread(surprise_me, recipe, seed=req.seed, allowed_families=req.allowed_families)


@creative_router.post(
    "/variations",
    summary="Generate 4-24 deterministic draft variations",
    operation_id="creative_variations",
)
async def creative_variations(req: VariationsRequest) -> dict[str, Any]:
    """Generate draft variations of the current recipe that all look different, while respecting locked fields. The same `seed` gives the same set; without one, the recipe's own seed is used. Fewer than `count` come back when small changes do not give enough different drawings; `duplicates` counts the ones left out. Read-only."""
    recipe = DesignRecipe.from_dict(req.recipe, migrate=True)
    return await asyncio.to_thread(
        generate_variations,
        recipe,
        count=req.count,
        strength=req.strength,
        families=req.families,
        seed=req.seed,
    )


@creative_router.post(
    "/evolve",
    summary="Evolve offspring from two or more parent recipes",
    operation_id="creative_evolve",
)
async def creative_evolve(req: EvolutionRequest) -> dict[str, Any]:
    """Combine compatible parameter groups from 2+ parent recipes, mutate unlocked fields, preserve lineage, and rank feasibility-first with diversity. The first parent sets the outer shape, manufacturing limits, and locks. The same `seed` gives the same offspring. Read-only."""
    parents = [DesignRecipe.from_dict(p, migrate=True) for p in req.parents]
    return await asyncio.to_thread(evolve_recipes, parents, offspring_count=req.offspring_count, mutation_rate=req.mutation_rate, seed=req.seed)


# --- Projects & History SQLite Router ---
proj_router = APIRouter(prefix="/api/projects", tags=["projects"])


@proj_router.get(
    "",
    summary="List saved local projects",
    operation_id="list_projects",
)
async def list_saved_projects() -> dict[str, Any]:
    """Return all saved local SQLite projects ordered by last updated time. Read-only."""
    return {"projects": STORE.list_projects()}


@proj_router.post(
    "",
    summary="Save or update a project in local SQLite storage",
    operation_id="save_project",
)
async def save_project(req: ProjectSaveRequest) -> dict[str, Any]:
    """Validate and persist a Design DNA project and append a revision entry to local SQLite history."""
    recipe = DesignRecipe.from_dict(req.recipe, migrate=True)
    recipe.name = req.name
    saved = STORE.save_project(
        name=req.name,
        recipe_dict=recipe.to_dict(),
        project_id=req.id,
        is_favorite=req.is_favorite,
        is_template=req.is_template,
        history_label=req.history_label,
    )
    return {"project": saved}


@proj_router.get(
    "/{project_id}",
    summary="Load a saved project and its revision history",
    operation_id="get_project",
    responses={404: {"model": ErrorBody, "description": "Project not found."}},
)
async def get_saved_project(
    project_id: Annotated[str, PathParam(description="Saved project identifier from the project list.")],
) -> dict[str, Any]:
    """Return a saved project's Design DNA recipe and revision history. Read-only."""
    proj = STORE.get_project(project_id)
    if not proj:
        raise HTTPException(status_code=404, detail=f"Project '{project_id}' not found.")
    return {"project": proj}


@proj_router.delete(
    "/{project_id}",
    summary="Delete a saved project",
    operation_id="delete_project",
    responses={404: {"model": ErrorBody, "description": "Project not found."}},
)
async def delete_saved_project(
    project_id: Annotated[str, PathParam(description="Saved project identifier from the project list.")],
) -> dict[str, Any]:
    """Delete a saved project and its revision history from local SQLite storage."""
    if not STORE.delete_project(project_id):
        raise HTTPException(status_code=404, detail=f"Project '{project_id}' not found.")
    return {"deleted": True, "id": project_id}


# --- Optional AI Translator Router (disabled by default) ---
ai_router = APIRouter(prefix="/api/ai", tags=["ai"])


@ai_router.get(
    "/discover",
    summary="Find Ollama, vLLM, llama.cpp, and other model servers",
    description=(
        "Asks this computer for model servers: every port a program listens on (Linux), and the usual ports of Ollama, vLLM, llama.cpp, "
        "LM Studio, SGLang, LiteLLM, and text-generation-webui. Other computers are only asked when they are named in `extra_hosts`, on "
        "the usual ports or on the port given there. Servers that want an API key are listed with `needs_key`; no key is ever sent. "
        "Read-only and idempotent. Takes up to about five seconds."
    ),
    operation_id="discover_ai_models",
)
async def discover_ai_models(
    extra_hosts: Annotated[
        str | None,
        Query(max_length=1000, description="Optional comma-separated computers to ask too, each with or without a port; at most 16.", examples=["192.168.1.20, 192.168.1.21:9000"]),
    ] = None,
) -> DiscoverModelsResponse:
    servers, no_answer = await find_model_servers((extra_hosts or "").split(","))
    models = [_discovered_model(server, name) for server in servers for name in server.models]
    return DiscoverModelsResponse(
        models=models,
        count=len(models),
        servers=[
            DiscoveredServer(
                provider=s.provider,
                software=s.software,
                base_url=s.base_url,
                endpoint_url=s.chat_url,
                local=s.is_local,
                needs_key=s.needs_key,
                model_names=s.models,
            )
            for s in servers
        ],
        no_answer=no_answer,
    )


def _discovered_model(server: ModelServer, name: str) -> DiscoveredModel:
    return DiscoveredModel(
        provider=server.provider,
        software=server.software,
        label=f"{server.software} ({server.base_url.split('//')[1]}): {name}",
        endpoint_url=server.chat_url,
        model_name=name,
        host=server.host,
        local=server.is_local,
    )


@ai_router.post(
    "/models",
    summary="List the models of one server",
    description=(
        "Asks one Ollama or OpenAI-compatible server which models it offers, with an API key when it needs one. The key goes to this "
        "server only and is not stored. Calls the given server and changes nothing."
    ),
    operation_id="list_ai_models",
    responses={
        400: {"model": ErrorBody, "description": "Disallowed outbound endpoint."},
        502: {"model": ErrorBody, "description": "The server did not answer, refused the key, or sent no model list."},
    },
)
async def list_ai_models(req: ListModelsRequest) -> ListModelsResponse:
    _check_endpoint_allowed(req.endpoint_url, allow_external=req.allow_external)
    try:
        names = await list_server_models(req.endpoint_url, (req.api_key or "").strip() or None)
    except httpx.HTTPStatusError as exc:
        code = exc.response.status_code
        reason = "The server refused the API key." if code in (401, 403) else f"The server answered with error {code}."
        raise ApiError(502, "MODEL_LIST_FAILED", reason) from exc
    except (httpx.HTTPError, httpx.InvalidURL, ValueError) as exc:
        raise ApiError(502, "MODEL_LIST_FAILED", "No model server answered at this address.") from exc
    return ListModelsResponse(model_names=names)


@ai_router.post(
    "/propose",
    summary="Translate a natural-language design request into a validated parameter proposal",
    operation_id="propose_ai_changes",
    responses={
        400: {"model": ErrorBody, "description": "Proposal rejected or disallowed outbound endpoint."},
        503: {"model": ErrorBody, "description": "Local AI provider unavailable."},
    },
)
async def propose_ai_changes(req: AIProposeRequest) -> dict[str, Any]:
    """Translate natural language into whitelisted JSON parameter operations validated strictly outside the model against locks, 5-shape rules, and complexity limits. When `findings` lists geometry alerts, the fix is checked at full tolerance before it is returned, which can take several seconds; a model's answer that leaves alerts is replaced by the built-in repair. `accepted` is false when there is nothing to apply. Never auto-applies or auto-exports."""
    recipe = DesignRecipe.from_dict(req.recipe, migrate=True)
    if req.provider == "mock":
        raw_proposal = await asyncio.to_thread(mock_translate_prompt, req.prompt, recipe, req.findings)
    else:
        if not is_ai_enabled() and not req.user_opt_in:
            raise HTTPException(
                status_code=503,
                detail="AI live providers are disabled by default. Enable in Settings → AI or set MANDALA_AI_ENABLED=true.",
            )
        try:
            raw_proposal = await call_local_llm_adapter(
                provider=req.provider,
                endpoint_url=req.endpoint_url,
                model_name=req.model_name,
                prompt=req.prompt,
                recipe=recipe,
                allow_external=req.allow_external,
                api_key=req.api_key,
                findings=req.findings,
            )
        except httpx.HTTPError as exc:
            raise HTTPException(
                status_code=503,
                detail=f"AI model endpoint unavailable: {exc}. All manual studio controls remain available.",
            ) from exc
        raw_proposal = await asyncio.to_thread(repair_model_proposal, raw_proposal, recipe, req.findings)

    return await asyncio.to_thread(validate_and_preview_proposal, raw_proposal, recipe)


@ai_router.post(
    "/name-design",
    summary="Name a design after its geometry",
    description=(
        "Draws the design, sends the picture and the facts known by the engine (frame shape, repeats, constructions) to a vision model, "
        "and returns names that no saved project has. Uses the configured endpoint, or with provider 'mock' a vision model that the local "
        "Ollama already has in memory. Never fails because of the model: when none is available, it is not allowed, or its answer is not "
        "usable, built-in names are returned with the reason in `note`. Names of saved projects are read but never sent to the model. "
        "Stores nothing. Not idempotent: a model may choose other names next time. Usually takes 1 to 10 seconds."
    ),
    operation_id="name_design",
    responses={422: {"model": ErrorBody, "description": "The recipe is not valid."}},
)
async def name_design(req: NameDesignRequest) -> NameDesignResponse:
    recipe = DesignRecipe.from_dict(req.recipe, migrate=True)
    provider, endpoint, model, note = req.provider, req.endpoint_url, req.model_name, None
    names = None
    if provider == "mock":
        provider, endpoint, model = "ollama", f"{OLLAMA_URL}/api/chat", await find_loaded_vision_model()
        if model is None:
            note = "No AI model is set up, and the local Ollama has no vision model in memory."
    elif not is_ai_enabled() and not req.user_opt_in:
        model, note = None, "AI models are switched off in the settings."
    if model is not None:
        try:
            _check_endpoint_allowed(endpoint, allow_external=req.allow_external)
        except AIProposalError as exc:
            model, note = None, str(exc)
    if model is not None:
        facts, picture = await asyncio.to_thread(lambda: (geometry_facts(recipe), draw_picture(recipe)))
        key = (req.api_key or "").strip() or os.environ.get("MANDALA_AI_API_KEY", "").strip()
        try:
            names = await ask_model(provider, endpoint, model, facts, picture, api_key=key or None)
        except NamingError as exc:
            note = str(exc)
        except (httpx.HTTPError, httpx.InvalidURL, ValueError, KeyError, IndexError, TypeError) as exc:
            log.warning("Naming a design with %s failed: %r", model, exc)
            note = f"The AI model {model} did not answer."
    source = "model" if names else "built_in"
    names = make_unique(names or builtin_names(recipe), [p["name"] for p in await asyncio.to_thread(STORE.list_projects)])
    return NameDesignResponse(
        name=names.name,
        alternatives=names.alternatives,
        rationale=names.rationale,
        classification=names.classification,
        source=source,
        model_name=model if source == "model" else None,
        note=note,
    )


app.include_router(cap_router)
app.include_router(geo_router)
app.include_router(creative_router)
app.include_router(reverse_engineer_router)
app.include_router(proj_router)
app.include_router(ai_router)

# Serve built frontend assets when present (production / Docker single-port serving)
FRONTEND_DIST = Path(__file__).resolve().parent.parent.parent / "frontend" / "dist"
if FRONTEND_DIST.exists():
    app.mount("/", StaticFiles(directory=str(FRONTEND_DIST), html=True), name="frontend")
