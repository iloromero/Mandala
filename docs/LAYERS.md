[Home](../README.md) › [Docs Hub](README.md) › **Design & Explore**

# Layers

A design can be cut from 1 to 12 sheets that are stacked and glued. Layer 1 is the front. Every layer behind it has smaller openings, so you look down into steps.

![A design with five layers](images/layers.png)

**Contents:** [Make a stack](#make-a-stack) · [Settings](#settings) · [The list](#the-list-of-layers) · [How layers are made](#how-the-layers-are-made) · [Alignment holes](#alignment-holes) · [Export](#export) · [Assembly](#assembly) · [Problems](#problems)

## Make a stack

1. Open the **Layers** tab of the right panel.
2. Choose the number of layers. Three to five are a good start.
3. Look at **Layer Stack** and **Exploded 3D** above the canvas.
4. Change **Step width** until every layer shows.
5. Press **Export all layers (ZIP)**.

The preset *Stella 7-Layer Shadowbox* is a finished example.

## Settings

| Setting | Range | What it does |
|---|---|---|
| Number of layers | 1 to 12 | The total thickness is shown next to it |
| Step width | 0 to 6 mm | How far each layer shows past the one in front. Deeper layers get somewhat wider steps |
| Turn each layer | −45 to 45° | Turns every layer a little more than the one in front |
| Sheet thickness | 0.5 to 12 mm | Thickness of your material. The same number as **Stock thickness** |
| Solid back | on or off | The last layer is a full sheet without openings |
| Accent rings | on or off | Two rings on layer 3. Needs four layers or more |
| Alignment holes | none, two corners, four corners, top and bottom | Holes for pins |
| Preview colours | five palettes | Only for the picture, and for the PNG files in the ZIP |

One more choice is at the bottom of the left panel. **Multilayer stack discipline** is *strictly nested* by default: every layer contains the one in front of it, so nothing hangs in the air. *Artistic* allows overhangs.

## The list of layers

Each line shows the colour, the number of openings, and whether a layer cannot be cut. A click on a layer shows it alone; a second click shows all. The eye hides one layer in the picture. Hiding a layer does not remove it from the export.

## How the layers are made

1. Layer 1 is the design as it is.
2. Each following layer starts from the one in front of it, grows by the step width, and is cut off at the outer edge.
3. With **Turn each layer**, a turned copy of the front pattern is added.
4. Loose parts are joined with bridges. The smallest inner radius and the shortest line from the laser settings apply to every layer.
5. With **Solid back**, the last layer is the full outline. Without the outer shape, it follows the edge of the motif.
6. Alignment holes are cut through all layers.
7. Every layer is checked like a single design. See [Cutting Checks](MANUFACTURING.md).

## Alignment holes

The holes have a diameter of 3.2 mm, for pins of 3 mm or 1/8 inch. They sit as close to the outer edge as the minimum bridge width allows. Openings around them are filled, so there is solid material around every pin. They are in the same place on every sheet, including a solid back.

With kerf compensation by the *Internal Engine*, the holes are corrected as well.

## Export

**All Layers ZIP** contains one SVG, one DXF, and one PNG per layer. All have the same origin. **Do not centre the layers one by one** in your laser software, or they will no longer match. The content of the ZIP is listed under [Export Formats](EXPORT_FORMATS.md#zip).

**SVG**, **DXF**, and **PNG** export the front layer only. The ZIP is blocked as long as one layer cannot be cut.

## Assembly

1. Cut all sheets. Keep them in order; the file names are numbered from the front.
2. Sand off burn marks, and paint or stain the sheets now if you want different colours.
3. Put pins through the holes of the back sheet.
4. Add a thin layer of wood glue. Keep away from the edges of the openings.
5. Place the next sheet over the pins. Continue to the front.
6. Press the stack flat with weights until it is dry. Remove the pins, or cut them flush.

## Problems

| Problem | What to do |
|---|---|
| *Layer … has no openings left* | Use a smaller step width or fewer layers. |
| *Layer … overhangs …* | Choose *strictly nested*, or support the part when gluing. |
| A layer cannot be cut | Show it alone, and lower **Maximum depth** or raise **Ring material width**. |
| The pins do not fit | Measure the kerf. Without correction, holes come out larger by the kerf. |
| The layers look the same | Raise **Step width**, or choose another palette. |

---

← [Recreating a Design](UPLOAD_DESIGN.md) · [Docs Hub](README.md) · [Cutting Checks and Laser Settings](MANUFACTURING.md) →
