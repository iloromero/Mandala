[Home](../README.md) › [Docs Hub](README.md) › **Design & Explore**

# Recreating a Design

**Upload Design** turns a picture or drawing into a design you can edit, size, and cut. This page explains what it reads, how it decides, and how to get the best result.

![An uploaded knot and its recreation](images/upload.png)

**Contents:** [Files](#files-it-reads) · [Step by step](#step-by-step) · [Size](#size) · [Read as](#read-as) · [The versions](#the-versions-you-get) · [The percentage](#what-the-percentage-means) · [What changes](#what-is-changed-so-that-it-can-be-cut) · [How it works](#how-it-works) · [Tips](#tips-for-a-good-result) · [Limits](#limits) · [Problems](#problems)

## Files it reads

| File | What happens |
|---|---|
| PNG, JPG, WebP, BMP, GIF, TIFF | Read as a picture, up to 80 million pixels |
| SVG | Drawn and then read. It keeps its real size when it has one in mm, cm, or inches. Very thin cut lines are read too |
| DXF (ASCII) | Read with its real size. Save a binary DXF as ASCII first |
| Recipe `.json`, export ZIP | Opened with the original settings. Nothing is recreated |

The largest file is 25 MB. The type is taken from the content, not from the file name.

The design does not have to fill the picture. It is also found on a wall, on a page, or on a book cover, and a photo taken at an angle of up to about 30° is straightened.

## Step by step

1. Press **Upload Design** and choose a file, or drop it on the window.
2. Wait, usually 20 to 75 seconds. Uploads are handled one at a time; a second one waits. **Cancel** stops the search.
3. Compare the versions with your picture. **Show as read** shows what was taken as material, in black.
4. Pick a version, and check the name.
5. Press **Use this design**. Undo brings the design before it back.

The design opens as a new one. Saving it does not replace the project that was open.

## Size

| You upload | Finished size |
|---|---|
| A picture | **The largest size that fits the laser bed** set under settings → **Laser & Material**, lying or standing |
| An SVG or DXF with a real size | That size, if it fits the bed. A larger one is reduced to the bed |
| Any file, with a **Finished width** entered | The width you entered, also when it is larger than the bed. A note tells you |
| A recipe or export ZIP | The size stored in it |

So a recreated picture never starts with the alert `EXCEEDS_BED`. The notes under the versions say which size was used and why. For example, a wide panel of 2:1 becomes 415 × 207.5 mm on a bed of 400 × 415 mm.

The full bed leaves no margin. Make the design a little smaller if your sheet or clamps need one. To use another laser, choose its profile before you upload.

## Read as

| Choice | When to use it |
|---|---|
| Automatic | Nearly always. Several readings are compared, and the best one is kept |
| Dark areas are material | Material and openings were swapped, and the drawing is dark |
| Light areas are material | The same, with a light drawing |
| Thin lines are cuts | The picture shows cut lines, not a filled shape |

After a change, press **Run again**.

## The versions you get

| Label | What it is |
|---|---|
| *Original parameters* | The file came from Mandala Studio |
| *Close match* | One of the 75 patterns draws the same design (85% or more). **All its settings work**, so it is the best basis for changes |
| *Similar, not the same* | A pattern comes near (65 to 84%) |
| *Loose match* | Only the nearest pattern |
| *Copy of your motif* | One repeating sector was taken from your picture. The engine repeats it exactly |
| *Your motif, evened out* | For hand-drawn or irregular art: the most regular sector, repeated all around |

In a copy, size, repeats, rib width, rotation, and frame stay adjustable. Settings that belong to a mathematical pattern have no effect on it.

When no pattern reaches 85%, the copy is offered first.

## What the percentage means

It says how well material and openings agree inside the frame: 0% is chance, and 100% is identical. A lower number is not always a fault. It also drops when hairlines were made wider or bridges were added so that the piece can be cut.

## What is changed so that it can be cut

- **Hairlines** thinner than your minimum rib width are made wider.
- **Loose parts** are held with small bridges. Equal parts get the same bridge, spread evenly around the centre.
- **The outline** becomes the nearest of the five panel shapes: circle, square, rectangle, hexagon, or octagon. A drawing without a frame gets a thin one. Tick **No outer shape** to cut along the edge of the motif instead.
- **Your limits stay.** Laser limits, material, and export settings of the open design are kept.

The notes say which of these happened. If alerts remain, use **AI Fix Alerts** after opening the design.

**Woven bands** keep their over and under crossings when the picture shows them. Tick **Contour lines only** to see and export them as [marks to engrave](EXPORT_FORMATS.md#crossing-marks).

## How it works

1. **Find the design.** If the picture shows more than the design, an object that looks the same when turned is searched for.
2. **Read it.** Material and openings are separated in one or more ways, the panel is straightened, and one of the five shapes is fitted.
3. **Measure it.** Frame, rib width, and the number of repeats are measured. Every ring keeps its own number of repeats, up to 144.
4. **Size it** for the laser bed, as described [above](#size).
5. **Search the patterns.** All 75 are drawn with these values and compared with the picture. The best are refined in smaller and smaller steps.
6. **Copy the motif.** All repeats of a sector are averaged, which evens out noise. One sector per ring zone is stored in the design.
7. **Check it** at full accuracy, with the same checks as every other design.
8. **Name it** after its geometry. See [Names](AI_MODELS.md#names-for-recreated-designs).

The search uses up to 24 processes at low priority and about 6 GB of memory at its peak.

## Tips for a good result

- Use a picture with at least 1000 pixels across the design, with even light.
- Crop away other objects if the wrong thing is found.
- An SVG or DXF gives a sharper result than a picture.
- For a photo, stand straight in front of the piece.
- For art with many fine rings, choose a larger laser bed or finished width, so fewer lines have to be made wider.

## Limits

- A heart, an animal, or any other free outline gets a panel around it.
- Colours and shading are not kept. Every place is either material or an opening.
- The copy stores at most one sector for each ring zone. Single details that appear once are lost if the rest repeats.
- The picture stays in memory and is not stored.

Please recreate only designs that you are allowed to copy.

## Problems

| Message or problem | What to do |
|---|---|
| *No openings were found inside an outline* | Choose another **Read as**, or use a picture with more contrast. |
| *Other uploads are still being recreated* | Wait a minute. Up to three uploads can wait. |
| *This panel is too long and narrow* | Sides have to be between 50 and 1200 mm. |
| Material and openings are swapped | Change **Read as** and press **Run again**. |
| Only the middle was recreated | Crop the picture to the design and try again. |
| The number of repeats is wrong | Change **Primary rotational order** after opening, or use a clearer picture. |
| The result is too dark | Choose a larger size, or lower **Ring material width**. |

The API has the same function: [Upload a design](API_GUIDE.md#upload-a-design).

---

← [Creative Tools](CREATIVE_TOOLS.md) · [Docs Hub](README.md) · [Layers](LAYERS.md) →
