[Home](../README.md) › [Docs Hub](README.md) › **Automate & Connect**

# Command Line

**On this page:** [Commands](#commands) · [Exit codes](#exit-codes) · [Example: export a folder of designs](#example-export-a-folder-of-designs)

`mandala-cli` draws, checks, and exports designs without a browser or a running app. It is installed with the backend.

```bash
cd backend
.venv/bin/mandala-cli --help
```

With Docker:

```bash
docker compose exec mandala-studio .venv/bin/mandala-cli presets
```

## Commands

### presets

Lists the ready-made designs.

```bash
.venv/bin/mandala-cli presets
.venv/bin/mandala-cli presets --json
```

### validate

Draws a design at full accuracy and prints its hashes and the [check report](MANUFACTURING.md#numbers-in-the-report) as JSON.

```bash
.venv/bin/mandala-cli validate --preset stella
.venv/bin/mandala-cli validate --recipe my-design.json
```

### export

```bash
.venv/bin/mandala-cli export --recipe my-design.json --format svg --out my-design.svg
.venv/bin/mandala-cli export --preset luna --format dxf --dxf-profile compatibility --out luna.dxf
.venv/bin/mandala-cli export --preset felce --format png --dpi 300 --out felce.png
.venv/bin/mandala-cli export --preset stella_7_layer --format zip --out stella-layers.zip
```

| Option | Values | Default |
|---|---|---|
| `--recipe` | A recipe file. It wins over `--preset` | |
| `--preset` | ID of a [preset](PRESETS.md), or `algo_` and the ID of a [pattern](PATTERN_GALLERY.md) | `stella` |
| `--format` | `svg`, `dxf`, `png`, `zip` | `svg` |
| `--out` | File to write. Missing folders are created, and an existing file is replaced | required |
| `--dpi` | Resolution of PNG files, also inside the ZIP | `300` |
| `--dxf-profile` | `modern`, `compatibility` | `modern` |

Differences from the app: presets keep their stored size, PNG files are transparent, and [crossing marks](EXPORT_FORMATS.md#crossing-marks) are not added. A ZIP is written even if a layer cannot be cut, so look at `validation_report.json`.

### benchmark

Measures how fast designs are drawn on your computer.

```bash
.venv/bin/mandala-cli benchmark --preset stella --edits 30
```

## Exit codes

| Code | Meaning |
|---|---|
| 0 | Done. For `validate`, the design can be exported |
| 1 | The recipe or preset could not be read |
| 2 | The design cannot be cut, or an option is wrong |

## Example: export a folder of designs

```bash
for f in designs/*.json; do
  name=$(basename "$f" .json)
  .venv/bin/mandala-cli export --recipe "$f" --format dxf --out "out/$name.dxf" || echo "Not exported: $name"
done
```

---

← [Export Formats](EXPORT_FORMATS.md) · [Docs Hub](README.md) · [API Guide](API_GUIDE.md) →
