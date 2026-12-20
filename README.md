# Mandala Studio

**Design mandalas and decorative panels, and cut them with a laser.** Mandala Studio runs on your own computer, opens in a web browser, and needs no account, internet connection, graphics card, or AI model.

![The workspace with the Stella design](docs/images/workspace.png)

- **75 mathematical patterns and 80 settings**, from Flower of Life to Penrose tilings. [See all patterns](docs/PATTERN_GALLERY.md)
- **Ready to cut:** every design is checked for thin ribs, loose parts, and burnt areas before you export it in real size.
- **Recreates pictures:** upload a photo or drawing of a mandala, and get a design you can edit, sized for your laser.
- **Layers:** up to 12 sheets with alignment holes and a 3D preview.
- **Repeatable:** the same design always gives exactly the same cut lines.

**New here?** Read the [User Guide](docs/USER_GUIDE.md), or watch the video.

## Introduction Video

[![Watch the 3-minute Mandala Studio 1.1 walkthrough on YouTube](docs/video-poster.png)](https://youtu.be/MVPTKJkit8k)

*Watch the [3-minute walkthrough on YouTube](https://youtu.be/MVPTKJkit8k) (with narration and sound), or download the [full 1080p MP4](https://github.com/iloromero/Mandala/releases/download/v1.1.0/mandala-studio-intro.mp4) (2:55, 22 MB) and [English subtitles (SRT)](https://github.com/iloromero/Mandala/releases/download/v1.1.0/mandala-studio-intro.srt).*

<details>
<summary>Video Chapters</summary>

- `0:00` — **Opening**: Title card and the finished Stella design
- `0:13` — **First design**: Pick Compass 12, set the size, change repeats, and undo
- `0:30` — **75 patterns, 80 settings**: Switch presets, see unused settings marked, and drag Angular shift and Ring growth
- `0:57` — **New ideas**: Generate sets in Vary, pick two parents, and mix them in Evolve
- `1:19` — **Upload Design**: Recreate a sixfold knot SVG, compare versions, and open it on the canvas
- `1:38` — **Layers and 3D**: Five layers on Compass 12, 3.2 mm alignment holes, and Exploded 3D
- `1:57` — **Ready for the laser**: Profiles for many popular laser systems, bed size check, offline AI Fix Alerts, and the 50×30 mm kerf coupon
- `2:31` — **Save and export**: Save projects in Files and export SVG, DXF, PNG, or All Layers ZIP
- `2:47` — **Closing**: Where to find the User Guide and `docker compose up --build`

</details>

## Quick Start

With Docker:

```bash
git clone https://github.com/iloromero/Mandala.git
cd Mandala
docker compose up --build
```

Open <http://127.0.0.1:8000>. Projects are kept in the Docker volume `mandala_data`.

Without Docker, you need Python 3.11 or newer, [uv](https://docs.astral.sh/uv/), and Node.js 20 or newer:

```bash
cd backend && uv sync
cd ../frontend && npm install && npm run build
cd ../backend && .venv/bin/uvicorn mandala_api.main:app --host 127.0.0.1 --port 8000
```

[Installation and Operation](docs/INSTALLATION.md) covers running it as a service, other devices, backup, updates, and all environment variables.

## Documentation

Browse the **[Documentation Hub](docs/README.md)** for the full guided index, or jump straight in:

- **New here?** [User Guide](docs/USER_GUIDE.md) · [Installation and Operation](docs/INSTALLATION.md) · [Interface Reference](docs/INTERFACE_REFERENCE.md)
- **Design & explore:** [Pattern Gallery](docs/PATTERN_GALLERY.md) · [Presets](docs/PRESETS.md) · [Parameter Dictionary](docs/PARAMETER_DICTIONARY.md) · [Recreating a Design](docs/UPLOAD_DESIGN.md)
- **Prepare & cut:** [Cutting Checks and Laser Settings](docs/MANUFACTURING.md) · [Calibration Guide](docs/CALIBRATION_GUIDE.md) · [Export Formats](docs/EXPORT_FORMATS.md) · [Layers](docs/LAYERS.md)
- **Automate & extend:** [Command Line](docs/COMMAND_LINE.md) · [API Guide](docs/API_GUIDE.md) · [API Reference](docs/API_REFERENCE.md) · [Development](docs/DEVELOPMENT.md)

<details>
<summary>All 22 documentation pages</summary>

- **Start Here:** [Installation and Operation](docs/INSTALLATION.md) · [User Guide](docs/USER_GUIDE.md) · [Interface Reference](docs/INTERFACE_REFERENCE.md)
- **Design & Explore:** [Presets](docs/PRESETS.md) · [Pattern Gallery](docs/PATTERN_GALLERY.md) · [Parameter Dictionary](docs/PARAMETER_DICTIONARY.md) · [Creative Tools](docs/CREATIVE_TOOLS.md) · [Recreating a Design](docs/UPLOAD_DESIGN.md) · [Layers](docs/LAYERS.md)
- **Prepare & Cut:** [Cutting Checks and Laser Settings](docs/MANUFACTURING.md) · [Calibration Guide](docs/CALIBRATION_GUIDE.md) · [Export Formats](docs/EXPORT_FORMATS.md)
- **Automate & Connect:** [Command Line](docs/COMMAND_LINE.md) · [API Guide](docs/API_GUIDE.md) · [API Reference](docs/API_REFERENCE.md) · [Recipe Format](docs/RECIPE_FORMAT.md) · [AI Models](docs/AI_MODELS.md)
- **Architecture & Contributing:** [Development](docs/DEVELOPMENT.md) · [Generator Authoring Guide](docs/GENERATOR_AUTHORING.md) · [Capability Matrix](docs/CAPABILITY_MATRIX.md) · [Architecture Decision Record](docs/ADR.md) · [Benchmarks](docs/BENCHMARKS.md)

</details>

## What It Does

### Design

- **Five outer shapes:** circle, square, rectangle, hexagon, and octagon, from 50 to 1200 mm. Or no outer shape at all, cut along the edge of the motif.
- **80 settings in 10 groups**, with search, favourites, and locks. Settings without an effect on the current pattern are marked.
- **A second pattern** in the middle, or as small medallions around it.
- **Six views:** material, cut lines, construction, structural checks, layer stack, and 3D.
- **Millimetres and inches**, also as fractions such as `11 3/4 in`.
- **Undo** for 40 steps, and comparison with the previous version.

### Find ideas

- **Surprise Me** makes a random design that can be cut.
- **Vary** makes 8 to 24 versions of your design, as close to it or as far from it as you like.
- **Evolve** mixes two to four designs.

### Recreate a picture

![An uploaded knot and its recreation](docs/images/upload.png)

- Reads PNG, JPG, WebP, SVG, and DXF, also a photo of a piece on a wall, taken at a slight angle.
- Searches all 75 patterns for the one that draws the same design. If none does, it copies one repeating sector, so the design stays editable.
- **Fits your laser:** a picture becomes as large as the laser bed allows. An SVG or DXF keeps its real size, unless it is larger than the bed.
- Names the design after its geometry.

### Cut

- **Checks** for thin ribs, narrow openings, heat, loose parts, and the bed size, with **AI Fix Alerts** to repair them. The repair works offline and measures every change.
- **Bridges** for parts that would fall out.
- **Kerf** correction in your laser software or in the app, with a test piece to measure it.
- **Profiles** for Creality Falcon2 22W and A1 Pro 20W, and for CO₂, diode, fiber, and craft cutters.
- **1 to 12 layers** with a solid back and holes for alignment pins.
- **SVG, DXF, and PNG** in real size, and a ZIP with all layers, the test piece, and check sums.

### AI models (optional)

- **Finds servers by itself:** Ollama, vLLM, llama.cpp, LM Studio, SGLang, and others with an OpenAI-compatible API, on the computer where it is installed and on computers you name. Servers with an API key work too.
- **Changes designs from a written request.** The model only proposes settings. The app checks them, and nothing changes until you agree.
- **Nothing is sent to anybody** unless you choose a server. See [what is sent](docs/AI_MODELS.md#what-is-sent).

## Use It Without a Browser

```bash
cd backend
.venv/bin/mandala-cli validate --preset stella
.venv/bin/mandala-cli export --preset luna --format dxf --out luna.dxf
```

```bash
curl http://127.0.0.1:8000/api/info
```

See [Command Line](docs/COMMAND_LINE.md) and [API Guide](docs/API_GUIDE.md). The running app has interactive API pages at `/docs`.

## How It Is Built

```mermaid
flowchart LR
    UI["React + TypeScript Studio UI\n(2D Canvas + Three.js Exploded 3D)"] -->|HTTP JSON + SSE| API["FastAPI Server\n(mandala_api)"]
    API --> CORE["Headless Geometry Core\n(mandala_core)"]
    API --> DB["Local SQLite\n(Projects & History)"]
    API -.->|Disabled by Default| AI["Optional Local AI Adapter\n(Ollama / vLLM / llama.cpp / LM Studio)"]
    CORE --> REG["80-Parameter Registry +\n75 Constructions"]
    CORE --> PIPE["3-Rep Pipeline\nPrimitives -> Retained Solid -> Contours"]
    CORE --> MFG["Validation, Auto-Bridge,\nKerf & 1-12 Layers"]
    CORE --> EXP["Verified Exporters\nSVG / DXF / PNG / ZIP"]
    CORE -.->|Optional Opt-in| GPU["Isolated CUDA Field Backend\n(CuPy + CPU Parity)"]
```

Python with Shapely (GEOS) for the geometry, FastAPI for the server, and React with Three.js for the interface. Details are in [Development](docs/DEVELOPMENT.md).

## Good to Know

- The app has no login. Keep it on your own computer or in a network you trust.
- The checks know the geometry, not your material. Measure the [kerf](docs/CALIBRATION_GUIDE.md), make a small test cut first, and never leave a running laser alone.
- Please recreate only designs that you may copy.
