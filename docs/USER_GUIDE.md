[Home](../README.md) › [Docs Hub](README.md) › **Start Here**

# Mandala Studio User Guide

This guide takes you from a first design to files for the laser cutter. You need no experience with CAD or mathematics.

**Prefer to watch first?** [Watch the Mandala Studio 1.1 walkthrough on YouTube](https://youtu.be/MVPTKJkit8k) (2:55, with narration) or see the [chapter list in the README](../README.md#introduction-video).

This guide shows the usual way through the app. Every button and field is explained in the [Interface Reference](INTERFACE_REFERENCE.md), and the [README](../README.md#documentation) lists all other pages.

**Contents:** [Install](#1-install-and-start) · [First design in five minutes](#2-your-first-design-in-five-minutes) · [The screen](#3-the-screen) · [Settings](#4-change-a-design) · [New ideas](#5-find-new-ideas-vary-evolve-surprise-me) · [Upload a design](#6-recreate-a-picture-or-drawing) · [Parts](#7-leave-parts-out) · [Layers](#8-stack-several-layers) · [Alerts](#9-clear-the-alerts) · [Laser setup](#10-set-up-your-laser) · [Export and cut](#11-export-and-cut) · [Save and share](#12-save-back-up-and-share) · [AI](#13-the-ai-tab) · [Command line and API](#14-command-line-and-api) · [Problems](#15-when-something-goes-wrong)

## 1. Install and start

Mandala Studio runs on your own computer and opens in a web browser. It needs no account, and no internet connection once it is installed.

First get the code:

```bash
git clone https://github.com/iloromero/Mandala.git
cd Mandala
```

### With Docker (simplest)

```bash
docker compose up --build
```

Open <http://127.0.0.1:8000>. Press `Ctrl+C` in the terminal to stop. To let it run in the background, use `docker compose up --build -d`, and `docker compose down` to stop it. Your projects stay in the Docker volume `mandala_data`.

### Without Docker (Linux or macOS)

You need Python 3.11 or newer, [uv](https://docs.astral.sh/uv/), and Node.js 20 or newer.

```bash
cd backend && uv sync
cd ../frontend && npm install && npm run build
cd ../backend && .venv/bin/uvicorn mandala_api.main:app --host 127.0.0.1 --port 8000
```

Open <http://127.0.0.1:8000>.

### Use it from other devices

Both ways above only answer on the same computer. To open the app from a tablet or another computer in your home network, start it with `--host 0.0.0.0`, or change `127.0.0.1:8000:8000` to `8000:8000` in `docker-compose.yml`. The app has no password, so do this only in a network you trust and never open it to the internet.

### Update

```bash
git pull
```

Then run the same install commands again. Designs from older versions keep their drawing. More about operation, backup, and settings is in [Installation and Operation](INSTALLATION.md).

## 2. Your first design in five minutes

1. **Pick a start.** Open the preset list at the top and choose one, for example *Compass 12*.
2. **Set the size.** A preset starts as large as your laser bed allows, 400 mm on the Creality Falcon2 22W. Type another diameter or side length in the left panel. `300`, `12 in`, and `11 3/4 in` all work.
3. **Change one thing.** Move **Primary rotational order** to change how often the pattern repeats. Press **Undo** if you do not like it.
4. **Clear the alerts.** If the bar at the bottom shows `THIN_WEB` or another alert, press **AI Fix Alerts**, then **Apply**.
5. **Save.** Press **Save** at the top.
6. **Export.** Open the arrow next to **Export** and press **SVG** or **DXF**. The file has the real size in millimetres.

Before you cut the first real piece, read [Set up your laser](#10-set-up-your-laser).

## 3. The screen

![The workspace with the Stella design](images/workspace.png)

| Where | What it does |
|---|---|
| Top bar | Name, **Save**, **Undo**/**Redo**, presets, seed, **Surprise Me**, **Upload Design**, **Export**, light or dark theme, settings (gear) |
| Left | All settings of the design |
| Middle | The drawing. Scroll to zoom, drag to move |
| Right | Side panel with **Vary**, **Evolve**, **Layers**, **Parts**, **Files**, and **AI**. The last button of the top bar opens it |
| Bottom | Size, number of openings, cut length, narrowest web, and alerts |

**Views above the drawing**

- **Material** shows the finished piece. The coloured dots change the material colour.
- **Cut Contours** shows the lines the laser follows.
- **Construction** shows the geometry behind the pattern.
- **Structural Checks** marks the places the alerts are about.
- **Layer Stack** and **Exploded 3D** show a design with several layers.

**Buttons below the drawing:** zoom, fit to window, real size (1:1), grid, rulers, dimensions, two ways to compare with the version before, and full screen.

**Keys:** `Ctrl+Z` undo, `Ctrl+Shift+Z` redo, `F` fit to window, `+` and `-` zoom.

**The badge at the bottom left:** *Draft* and *Validating* mean the design is still being calculated. *Verified* means it can be exported. *Blocked* means it cannot be cut yet; the alerts say why.

## 4. Change a design

**Essentials** shows the settings you need most, and **All 80** shows everything. The search field finds a setting by name or by what it does. Try "swirl" or "corner".

The icons next to each setting:

- **Star:** keep the setting in the favourites at the top.
- **Lock:** protect it from Surprise Me, Vary, Evolve, and the AI. Size and laser limits are locked from the start. Open the lock to edit a locked setting; a size can always be edited.
- **Arrow:** back to the default value.

*No effect on this design* under a setting means the current pattern does not use it. Choose another **Primary construction** and it may come to life.

### What to change for which result

| I want… | Setting |
|---|---|
| another pattern | **Primary construction** (75 to choose from) |
| more or fewer repeats | **Primary rotational order**, or **Petal / lobe count** |
| more or less detail | **Maximum depth**, **Ring / band count** |
| thicker or thinner ribs | **Ring material width** |
| petals that curve to one side, like a pinwheel | **Reflection** on *off* |
| every second petal turned | **Symmetry type** on *alternating radial*, then **Alternating motif rotation** |
| a spiral turned into a mirrored pattern | **Reflection** on *local motif* or *whole sector* |
| slanted or wheel-like bars to the frame | **Bridge orientation** with **Bridge count** above 0 |
| a second pattern in the middle | **Secondary construction** |
| a hole in the middle | **Central opening radius** |
| a wider or fancier frame | **Frame material width**, **Frame treatment**, **Border ornament** |
| no frame at all | the checkbox **No outer shape** |
| outlines instead of filled material | the checkbox **Contour lines only** |

### Move the rings

These settings work with every pattern. Ribs keep their width and stay joined.

![Eight versions of one design with different ring settings](images/ring-settings.png)

| Setting | What it does |
|---|---|
| **Ring growth ratio** | Above 1, each ring is wider than the one inside it. Below 1, the centre opens up. |
| **Ring spacing** | Average distance between the rings in millimetres. 0 divides the panel evenly. |
| **Distribution** | Ready-made ways to space the rings. *Edge following* bends them towards the corners of the panel. |
| **Angular shift per ring** | Turns every ring a little more than the one outside it, which gives a swirl. |
| **Scale jitter**, **Rotation jitter** | Random ring widths and angles. Press the dice in the top bar for another result. |

### Shape the ribs and motifs

![Eight examples of rib and motif settings](images/rib-settings.png)

| Setting | What it does | Where it works |
|---|---|---|
| **Curve tension** | Above 0.5 pulls curves straight, below 0.5 smooths them. | Patterns with curved ribs |
| **Motif corner rounding** | Rounds pointed ribs. | Patterns with corners |
| **Motif orientation** | Turns petals, drops, and other motifs sideways, upright, or every second one around. | Lotus, teardrops, pinecone, quatrefoil, gothic tracery, medallions |
| **Child count** | Number of new branches at every fork. | Branching veins, Pythagoras tree, Barnsley fern |
| **Second pattern repeats** | How often the second pattern repeats. 0 follows the main pattern. | With a secondary construction |
| **Second pattern medallions** | Puts small round copies of the second pattern around the centre. 1 fills every place. | With a secondary construction |

### Mirror and turn the repeats

![Eight examples of reflection, alternating rotation, and bridge orientation](images/symmetry-settings.png)

| Setting | What it does |
|---|---|
| **Reflection** | *Off* curves all repeats to the same side. *Local motif* mirrors every repeat in itself, and *whole sector* makes neighbours mirror images of each other. Most patterns are mirrored already and only react to *off*; the app tells you |
| **Alternating motif rotation** | Turns every second repeat. Set **Symmetry type** to *alternating radial* first |
| **Bridge orientation** | Direction of the bars to the frame and of the bridges that hold loose parts |

All 80 settings with their limits are in the [Parameter Dictionary](PARAMETER_DICTIONARY.md). Pictures of all patterns are in the [Pattern Gallery](PATTERN_GALLERY.md), and of all presets in [Presets](PRESETS.md).

## 5. Find new ideas: Vary, Evolve, Surprise Me

![The Vary, Evolve, Parts, and Files tabs](images/side-panel.png)

**Surprise Me** replaces the design with a random one that can be cut. Press it again for another, or Undo to go back.

**Vary** makes a set of changed versions of your design.

1. Choose **How many**.
2. Choose the **Strength**: the chance that each setting changes, and how far it may move. At 10–20% the result stays close to your design. At 60% and more you get new patterns.
3. Press **Generate**. Press it again for a new set.
4. **Use** puts a version on the canvas. **+ Parent** picks it for mixing.

**Evolve** mixes two to four designs.

1. Pick parents with **+ Parent** in the Vary tab, or load any design and press **Add the design on the canvas**.
2. Press **Mix parents**. Each child takes its pattern, layout, and border from different parents.
3. Pick the best children as new parents and mix again.

The first parent decides the outer shape, the laser limits, and the locks. Lock a setting if you want it to stay the same in all results. More in [Creative Tools](CREATIVE_TOOLS.md).

## 6. Recreate a picture or drawing

**Upload Design** turns a picture or drawing of a mandala into a design you can edit.

![An uploaded knot and its recreation](images/upload.png)

1. Press **Upload Design** and choose a PNG, JPG, WebP, SVG, or DXF file. A photo of a piece on a wall works too, also when taken from a slight angle.
2. A picture becomes as large as your laser bed allows, so choose your laser in the settings first. An SVG or DXF keeps its own size, unless it is larger than the bed. To get another size, enter the **Finished width**. If the result has material and openings swapped, change **Read as** and press **Run again**.
3. Wait 20 to 75 seconds.
4. Compare the versions with your picture on the left. **Show as read** shows which parts were taken as material. The percentage says how well material and openings agree with your picture; it is lower when hairlines had to be made wider, or bridges added, so that the piece can be cut.
5. Check the **Name**. It describes the geometry, for example *Spiral Ring Filigree*. Pick one of the other suggestions or type your own.
6. Press **Use this design**.

The name comes from an AI model that looks at the drawing: the one set under settings → **AI & Models**, or else a vision model that Ollama on the same computer already has in memory. Without a model, the name is built from the measured shape and repeats, for example *Twelvefold Compass Rosette*.

More about files, sizes, and the versions is in [Recreating a Design](UPLOAD_DESIGN.md).

The uploaded picture stays on your computer and is not stored. If you set up a paid AI service, a drawing of the recreated design is sent to it for the name. Please recreate only designs you may copy.

## 7. Leave parts out

The **Parts** tab lists what the drawing is made of: frame, main pattern, second pattern, support bars, and ornaments. Press the eye to leave a part out of the drawing and every export. Press it again to bring it back.

## 8. Stack several layers

A design can be cut from up to 12 sheets that are glued on top of each other. Every sheet behind the front one has smaller openings, so you look down into steps.

![A design with five layers](images/layers.png)

1. Open the **Layers** tab and choose the number of layers.
2. **Step width** sets how far each layer shows behind the one in front.
3. **Turn each layer** rotates the layers against each other.
4. **Sheet thickness** is the thickness of your material. It is the same number as **Stock thickness** in the settings.
5. **Solid back** makes the last sheet a full plate.
6. **Alignment holes** adds holes of 3.2 mm for 3 mm or 1/8 inch pins. They are in the same place on every sheet.
7. Press **Export all layers (ZIP)**.

Click a layer in the list to see it alone. If a layer has no openings left, use a smaller step width or fewer layers.

![The same design as separated sheets](images/exploded-3d.png)

All settings are explained in [Layers](LAYERS.md).

**To glue the stack:** put pins through the holes of the back sheet, add a thin layer of wood glue, place the next sheet over the pins, and press the stack flat until it is dry.

## 9. Clear the alerts

Click an alert to see the place. **AI Fix Alerts** searches for small changes that clear the alerts and shows them before anything changes. Despite its name, it works offline, without an AI model, unless you set one up.

| Alert | Meaning | What helps |
|---|---|---|
| `THIN_WEB` | A rib is narrower than your minimum and may break | Wider ribs, less depth, fewer repeats |
| `THIN_FOR_STOCK` | A rib is narrower than half the sheet thickness | Wider ribs or a thinner sheet |
| `NARROW_OPENING` | An opening is too small to cut cleanly | Less detail, thinner ribs |
| `HIGH_CUT_DENSITY` | Many cuts close together can burn the material | Less detail, a larger panel |
| `UNCALIBRATED_KERF` | You have not entered the cutting width of your laser | [Set up your laser](#10-set-up-your-laser) |
| `EXCEEDS_BED` | The design is larger than your laser bed, also when turned by 90° | Smaller size, or correct the bed size in the settings. On the Falcon2 22W (400 × 415 mm), a square or circle can be up to 400 mm. Presets and recreated pictures are sized to your bed; saved projects keep their size |
| `DISCONNECTED_ISLANDS` | Parts would fall out | Set **Island handling** to *auto bridge* |

A design with yellow alerts can be exported. `DISCONNECTED_ISLANDS` and geometry errors block the export.

How each check measures is described in [Cutting Checks](MANUFACTURING.md).

With several layers, the bar at the bottom checks the front layer. A layer that cannot be cut is marked in the Layers tab.

## 10. Set up your laser

![Laser and material settings](images/laser-settings.png)

A laser removes a thin line of material, the **kerf**, usually 0.05 to 0.3 mm wide. Measure it once for each material:

1. Open the settings (gear) and choose **Laser & Material**.
2. Pick the profile closest to your machine. The *Creality Falcon2 22W* is the default. Profiles hold typical values, and none of them counts as measured.
3. Check the size of your laser bed and the thickness of your material. New designs start at the largest size that fits this bed. Make them a little smaller if your sheet or clamps need a margin.
4. Press **Download 50×30 mm Kerf Coupon** and cut it with kerf compensation switched off in your laser software.
5. Measure the piece and calculate the kerf as described in the [Calibration Guide](CALIBRATION_GUIDE.md).
6. Enter it under **Measured Full Kerf**. This also ticks **I measured this kerf**, and the alert `UNCALIBRATED_KERF` disappears.
7. Choose who corrects for the kerf:
   - **External CAM:** your laser software does it. This is the usual choice.
   - **Internal Engine:** Mandala Studio does it. Switch the correction off in your laser software, or it is applied twice.
8. Press **Apply Laser Profile to Current Design**.

Two more limits are in the left panel under **Manufacturing**: **Minimum internal radius** rounds the corners of openings, and **Minimum segment length** merges tiny line pieces for lasers that stutter on curves. Open their lock to change them.

## 11. Export and cut

![The export menu](images/export-menu.png)

| Format | Use it for |
|---|---|
| **SVG** | LightBurn, Inkscape, Illustrator, and most craft cutters |
| **DXF** | CAD and CAM software. If circles are not read correctly, choose the **Compat** profile |
| **PNG** | Pictures and previews, with a transparent background |
| **All Layers ZIP** | All sheets as SVG and DXF, with a kerf coupon, notes, and the recipe |

1. Wait until the badge says **Verified**.
2. Open the arrow next to **Export** and press the format.
3. Import the file and **check the size** in your laser software. If it is off, set the import units to millimetres.
4. Cut the inner openings first and the outer edge last. In DXF files they are on the layers `CUT_INNER` and `CUT_OUTER`.
5. In a DXF file, alignment holes are on the layer `REGISTRATION`; cut them too. The layer `WEAVE` holds marks to engrave. **Do not cut `WEAVE` lines**; they would split the panel.
6. Cut a small test first, and never leave a running laser alone.

Each PNG can contain up to 64 million pixels. If a large panel exceeds that limit, choose a lower DPI. This changes the image resolution and leaves the design dimensions alone.

With several layers, SVG, DXF, and PNG contain only the front sheet, including its alignment holes. Use the ZIP for all of them. What each file contains is listed in [Export Formats](EXPORT_FORMATS.md).

## 12. Save, back up, and share

- **Save:** enter a name in the **Files** tab and press **Save project**. Later, **Save changes** updates it and **Save a copy** keeps the old one.
- **Open:** click a project in the list.
- **Presets are safe:** loading one starts a new design and never overwrites your project.
- **Share one design:** press **Download** for a small `.json` file. The other person presses **Open a file**.
- **Back up everything:** stop the app and copy `backend/data/mandala_studio.db`. With Docker:

```bash
docker compose cp mandala-studio:/app/data/mandala_studio.db ./mandala-backup.db
```

A saved design always draws the same way, because all settings and the seed are stored with it.

## 13. The AI tab

The built-in assistant works offline. It repairs alerts and understands a few simple requests, such as "12-fold circle" or "Prepare seven 1/8-inch layers. Introduce circles on layer three and make the back solid."

For free wording, connect a language model under settings → **AI & Models**. **Scan Local Models** finds Ollama, vLLM, llama.cpp, LM Studio, and similar servers on your own computer. For a server on another computer, enter its address first, with the port if it is an unusual one. [AI Models](AI_MODELS.md) explains every step. A paid service works too. With a paid service, your request and the design settings are sent to that company, and you must allow this first. The key is stored only in your browser.

The AI only proposes changes to settings. Nothing changes until you press **Apply**, and locked settings stay.

## 14. Command line and API

Without a browser, from the `backend` folder:

```bash
.venv/bin/mandala-cli presets
.venv/bin/mandala-cli validate --recipe my-design.json
.venv/bin/mandala-cli export --recipe my-design.json --format dxf --out my-design.dxf
```

`my-design.json` is a file from **Files → Download**. All commands are in [Command Line](COMMAND_LINE.md). Every function of the app is also available over HTTP; start with the [API Guide](API_GUIDE.md). The running app documents it at <http://127.0.0.1:8000/docs>.

## 15. When something goes wrong

| Problem | What to do |
|---|---|
| The page stays on "Initializing" | Check the terminal for an error, then reload the page. |
| The page shows "Not Found" | The interface was not built. Run `npm run build` in `frontend` and start the app again. |
| Port 8000 is in use | Add another port, for example `--port 8010`. With Docker, change `127.0.0.1:8000:8000` to `127.0.0.1:8010:8000`. |
| The export button is grey | The design is still being calculated, or it is blocked. Read the badge and the alerts. |
| A setting cannot be moved | It is locked (open the lock), or the text below it says what it needs. |
| A setting changes nothing | Look for *No effect on this design* and try another pattern. |
| The scan finds no AI model | [AI Models](AI_MODELS.md#problems) lists the usual reasons. |
| Drawing is slow | Lower **Maximum depth** or **Ring / band count**. |
| The pattern is too dark or closes up | Make the ribs thinner or the panel larger, or lower **Maximum depth**. |
| The cut piece is slightly too small | Measure the kerf: [Set up your laser](#10-set-up-your-laser). |

---

← [Installation and Operation](INSTALLATION.md) · [Docs Hub](README.md) · [Interface Reference](INTERFACE_REFERENCE.md) →
