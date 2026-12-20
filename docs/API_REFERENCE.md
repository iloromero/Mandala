[Home](../README.md) › [Docs Hub](README.md) › **Automate & Connect**

# API Reference

**On this page:** [System](#system) · [Capabilities](#capabilities) · [Geometry](#geometry) · [Creative](#creative) · [Upload Design](#upload-design) · [Projects](#projects) · [AI](#ai) · [Answers](#answers)

*This page is generated from the code by `backend/scripts/generate_reference_docs.py`. Do not edit it by hand.*

Every function of the app is available over HTTP. Start with the [API Guide](API_GUIDE.md) for examples. The running app has an interactive version of this page at `/docs` and the OpenAPI document at `/openapi.json`.

| Method | Address | What it does |
|---|---|---|
| GET | [`/api/info`](#get-apiinfo) | Describe Mandala Studio API service |
| GET | [`/health`](#get-health) | Check service health |
| GET | [`/api/capabilities`](#get-apicapabilities) | Fetch 80-parameter registry, constructions, and backend status |
| GET | [`/api/presets`](#get-apipresets) | List curated and algorithm test presets |
| GET | [`/api/presets/{preset_id}`](#get-apipresetspreset_id) | Load full Design DNA recipe for a preset |
| POST | [`/api/units/parse`](#post-apiunitsparse) | Parse decimal or fractional length into millimeters |
| POST | [`/api/preview`](#post-apipreview) | Generate deterministic 2D preview and validation |
| POST | [`/api/validate`](#post-apivalidate) | Run full refined manufacturing validation |
| POST | [`/api/multilayer`](#post-apimultilayer) | Generate aligned 1-12 physical layers and stack validation |
| POST | [`/api/jobs/{job_id}/cancel`](#post-apijobsjob_idcancel) | Cancel a running or queued geometry job |
| GET | [`/api/jobs/{job_id}/events`](#get-apijobsjob_idevents) | Stream job progress via Server-Sent Events (SSE) |
| POST | [`/api/export`](#post-apiexport) | Download verified SVG, DXF, PNG, or multilayer ZIP bundle |
| GET | [`/api/calibration/coupon.svg`](#get-apicalibrationcouponsvg) | Download 50x30 mm kerf calibration coupon SVG |
| GET | [`/api/benchmarks/gpu`](#get-apibenchmarksgpu) | Run CPU vs optional CUDA field benchmark |
| POST | [`/api/creative/surprise`](#post-apicreativesurprise) | Generate a lock-respecting Surprise Me design |
| POST | [`/api/creative/variations`](#post-apicreativevariations) | Generate 4-24 deterministic draft variations |
| POST | [`/api/creative/evolve`](#post-apicreativeevolve) | Evolve offspring from two or more parent recipes |
| POST | [`/api/reverse-engineer`](#post-apireverse-engineer) | Upload a design and recreate it as engine parameters |
| GET | [`/api/reverse-engineer/{job_id}`](#get-apireverse-engineerjob_id) | Read the progress and result of a recreation |
| POST | [`/api/reverse-engineer/{job_id}/cancel`](#post-apireverse-engineerjob_idcancel) | Stop a recreation |
| GET | [`/api/projects`](#get-apiprojects) | List saved local projects |
| POST | [`/api/projects`](#post-apiprojects) | Save or update a project in local SQLite storage |
| GET | [`/api/projects/{project_id}`](#get-apiprojectsproject_id) | Load a saved project and its revision history |
| DELETE | [`/api/projects/{project_id}`](#delete-apiprojectsproject_id) | Delete a saved project |
| GET | [`/api/ai/discover`](#get-apiaidiscover) | Find Ollama, vLLM, llama.cpp, and other model servers |
| POST | [`/api/ai/models`](#post-apiaimodels) | List the models of one server |
| POST | [`/api/ai/propose`](#post-apiaipropose) | Translate a natural-language design request into a validated parameter proposal |
| POST | [`/api/ai/name-design`](#post-apiainame-design) | Name a design after its geometry |

## System

### GET /api/info

**Describe Mandala Studio API service.** Return service metadata, documentation links, health route, and suggested first call. Idempotent, no side effects.

| Status | Answer |
|---|---|
| 200 | [ServiceInfoResponse](#serviceinforesponse) |

### GET /health

**Check service health.** Return liveness status and active geometry engine version. Idempotent, no side effects.

| Status | Answer |
|---|---|
| 200 | [HealthResponse](#healthresponse) |

## Capabilities

### GET /api/capabilities

**Fetch 80-parameter registry, constructions, and backend status.** Return the canonical 80-parameter registry, supplemental multilayer/envelope schemas, all registered constructions, engine manifest, cache stats, CUDA detection status, and AI enabled state. Read-only and idempotent.

| Status | Answer |
|---|---|
| 200 | See the description. |

### GET /api/presets

**List curated and algorithm test presets.** Return curated multi-shape presets (including Stella, Luna, Felce, Compass 12, and 7-layer stack) and optional per-algorithm test presets. Read-only.

| Parameter | Where | Type | Default | Meaning |
|---|---|---|---|---|
| `include_algorithms` | query | true or false | `true` | Include one auto-generated test preset per construction algorithm. |

| Status | Answer |
|---|---|
| 200 | See the description. |

### GET /api/presets/{preset_id}

**Load full Design DNA recipe for a preset.** Return the normalized Design DNA recipe for the requested preset ID. Read-only.

| Parameter | Where | Type | Default | Meaning |
|---|---|---|---|---|
| `preset_id` | path | text | required | Preset identifier from the preset catalog. |

| Status | Answer |
|---|---|
| 200 | See the description. |
| 404 | Preset ID not found. |

### POST /api/units/parse

**Parse decimal or fractional length into millimeters.** Parse mm, decimal inch, or fractional inch (e.g. '1/8') strings into exact millimeters without silent clamping. Pure computation.

Body (`application/json`):

| Field | Type | Default | Meaning |
|---|---|---|---|
| `raw` | text | required | Raw length string such as '1/8', '12 in', or '304.8 mm'. |
| `default_unit` | `mm`, `in` | `"mm"` | Unit assumed when no suffix is supplied. |

| Status | Answer |
|---|---|
| 200 | See the description. |
| 422 | Invalid length input. |

## Geometry

### POST /api/preview

**Generate deterministic 2D preview and validation.** Run the deterministic 3-representation geometry pipeline in draft or refined mode and return canonical contours, construction lines, envelope metrics, validation findings, and `used_parameters` (the settings this drawing depends on; the others have no effect on it). `parameter_notes` explains settings whose current value changes nothing here or was limited. Uses bounded in-memory stage cache; no disk writes.

Body (`application/json`):

| Field | Type | Default | Meaning |
|---|---|---|---|
| `recipe` | object | required | Design DNA JSON recipe dictionary. |
| `draft` | true or false | `false` | True for fast interactive draft, False for full validated tolerance. |
| `revision` | whole number (at least 0) | `1` | Monotonic client edit revision for cancellation and stale rejection. |
| `client_id` | text or null | empty | Optional per-tab client session ID for revision scoping. |
| `backend` | `auto`, `cpu`, `cuda` | `"auto"` | Requested compute backend. |

| Status | Answer |
|---|---|
| 200 | See the description. |
| 422 | Invalid recipe parameters. |

### POST /api/validate

**Run full refined manufacturing validation.** Run full-tolerance geometry generation and manufacturing validation (connectivity, web clearance, opening clearance, local cut density, kerf calibration). Read-only and repeatable without authentication. Invalid parameters return 422.

Body (`application/json`):

| Field | Type | Default | Meaning |
|---|---|---|---|
| `recipe` | object | required | Design DNA JSON recipe dictionary. |
| `draft` | true or false | `false` | True for fast interactive draft, False for full validated tolerance. |
| `revision` | whole number (at least 0) | `1` | Monotonic client edit revision for cancellation and stale rejection. |
| `client_id` | text or null | empty | Optional per-tab client session ID for revision scoping. |
| `backend` | `auto`, `cpu`, `cuda` | `"auto"` | Requested compute backend. |

| Status | Answer |
|---|---|
| 200 | See the description. |
| 422 | Invalid recipe parameters. |

### POST /api/multilayer

**Generate aligned 1-12 physical layers and stack validation.** Compute aligned multilayer physical stack (1-12 layers) with nesting containment, glue overlap area, registration holes, and per-layer validation. Read-only.

Body (`application/json`):

| Field | Type | Default | Meaning |
|---|---|---|---|
| `recipe` | object | required | Design DNA JSON recipe dictionary. |
| `draft` | true or false | `false` | True for fast interactive draft, False for full validated tolerance. |
| `revision` | whole number (at least 0) | `1` | Monotonic client edit revision for cancellation and stale rejection. |
| `client_id` | text or null | empty | Optional per-tab client session ID for revision scoping. |
| `backend` | `auto`, `cpu`, `cuda` | `"auto"` | Requested compute backend. |

| Status | Answer |
|---|---|
| 200 | See the description. |
| 422 | Invalid recipe or layer parameters. |

### POST /api/jobs/{job_id}/cancel

**Cancel a running or queued geometry job.** Mark an active geometry job as cancelled so obsolete work stops promptly.

| Parameter | Where | Type | Default | Meaning |
|---|---|---|---|---|
| `job_id` | path | text | required | Geometry job identifier returned by preview. |

| Status | Answer |
|---|---|
| 200 | See the description. |

### GET /api/jobs/{job_id}/events

**Stream job progress via Server-Sent Events (SSE).** Stream JSON progress events for a geometry job until completion, cancellation, or failure.

| Parameter | Where | Type | Default | Meaning |
|---|---|---|---|---|
| `job_id` | path | text | required | Geometry job identifier returned by preview. |

| Status | Answer |
|---|---|
| 200 | See the description. |

### POST /api/export

**Download verified SVG, DXF, PNG, or multilayer ZIP bundle.** Generate and return a direct browser download in SVG, DXF, PNG, or multilayer ZIP format from full-tolerance verified geometry. No authentication is required. Repeated downloads do not modify saved projects. Invalid parameters return 422. Hard manufacturing violations block manufacturing exports with 409 unless diagnostic SVG is explicitly requested. When the recipe's `export_profile.contour_lines` is true, lines showing which band passes over another are added on their own layer (SVG group `Weave` in blue, DXF layer `WEAVE`): they are marks to engrave, and cutting them would split the panel.

Body (`application/json`):

| Field | Type | Default | Meaning |
|---|---|---|---|
| `recipe` | object | required | Verified Design DNA recipe to export. |
| `format` | `svg`, `dxf`, `png`, `zip` | required | Target export file format. |
| `layer_index` | whole number or null (1 to 12) | empty | Optional 1-based layer index for single-layer export. |
| `stroke_width_mm` | number (0.05 to 2) | `0.2` | SVG hairline stroke width in mm. |
| `dxf_profile` | `modern`, `compatibility` | `"modern"` | DXF entity profile. |
| `png_mode` | `material`, `contour` | `"material"` | PNG render style. |
| `png_dpi` | whole number (72 to 1200) | `300` | PNG resolution in DPI. Each image is limited to 64 million pixels. |
| `png_background` | text | `"transparent"` | PNG background ('transparent', 'white', or hex color). |
| `allow_diagnostic` | true or false | `false` | Allow clearly marked red diagnostic SVG even when hard errors exist. |

| Status | Answer |
|---|---|
| 200 | See the description. |
| 409 | Export blocked by hard manufacturing violations. |
| 422 | Invalid recipe parameters or PNG over 64 million pixels. |

### GET /api/calibration/coupon.svg

**Download 50x30 mm kerf calibration coupon SVG.** Generate a known 50x30 mm rectangle with a 20x10 mm inner hole for physical scale and kerf calibration.

| Parameter | Where | Type | Default | Meaning |
|---|---|---|---|---|
| `kerf_mm` | query | number (0 to 1.5) | `0.0` | Optional kerf test value in mm. |
| `mode` | query | `off`, `external_cam`, `internal_engine` | `"off"` | Compensation mode. |

| Status | Answer |
|---|---|
| 200 | See the description. |

### GET /api/benchmarks/gpu

**Run CPU vs optional CUDA field benchmark.** Run warm/cold CPU vs optional CUDA benchmark with parity verification and safe fallback.

| Parameter | Where | Type | Default | Meaning |
|---|---|---|---|---|
| `grid_size` | query | whole number (64 to 1024) | `256` | Square field grid dimension. |

| Status | Answer |
|---|---|
| 200 | See the description. |

## Creative

### POST /api/creative/surprise

**Generate a lock-respecting Surprise Me design.** Sample a bounded seeded candidate respecting all locks, outer shape, frame, and manufacturing checks.

Body (`application/json`):

| Field | Type | Default | Meaning |
|---|---|---|---|
| `recipe` | object | required | Base Design DNA recipe whose locks and shape are respected. |
| `seed` | whole number or null | empty | Optional unsigned 32-bit seed for reproducible Surprise Me. |
| `allowed_families` | list of text or null | empty | Optional subset of parameter families to sample. |

| Status | Answer |
|---|---|
| 200 | See the description. |

### POST /api/creative/variations

**Generate 4-24 deterministic draft variations.** Generate draft variations of the current recipe that all look different, while respecting locked fields. The same `seed` gives the same set; without one, the recipe's own seed is used. Fewer than `count` come back when small changes do not give enough different drawings; `duplicates` counts the ones left out. Read-only.

Body (`application/json`):

| Field | Type | Default | Meaning |
|---|---|---|---|
| `recipe` | object | required | Parent Design DNA recipe. |
| `count` | whole number (4 to 24) | `12` | Number of variations to generate (4-24). |
| `strength` | number (0.05 to 1) | `0.35` | Mutation strength in [0.05, 1.0]. |
| `families` | list of text or null | empty | Optional participating parameter families. |
| `seed` | whole number or null | empty | Optional root seed. |

| Status | Answer |
|---|---|
| 200 | See the description. |

### POST /api/creative/evolve

**Evolve offspring from two or more parent recipes.** Combine compatible parameter groups from 2+ parent recipes, mutate unlocked fields, preserve lineage, and rank feasibility-first with diversity. The first parent sets the outer shape, manufacturing limits, and locks. The same `seed` gives the same offspring. Read-only.

Body (`application/json`):

| Field | Type | Default | Meaning |
|---|---|---|---|
| `parents` | list of object (at least 2 entries) | required | Two or more parent Design DNA recipes. |
| `offspring_count` | whole number (4 to 24) | `12` | Number of offspring to generate. |
| `mutation_rate` | number (0.05 to 0.9) | `0.25` | Unlocked field mutation probability. |
| `seed` | whole number (at least 0) | `20260999` | Deterministic seed for crossover and mutation. |

| Status | Answer |
|---|---|
| 200 | See the description. |

## Upload Design

### POST /api/reverse-engineer

**Upload a design and recreate it as engine parameters.** Reads an uploaded picture, SVG, DXF, or Mandala Studio recipe/ZIP (in a photo of a room or a book cover it first finds the design, and it straightens a photo taken at an angle), measures its panel shape, size, frame, rib width, and rotational symmetry, then searches all constructions and their parameters for the closest recreation. It also copies one repeating sector of the motif itself, for designs no construction can draw. Returns at once with a job ID; poll GET /api/reverse-engineer/{job_id} for progress and the result (usually 20 to 75 seconds, using most processor cores at low priority). Manufacturing limits (mfg.*), material profile, and export profile are copied from `current_recipe` and never changed. Each design is named after its geometry, not after the file. The file is processed in memory and not stored, and no project is created or changed. Not idempotent: every call starts a new job.

Body (`multipart/form-data`):

| Field | Type | Default | Meaning |
|---|---|---|---|
| `file` | file | required | PNG, JPG, WebP, BMP, GIF, TIFF, SVG, ASCII DXF, recipe JSON, or export ZIP; at most 25 MB. |
| `current_recipe` | text or null | empty | Optional Design DNA JSON of the open design. Its manufacturing limits and profiles are kept, and its width is the fallback size. |
| `width_mm` | number or null (50 to 1200) | empty | Finished width in mm. Leave out to use the size stored in an SVG or DXF, or else the laser bed, or else the current design's width. |
| `bed_width_mm` | number or null (50 to 5000) | empty | Width of the laser bed in mm; needs `bed_height_mm` too. Without `width_mm`, a picture becomes as large as the bed allows, and an SVG or DXF that is larger than the bed is reduced to it. Does not apply to a recipe or ZIP. |
| `bed_height_mm` | number or null (50 to 5000) | empty | Height of the laser bed in mm; needs `bed_width_mm` too. |
| `read_as` | `auto`, `dark`, `light`, `lines` | `"auto"` | How to read a picture: 'auto', 'dark' or 'light' regions are material, or thin cut 'lines'. Ignored for DXF and recipes. |

| Status | Answer |
|---|---|
| 202 | [ReverseEngineerJob](#reverseengineerjob) |
| 413 | The file is larger than 25 MB. |
| 422 | The file type is not supported, or no design was found in it. |
| 503 | Too many uploads are already waiting. |

### GET /api/reverse-engineer/{job_id}

**Read the progress and result of a recreation.** Returns the job state, and the recreated designs once the state is 'completed'. Read-only. The last few results are kept in memory and are lost when the service restarts.

| Parameter | Where | Type | Default | Meaning |
|---|---|---|---|---|
| `job_id` | path | text | required | Job identifier returned when the design was uploaded. |

| Status | Answer |
|---|---|
| 200 | [ReverseEngineerJob](#reverseengineerjob) |
| 404 | No job has this ID, or its result was already dropped. |

### POST /api/reverse-engineer/{job_id}/cancel

**Stop a recreation.** Asks a waiting or running job to stop and returns its state. A running job ends within a few seconds, so the returned state may still be 'running'. Idempotent: a finished job is left as it is.

| Parameter | Where | Type | Default | Meaning |
|---|---|---|---|---|
| `job_id` | path | text | required | Job identifier returned when the design was uploaded. |

| Status | Answer |
|---|---|
| 200 | [ReverseEngineerJob](#reverseengineerjob) |
| 404 | No job has this ID, or its result was already dropped. |

## Projects

### GET /api/projects

**List saved local projects.** Return all saved local SQLite projects ordered by last updated time. Read-only.

| Status | Answer |
|---|---|
| 200 | See the description. |

### POST /api/projects

**Save or update a project in local SQLite storage.** Validate and persist a Design DNA project and append a revision entry to local SQLite history.

Body (`application/json`):

| Field | Type | Default | Meaning |
|---|---|---|---|
| `id` | text or null | empty | Existing project ID to update, or null to create a new project. |
| `name` | text (1 to 120 characters) | required | Human-readable project name. |
| `recipe` | object | required | Design DNA recipe dictionary. |
| `is_favorite` | true or false | `false` | Whether project is starred as a favorite. |
| `is_template` | true or false | `false` | Whether project is saved as a reusable template. |
| `history_label` | text | `"Saved revision"` | Label recorded in project revision history. |

| Status | Answer |
|---|---|
| 200 | See the description. |

### GET /api/projects/{project_id}

**Load a saved project and its revision history.** Return a saved project's Design DNA recipe and revision history. Read-only.

| Parameter | Where | Type | Default | Meaning |
|---|---|---|---|---|
| `project_id` | path | text | required | Saved project identifier from the project list. |

| Status | Answer |
|---|---|
| 200 | See the description. |
| 404 | Project not found. |

### DELETE /api/projects/{project_id}

**Delete a saved project.** Delete a saved project and its revision history from local SQLite storage.

| Parameter | Where | Type | Default | Meaning |
|---|---|---|---|---|
| `project_id` | path | text | required | Saved project identifier from the project list. |

| Status | Answer |
|---|---|
| 200 | See the description. |
| 404 | Project not found. |

## AI

### GET /api/ai/discover

**Find Ollama, vLLM, llama.cpp, and other model servers.** Asks this computer for model servers: every port a program listens on (Linux), and the usual ports of Ollama, vLLM, llama.cpp, LM Studio, SGLang, LiteLLM, and text-generation-webui. Other computers are only asked when they are named in `extra_hosts`, on the usual ports or on the port given there. Servers that want an API key are listed with `needs_key`; no key is ever sent. Read-only and idempotent. Takes up to about five seconds.

| Parameter | Where | Type | Default | Meaning |
|---|---|---|---|---|
| `extra_hosts` | query | text or null (at most 1000 characters) | empty | Optional comma-separated computers to ask too, each with or without a port; at most 16. |

| Status | Answer |
|---|---|
| 200 | [DiscoverModelsResponse](#discovermodelsresponse) |

### POST /api/ai/models

**List the models of one server.** Asks one Ollama or OpenAI-compatible server which models it offers, with an API key when it needs one. The key goes to this server only and is not stored. Calls the given server and changes nothing.

Body (`application/json`):

| Field | Type | Default | Meaning |
|---|---|---|---|
| `endpoint_url` | text | required | Chat address of the server (ending in /api/chat or /v1/chat/completions). |
| `api_key` | text or null | empty | Optional bearer token, sent to this server only (never logged or saved). |
| `allow_external` | true or false | `false` | Explicit opt-in required for non-localhost endpoints. |

| Status | Answer |
|---|---|
| 200 | [ListModelsResponse](#listmodelsresponse) |
| 400 | Disallowed outbound endpoint. |
| 502 | The server did not answer, refused the key, or sent no model list. |

### POST /api/ai/propose

**Translate a natural-language design request into a validated parameter proposal.** Translate natural language into whitelisted JSON parameter operations validated strictly outside the model against locks, 5-shape rules, and complexity limits. When `findings` lists geometry alerts, the fix is checked at full tolerance before it is returned, which can take several seconds; a model's answer that leaves alerts is replaced by the built-in repair. `accepted` is false when there is nothing to apply. Never auto-applies or auto-exports.

Body (`application/json`):

| Field | Type | Default | Meaning |
|---|---|---|---|
| `prompt` | text (1 to 2000 characters) | required | Natural-language design adjustment request. |
| `recipe` | object | required | Current Design DNA recipe. |
| `findings` | list of object or null | empty | Optional active validation findings for alert-driven AI fixes. |
| `provider` | `mock`, `ollama`, `openai_compatible` | `"mock"` | AI translator provider. |
| `endpoint_url` | text | `"http://127.0.0.1:11434/api/chat"` | Local or external OpenAI-compatible provider endpoint URL. |
| `model_name` | text | `"llama3.2"` | Model identifier for Ollama or OpenAI-compatible server. |
| `api_key` | text or null | empty | Optional bearer token for paid/external endpoints (never logged or saved in recipes). |
| `allow_external` | true or false | `false` | Explicit opt-in required for non-localhost endpoints. |
| `user_opt_in` | true or false | `false` | Explicit per-request opt-in from Settings UI to use a configured live endpoint. |

| Status | Answer |
|---|---|
| 200 | See the description. |
| 400 | Proposal rejected or disallowed outbound endpoint. |
| 503 | Local AI provider unavailable. |

### POST /api/ai/name-design

**Name a design after its geometry.** Draws the design, sends the picture and the facts known by the engine (frame shape, repeats, constructions) to a vision model, and returns names that no saved project has. Uses the configured endpoint, or with provider 'mock' a vision model that the local Ollama already has in memory. Never fails because of the model: when none is available, it is not allowed, or its answer is not usable, built-in names are returned with the reason in `note`. Names of saved projects are read but never sent to the model. Stores nothing. Not idempotent: a model may choose other names next time. Usually takes 1 to 10 seconds.

Body (`application/json`):

| Field | Type | Default | Meaning |
|---|---|---|---|
| `recipe` | object | required | Design DNA recipe of the design to name. |
| `provider` | `mock`, `ollama`, `openai_compatible` | `"mock"` | Where to ask for names. 'mock' means no endpoint is set up: a vision model that the local Ollama already has in memory is used, if there is one. |
| `endpoint_url` | text | `"http://127.0.0.1:11434/api/chat"` | Chat endpoint of the provider; ignored for 'mock'. |
| `model_name` | text | `"llama3.2"` | Model identifier at that endpoint; ignored for 'mock'. |
| `api_key` | text or null | empty | Optional bearer token for paid/external endpoints (never logged or saved). |
| `allow_external` | true or false | `false` | Explicit opt-in required for non-localhost endpoints. |
| `user_opt_in` | true or false | `false` | Explicit per-request opt-in from Settings UI to use a configured live endpoint. |

| Status | Answer |
|---|---|
| 200 | [NameDesignResponse](#namedesignresponse) |
| 422 | The recipe is not valid. |

## Answers

The objects that the addresses above return.

### ServiceInfoResponse

| Field | Type | Meaning |
|---|---|---|
| `name` | text | Service name. |
| `version` | text | Service semantic version. |
| `description` | text | Concise service overview. |
| `docs` | text | Path to interactive Swagger UI documentation. |
| `openapi` | text | Path to OpenAPI JSON schema. |
| `health` | text | Path to health check endpoint. |
| `hint` | text | Suggested first API call for a new client. |

### HealthResponse

| Field | Type | Meaning |
|---|---|---|
| `status` | text | Health status string ('ok'). |
| `engine_version` | text | Geometry core engine version. |

### ReverseEngineerJob

| Field | Type | Meaning |
|---|---|---|
| `job_id` | text | Job identifier for polling and cancelling. |
| `state` | `queued`, `running`, `completed`, `cancelled`, `failed` | Job state. |
| `stage` | text | Current step in plain language. |
| `progress` | number | Approximate progress, 0 to 1. |
| `error` | text or null | Why the job failed, or null. |
| `result` | [ReverseEngineerResult](#reverseengineerresult) or null | The recreation, present once state is 'completed'. |

### DiscoverModelsResponse

| Field | Type | Meaning |
|---|---|---|
| `models` | list of [DiscoveredModel](#discoveredmodel) | Every model found, one entry each. |
| `count` | whole number | Number of entries in `models`. |
| `servers` | list of [DiscoveredServer](#discoveredserver) | Every server that answered, also those that need an API key. |
| `no_answer` | list of text | Entries of `extra_hosts` where no model server answered. |

### ListModelsResponse

| Field | Type | Meaning |
|---|---|---|
| `model_names` | list of text | Model identifiers the server offers. |

### NameDesignResponse

| Field | Type | Meaning |
|---|---|---|
| `name` | text | Recommended name, different from the names of all saved projects. |
| `alternatives` | list of text | Up to five other names that no saved project has. |
| `rationale` | text | One sentence on how the name reflects the geometry; empty when another name had to be chosen because the first was taken. |
| `classification` | text | Short technical description of the geometric structure. |
| `source` | `model`, `built_in` | 'model' when an AI model chose the names, 'built_in' when they were built from the recipe. |
| `model_name` | text or null | Model that chose the names, or null for built-in names. |
| `note` | text or null | Why no model was used, or null. |

### ReverseEngineerResult

| Field | Type | Meaning |
|---|---|---|
| `source` | `image`, `vector`, `recipe` | Kind of file that was uploaded. |
| `matches` | list of [DesignMatch](#designmatch) | Recreations, best first. A copy of the uploaded motif comes first when no mathematical construction is close. |
| `candidates_compared` | whole number | Number of engine designs drawn and compared with the upload. |
| `elapsed_s` | number | Search time in seconds. |

### DiscoveredModel

| Field | Type | Meaning |
|---|---|---|
| `provider` | `ollama`, `openai_compatible` | Value for `provider` in other /api/ai calls. |
| `software` | text | Server software: Ollama, vLLM, llama.cpp, LM Studio, SGLang, or 'OpenAI-compatible server'. |
| `label` | text | Software, address, and model in one line. |
| `endpoint_url` | text | Chat address for `endpoint_url` in other /api/ai calls. |
| `model_name` | text | Model identifier at that server. |
| `host` | text | Computer that answered. |
| `local` | true or false | True for this computer. Other computers need `allow_external` in later calls. |

### DiscoveredServer

| Field | Type | Meaning |
|---|---|---|
| `provider` | `ollama`, `openai_compatible` | Value for `provider` in other /api/ai calls. |
| `software` | text | Server software, as in `models`. |
| `base_url` | text | Address without a path. |
| `endpoint_url` | text | Chat address for `endpoint_url` in other /api/ai calls. |
| `local` | true or false | True for this computer. |
| `needs_key` | true or false | True when the server lists its models only with an API key; see POST /api/ai/models. |
| `model_names` | list of text | Models of this server; empty when it needs a key or holds no model. |

### DesignMatch

| Field | Type | Meaning |
|---|---|---|
| `score` | number | Correlation between the recreated and the uploaded material inside the frame: 0 is chance, 1 is identical. |
| `quality` | `exact`, `close`, `similar`, `loose`, `copy`, `evened` | 'exact' for a Mandala Studio file; 'close' from 0.85, 'similar' from 0.65, otherwise 'loose' for a mathematical construction with fitted parameters; 'copy' when the motif itself was taken from the upload and is repeated by the engine; 'evened' when an irregular design was rebuilt from its most regular sector, so its score is low by intention. |
| `construction` | text | Primary construction ID used by the recreation; 'uploaded_motif' for a copy. |
| `secondary_construction` | text | Secondary construction ID, or 'none'. |
| `measured` | [MeasuredDesign](#measureddesign) or null | Values measured from the upload, or null for a Mandala Studio recipe or ZIP. |
| `cleaned_image` | text or null | PNG data URI of the upload as it was read for this match (black is material), or null for a recipe. |
| `notes` | list of text | Plain-language remarks about assumptions and limits of this recreation. |
| `recipe` | object | Complete Design DNA recipe, ready for /api/preview, /api/export, or /api/projects. |
| `preview` | object | Full-tolerance preview with contours and manufacturing findings, as returned by /api/preview. |

### MeasuredDesign

| Field | Type | Meaning |
|---|---|---|
| `read_as` | `solid`, `reversed`, `lines`, `dark`, `light` | How the picture was read: 'solid' drawing on a page, 'reversed' (the page colour is the material), cut 'lines', or the forced 'dark'/'light' material. |
| `base_shape` | text | Fitted panel shape: circle, square, rectangle, hexagon, or octagon. |
| `polygon_orientation` | text | 'flat_top' or 'point_top'; only meaningful for hexagon and octagon. |
| `shape_overlap` | number | Agreement between the design's outline and the fitted panel shape, 0 to 1. |
| `width_mm` | number | Finished width used for the recreation, in mm. |
| `height_mm` | number | Finished height used for the recreation, in mm. |
| `width_source` | `request`, `file`, `laser_bed`, `current_design` | Where the width came from; 'laser_bed' for the largest size that fits the bed. |
| `frame_width_mm` | number or null | Measured solid frame width in mm, or null when the design has no solid frame. |
| `rib_width_mm` | number | Typical width of the solid parts inside the frame, in mm. |
| `symmetry_order` | whole number | Number of times the pattern repeats around its centre; 1 when no repeat was found. |
| `straightened_deg` | number | Rotation removed from the upload so the panel stands upright, in degrees. |

### ErrorBody

Returned with every error the app raises itself.

| Field | Type | Meaning |
|---|---|---|
| `code` | text | Machine-readable error code. |
| `message` | text | Human-readable error explanation. |
| `request_id` | text | Unique request identifier for troubleshooting. |
| `field_errors` | object | Per-field validation details. |

---

← [API Guide](API_GUIDE.md) · [Docs Hub](README.md) · [Recipe Format](RECIPE_FORMAT.md) →
