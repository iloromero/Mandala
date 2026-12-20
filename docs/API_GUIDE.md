[Home](../README.md) › [Docs Hub](README.md) › **Automate & Connect**

# API Guide

Every function of the app is available over HTTP, so you can use it from your own programs. This guide shows the common tasks. All addresses and fields are in the [API Reference](API_REFERENCE.md), and the running app has an interactive version at <http://127.0.0.1:8000/docs>.

**Contents:** [Basics](#basics) · [Get a design](#get-a-design) · [Draw and check](#draw-and-check) · [Export](#export) · [Layers](#layers) · [Creative tools](#creative-tools) · [Upload](#upload-a-design) · [Projects](#projects) · [AI](#ai) · [Errors](#errors) · [Complete example](#complete-example)

## Basics

- The address is `http://127.0.0.1:8000`, unless you chose another port.
- Requests and answers are JSON, except uploads and downloaded files.
- There is no login; see [Safety](INSTALLATION.md#safety-and-privacy).
- The server keeps no state between requests, apart from saved projects and running uploads. You send the complete [recipe](RECIPE_FORMAT.md) each time.
- Web pages from other addresses are refused by the browser, except from `localhost:5173` and `localhost:8000`.

```bash
B=http://127.0.0.1:8000
curl $B/health
curl $B/api/info
curl $B/api/capabilities     # every setting, pattern, and option
```

The examples below use `curl` and [`jq`](https://jqlang.org).

## Get a design

```bash
curl -s $B/api/presets | jq -r '.presets[].id'
curl -s $B/api/presets/compass_12 | jq .recipe > recipe.json
jq '.parameters["symmetry.order"] = 16 | .name = "Compass 16"' recipe.json > mine.json
```

## Draw and check

```bash
jq '{recipe: .}' mine.json | curl -s $B/api/preview -H 'Content-Type: application/json' -d @- > preview.json
jq '.preview.validation | {status, opening_count, total_cut_length_mm, narrowest_bridge_mm}' preview.json
```

| Field of `preview` | Content |
|---|---|
| `contours` | Closed cut lines in mm, the origin in the middle, Y pointing down |
| `validation` | The [check report](MANUFACTURING.md#numbers-in-the-report) |
| `envelope` | Outer shape and size |
| `used_parameters` | The settings this drawing depends on |
| `bridges_added` | Bridges for loose parts |
| `geometry_hash` | Check sum of the drawing |

With `"draft": true`, the drawing is faster and coarser.

An interactive program can send `client_id` and a rising `revision`. An older request of the same client is then given up, and its answer has `"cancelled": true`.

## Export

```bash
jq '{recipe: ., format: "dxf"}' mine.json |
  curl -s $B/api/export -H 'Content-Type: application/json' -d @- -o mine.dxf

jq '{recipe: ., format: "png", png_dpi: 150, png_background: "white"}' mine.json |
  curl -s $B/api/export -H 'Content-Type: application/json' -d @- -o mine.png
```

A design that cannot be cut gives status 409. Add `-f` to let `curl` report it. With `"format": "svg", "allow_diagnostic": true` you get a drawing with red lines instead.

`layer_index` exports one layer, counted from the front. Formats are explained in [Export Formats](EXPORT_FORMATS.md).

## Layers

```bash
jq '.multilayer.layer_count = 5 | .multilayer.registration_placement = "two_corners"' mine.json > stack.json
jq '{recipe: .}' stack.json | curl -s $B/api/multilayer -H 'Content-Type: application/json' -d @- |
  jq '.stack | {total_thickness_mm, stack_valid, openings: [.layers[].validation.opening_count]}'
jq '{recipe: ., format: "zip"}' stack.json |
  curl -s $B/api/export -H 'Content-Type: application/json' -d @- -o stack.zip
```

## Creative tools

```bash
jq '{recipe: ., count: 8, strength: 0.3, seed: 1}' mine.json |
  curl -s $B/api/creative/variations -H 'Content-Type: application/json' -d @- > set.json
jq '.tiles[0].recipe' set.json > variation.json

jq -s '{parents: ., offspring_count: 12, seed: 7}' mine.json variation.json |
  curl -s $B/api/creative/evolve -H 'Content-Type: application/json' -d @- | jq '.offspring[0].recipe' > child.json
```

The same seed gives the same result. `families` limits the changes to some groups, for example `["symmetry", "motif_geometry"]`. The names are in `registry.family_order` of `/api/capabilities`.

## Upload a design

The search takes 20 to 75 seconds, so it runs as a job:

```bash
JOB=$(curl -s $B/api/reverse-engineer -F file=@mandala.jpg -F bed_width_mm=400 -F bed_height_mm=415 | jq -r .job_id)

while true; do
  curl -s $B/api/reverse-engineer/$JOB > job.json
  case $(jq -r .state job.json) in queued|running) sleep 2 ;; *) break ;; esac
done

jq -r '.error // empty, (.result.matches[]? | "\(.quality) \(.score) \(.measured.width_mm) mm")' job.json
jq '.result.matches[0].recipe' job.json > recreated.json
```

| Field | Meaning |
|---|---|
| `bed_width_mm`, `bed_height_mm` | The laser bed. A picture becomes as large as it allows, and a drawing with a real size is only reduced when it is too large. Send both |
| `width_mm` | A fixed finished width. It wins over the bed |
| `current_recipe` | A recipe whose laser limits and export settings are kept |
| `read_as` | `auto`, `dark`, `light`, or `lines` |

`measured.width_source` says where the size came from: `request`, `file`, `laser_bed`, or `current_design`. Results are kept in memory only, so read them soon. More in [Recreating a Design](UPLOAD_DESIGN.md).

## Projects

```bash
jq '{name: .name, recipe: .}' mine.json | curl -s $B/api/projects -H 'Content-Type: application/json' -d @- > saved.json
ID=$(jq -r .project.id saved.json)
curl -s $B/api/projects | jq -r '.projects[] | "\(.id) \(.name)"'
curl -s $B/api/projects/$ID | jq '.project.history'
curl -s -X DELETE $B/api/projects/$ID
```

Send the `id` again to update a project instead of creating a new one. `history` lists the last 40 saves with time, label, and hash. **Deleting cannot be undone.**

## AI

```bash
curl -s "$B/api/ai/discover?extra_hosts=192.168.1.21:9000" | jq '.servers'

jq '{prompt: "Prepare seven 1/8-inch layers.", recipe: .}' mine.json |
  curl -s $B/api/ai/propose -H 'Content-Type: application/json' -d @- | jq '{accepted, summary, before_after}'
```

Without `provider`, the built-in assistant answers. To use a model, send `provider`, `endpoint_url`, and `model_name` as returned by `discover`, and `"user_opt_in": true`. For a server on another computer, also send `"allow_external": true`. A proposal changes nothing by itself: use `proposed_recipe` if you agree with it.

More in [AI Models](AI_MODELS.md).

## Errors

| Status | Meaning |
|---|---|
| 400 | The AI server is not allowed, or its answer was refused |
| 404 | Unknown preset, project, or upload |
| 409 | The design cannot be cut, so it is not exported |
| 413 | The file is too large |
| 422 | A value is wrong |
| 502, 503 | An AI server did not answer, or too many uploads are waiting |

Most errors look like this:

```json
{
  "code": "RECIPE_VALIDATION_ERROR",
  "message": "Recipe validation failed with 1 error(s).",
  "request_id": "7aaf4c1f02d8",
  "field_errors": {"symmetry.order": "Value 999 out of legal domain [1, 72] count."}
}
```

Some have only a `detail` field: unknown presets and projects, blocked exports, and requests with missing fields or a wrong type. Read `message` first and then `detail`.

## Complete example

This Python program makes a round panel in several sizes and saves those that can be cut.

```python
import httpx

with httpx.Client(base_url="http://127.0.0.1:8000", timeout=60) as api:
    recipe = api.get("/api/presets/compass_12").json()["recipe"]
    for width in (200, 300, 400):
        recipe["name"] = f"Compass {width}"
        recipe["parameters"]["global.width_mm"] = width
        answer = api.post("/api/validate", json={"recipe": recipe})
        answer.raise_for_status()
        report = answer.json()["preview"]["validation"]
        alerts = [f["code"] for f in report["findings"]]
        print(width, report["status"], alerts)
        if report["export_allowed"]:
            file = api.post("/api/export", json={"recipe": recipe, "format": "svg"})
            with open(f"compass-{width}.svg", "wb") as out:
                out.write(file.content)
```

---

← [Command Line](COMMAND_LINE.md) · [Docs Hub](README.md) · [API Reference](API_REFERENCE.md) →
