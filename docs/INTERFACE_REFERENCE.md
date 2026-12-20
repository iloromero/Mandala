[Home](../README.md) › [Docs Hub](README.md) › **Start Here**

# Interface Reference

Every button, field, and setting of the app, screen by screen. To learn the app step by step, start with the [User Guide](USER_GUIDE.md).

**Contents:** [Top bar](#top-bar) · [Left panel](#left-panel-settings-of-the-design) · [Canvas](#canvas) · [Status bar](#status-bar) · [Right panel](#right-panel) · [Settings window](#settings-window) · [Keyboard and mouse](#keyboard-and-mouse) · [Small screens](#small-screens)

![The workspace](images/workspace.png)

## Top bar

From left to right:

| Control | What it does |
|---|---|
| Name | Name of the design. It is used for the project and for file names |
| **Save** | Saves the design as a project. `Save*` means that the open project has unsaved changes, `Saved` that it has none |
| **Undo**, **Redo** | Up to 40 steps. Dragging a slider is one step |
| Presets | 22 ready-made designs with a search field; see [Presets](PRESETS.md). A preset opens as a new design, as large as the laser bed allows. `7L` marks a design with seven layers |
| Dice with a number | The seed, the starting number for everything random. A click chooses a new one. It only changes patterns and settings that use chance |
| **Surprise Me** | A random design that can be cut. See [Creative Tools](CREATIVE_TOOLS.md#surprise-me) |
| **Upload Design** | Recreates a picture or drawing. See [Recreating a Design](UPLOAD_DESIGN.md) |
| **Export** | Downloads the format used last. Only available when the badge says *Verified* |
| Arrow next to it | The [export menu](#export-menu) |
| Sun or moon | Light or dark theme |
| Gear | The [settings window](#settings-window) |
| Last button | Opens and closes the [right panel](#right-panel) |

### Export menu

![The export menu](images/export-menu.png)

| Control | What it does |
|---|---|
| Size, Kerf, Layers | What will be exported |
| **SVG (mm)**, **DXF**, **PNG**, **All Layers ZIP** | Download the file. See [Export Formats](EXPORT_FORMATS.md) |
| DXF Profile | *Modern* keeps full circles as circles. *Compat* writes closed polylines only, for older software |
| PNG DPI / Mode | 150, 300, or 600 dots per inch; filled material or contours |
| **Recipe JSON** | The design as a small file that the app can open again |
| **Kerf Coupon** | The 50 × 30 mm test piece from the [Calibration Guide](CALIBRATION_GUIDE.md) |

## Left panel: settings of the design

| Control | What it does |
|---|---|
| **Essentials** / **All 80** | The short list or every setting |
| Units | Millimetres or inches, for showing and typing. Designs are always stored in millimetres |
| Arrow at the top | Opens the preset again, or the recreated design after an upload. Undo brings your version back |
| Search | Finds settings by name, key, or help text |
| **No outer shape** | Cuts the design along its own edge. The frame, its ornaments, and its support bars are left out |
| **Contour lines only** | Shows and exports outlines instead of filled material. For uploaded woven bands it also adds the [crossing marks](EXPORT_FORMATS.md#crossing-marks) |
| Pinned favourites | The settings marked with a star |
| Ten groups | A click opens or closes a group. The arrow of a group resets all its unlocked settings |
| Envelope & Layout Options | Three more choices, explained [below](#envelope-and-layout-options) |

### One setting

| Part | What it does |
|---|---|
| Name | Hold the mouse over it for an explanation |
| Star | Adds it to the favourites |
| Lock | Keeps Surprise Me, Vary, Evolve, and the AI from changing it. A locked setting cannot be edited by hand either, except the size |
| Arrow | Back to the default value |
| Slider | Shows a quick draft while you drag. The exact drawing follows when you let go |
| Number field | Enter or leaving the field applies the value. The up and down keys change it by one step |
| *No effect on this design* | The current pattern does not read this setting |
| Another remark | Why the current value changes nothing here, or that it was limited |
| *Only active when…* | Another setting has to be changed first |

**Lengths** can be typed as `300`, `300 mm`, `30 cm`, `12 in`, `12"`, `1/8`, or `1 1/4 in`. A fraction without a unit is read as inches. Other numbers use the unit of the panel. A value outside the limits is refused with a message and never changed silently.

**Size** is shown in the measure that fits the shape:

| Shape | Measures |
|---|---|
| Circle | Diameter, radius |
| Square | Side length |
| Rectangle | Width, height, aspect ratio |
| Hexagon, octagon | Across flats, across corners, side length |

Each side can be 50 to 1200 mm. All 80 settings are described in the [Parameter Dictionary](PARAMETER_DICTIONARY.md).

### Envelope and layout options

| Option | What it does |
|---|---|
| Polygon orientation | A hexagon or octagon with a flat side or a point on top |
| Inscribed circle composition | Fits the pattern into a circle inside a panel with corners, adds a ring around it, and ties the ring to the corners |
| Multilayer stack discipline | *Strictly nested* lets every layer contain the one in front of it. *Artistic* allows layers that stick out, with a warning |

## Canvas

| View | What it shows |
|---|---|
| **Material** | The finished piece |
| **Cut Contours** | The lines the laser follows |
| **Construction** | The geometry behind the pattern |
| **Structural Checks** | The piece with a triangle at each place an alert is about |
| **Layer Stack** | All visible layers from the front. With one layer, it offers to make 3, 5, or 7 |
| **Exploded 3D** | The layers as solid sheets. Drag to turn, scroll to zoom, and move the slider to change the gap |

The five coloured dots change the colour of the material. *Parchment*, *Dark*, and *Alpha* (a checkerboard) change the background. Neither has an effect on exports.

**Buttons at the bottom right:**

| Button | What it does |
|---|---|
| + and − | Zoom, from 0.15 to 25 pixels per millimetre |
| Crosshair | Fits the design into the window |
| **1:1** | Real size on your screen, using the pixels per inch from [Appearance](#appearance) |
| Grid, ruler, **DIM** | Grid, rulers, and dimensions on and off. They are never exported |
| First compare button | The previous version and the current one in one picture, with a movable line between them |
| Second compare button | Both versions side by side |
| Arrows | Full screen |

## Status bar

| Part | Meaning |
|---|---|
| *Draft* | A quick drawing while a value is changing |
| *Validating* | The exact drawing is being calculated and checked |
| *Verified* | Checked and ready to export |
| *Blocked* | It cannot be cut. The alerts say why |
| Size | Outer size of what is cut |
| Openings, Pieces | Number of holes and of separate parts |
| Cut | Length of all cut lines in metres |
| Web | Narrowest rib. *(est)* marks an estimate |
| `EXCEEDS_BED` | The design is larger than your laser bed. A click opens the laser settings |
| Other alerts | Up to three. A click zooms to the place. See [Cutting Checks](MANUFACTURING.md) |
| **AI Fix Alerts** | Searches for changes that clear the alerts. Works without an AI model |
| **AI Improve Design** | The same button when there are no alerts: proposes a stronger frame, a richer border, or smoother corners |
| Time and `CPU` | How long the last drawing took, and what calculated it |

With several layers, the bar describes the front layer.

## Right panel

![The Vary, Evolve, Parts, and Files tabs](images/side-panel.png)

| Tab | What it is for |
|---|---|
| **Vary** | Random changes of your design. [Details](CREATIVE_TOOLS.md#vary) |
| **Evolve** | Mixes 2 to 4 designs. [Details](CREATIVE_TOOLS.md#evolve) |
| **Layers** | Turns the design into a stack of 1 to 12 sheets. [Details](LAYERS.md) |
| **Parts** | Leaves parts out of the drawing. Described below |
| **Files** | Projects and files. Described below |
| **AI** | Changes the design from a written request. [Details](AI_MODELS.md#the-ai-tab) |

### Parts

Lists what the drawing is made of: the outer shape and frame, the main pattern, and, if the design has them, the second pattern, support bars, border ornament, and corner ornaments. The eye leaves a part out of the drawing and of every export. At least one pattern has to stay. Parts that become loose are joined with small bridges.

### Files

| Control | What it does |
|---|---|
| Design name | The same name as in the top bar |
| **Save project** / **Save changes** | Saves a new project, or updates the open one |
| **Save a copy** | Saves a second project and leaves the first as it was |
| Saved projects | A click opens one. The bin deletes it after you confirm |
| **Download** | The design as a `.json` file |
| **Open a file** | Opens a `.json` file or an export ZIP with all its original settings |

Projects are stored on the computer that runs the app, so every browser sees the same list. Every save is noted in the project's history, which the [API](API_GUIDE.md#projects) shows.

## Settings window

Everything here is kept in the browser and saved at once. **Reset Defaults** resets all four pages, including the AI server and its key.

### AI & Models

![AI settings](images/settings-ai.png)

| Control | What it does |
|---|---|
| **Scan Local Models** | Looks for Ollama, vLLM, llama.cpp, LM Studio, and similar servers |
| Extra LAN hosts | Other computers to ask, separated by commas, with or without a port: `192.168.1.20, 192.168.1.21:9000` |
| **Use** | Chooses a model |
| **Use with API key** | Chooses a server that wants a key. Enter the key, then press **List models** |
| Quick choices | Fill in the usual address of a local server or a paid service |
| Provider Protocol | *Built-in Offline Optimizer* (no AI model), *Ollama*, or *OpenAI-Compatible* |
| Model Name | The model at that server |
| **List models** | Asks the server which models it offers |
| Endpoint URL | Address for requests |
| API Key | Stored in this browser only. It is cleared when you choose another server |
| Allow outbound requests | Needed for every server that is not on the computer running the app |

More in [AI Models](AI_MODELS.md).

### Laser & Material

![Laser and material settings](images/laser-settings.png)

| Control | What it does |
|---|---|
| Laser profiles | Fill in typical values for a machine. None counts as measured |
| Kerf coupon | Downloads the test piece |
| Bed width and height | Used for `EXCEEDS_BED`, for the size of presets, and for the size of uploaded pictures |
| Stock thickness | Thickness of the sheet. Ribs narrower than half of it raise an alert |
| Full kerf | Width of the cut. Entering a value ticks *I measured this kerf* |
| Kerf compensation | Who corrects for the kerf; see [Kerf](MANUFACTURING.md#kerf) |
| Minimum bridge, minimum opening, maximum cut density | Limits for the alerts |
| Cut speed, pierce delay, machine rate | Optional. With a speed, the API estimates cutting time, and with a rate also the cost. The app does not show them |
| **Apply Laser Profile to Current Design** | Copies all values into the open design |

A design keeps the limits it was saved with until you press this button. A kerf that you measured is also copied when you close the window.

### Appearance

| Control | What it does |
|---|---|
| Theme | Dark or light |
| Default display units | Millimetres or inches |
| Default canvas work surface | Background of the canvas |
| Monitor calibration (PPI) | Pixels per inch of your screen, for the 1:1 view. Hold a ruler against the screen to check it |
| Interactive draft debounce | How long the app waits while you drag before it draws, 70 ms by default. Raise it on a slow computer |

### Export & Compute

| Control | What it does |
|---|---|
| Default one-click export format | What the **Export** button downloads |
| DXF compatibility profile | As in the export menu |
| SVG hairline stroke width | Width of the cut lines in SVG files, 0.2 mm by default. Some laser programs only cut lines thinner than a certain width |
| PNG resolution | 150, 300, or 600 dots per inch |
| PNG background | Transparent or white |
| Compute backend preference | For the experimental GPU part. Drawing always uses the processor |

## Keyboard and mouse

| Key | What it does |
|---|---|
| `Ctrl`+`Z` (`Cmd` on a Mac) | Undo |
| `Ctrl`+`Shift`+`Z` | Redo |
| `F` | Fit the design into the window |
| `+` and `-` | Zoom |
| `Escape` | Close the upload window |
| Scroll | Zoom the canvas or the 3D view |
| Drag | Move the canvas, or turn the 3D view |

The keys do not work while a text field is active.

## Small screens

On a narrow window, the left panel is hidden behind the menu button at the top left, and some buttons show only their symbol. The preset list, the theme button, **Redo**, and the seed disappear as the window gets smaller.

---

← [User Guide](USER_GUIDE.md) · [Docs Hub](README.md) · [Presets](PRESETS.md) →
