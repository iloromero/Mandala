"""Upload a design and recreate it with the engine's own constructions and parameters."""

from __future__ import annotations

import base64
import io
import json
from typing import Annotated, Any, Literal

import numpy as np
from fastapi import APIRouter, File, Form, Path, UploadFile
from PIL import Image
from pydantic import BaseModel, Field

from mandala_api.design_naming import builtin_names
from mandala_api.errors import ApiError, ErrorBody
from mandala_api.match_jobs import MatchJob, MatchJobs, QueueFull
from mandala_core.pipeline import run_pipeline
from mandala_core.recipe import DesignRecipe
from mandala_core.reverse_engineer import CLOSE_SCORE, Target, match_upload
from mandala_core.upload_reader import MAX_UPLOAD_BYTES, ReadMode, Upload, UploadError, read_upload

JOBS = MatchJobs()
DEFAULT_WIDTH_MM = 304.8
SIMILAR_SCORE = 0.65

router = APIRouter(prefix="/api/reverse-engineer", tags=["reverse-engineer"])


class MeasuredDesign(BaseModel):
    """What was measured directly from the upload."""

    read_as: Literal["solid", "reversed", "lines", "dark", "light"] = Field(
        description="How the picture was read: 'solid' drawing on a page, 'reversed' (the page colour is the material), cut 'lines', or the forced 'dark'/'light' material."
    )
    base_shape: str = Field(description="Fitted panel shape: circle, square, rectangle, hexagon, or octagon.")
    polygon_orientation: str = Field(description="'flat_top' or 'point_top'; only meaningful for hexagon and octagon.")
    shape_overlap: float = Field(description="Agreement between the design's outline and the fitted panel shape, 0 to 1.")
    width_mm: float = Field(description="Finished width used for the recreation, in mm.")
    height_mm: float = Field(description="Finished height used for the recreation, in mm.")
    width_source: Literal["request", "file", "laser_bed", "current_design"] = Field(
        description="Where the width came from; 'laser_bed' for the largest size that fits the bed."
    )
    frame_width_mm: float | None = Field(description="Measured solid frame width in mm, or null when the design has no solid frame.")
    rib_width_mm: float = Field(description="Typical width of the solid parts inside the frame, in mm.")
    symmetry_order: int = Field(description="Number of times the pattern repeats around its centre; 1 when no repeat was found.")
    straightened_deg: float = Field(description="Rotation removed from the upload so the panel stands upright, in degrees.")


class DesignMatch(BaseModel):
    """One recreation of the upload."""

    score: float = Field(description="Correlation between the recreated and the uploaded material inside the frame: 0 is chance, 1 is identical.")
    quality: Literal["exact", "close", "similar", "loose", "copy", "evened"] = Field(
        description=(
            f"'exact' for a Mandala Studio file; 'close' from {CLOSE_SCORE}, 'similar' from {SIMILAR_SCORE}, otherwise 'loose' for a mathematical "
            "construction with fitted parameters; 'copy' when the motif itself was taken from the upload and is repeated by the engine; "
            "'evened' when an irregular design was rebuilt from its most regular sector, so its score is low by intention."
        )
    )
    construction: str = Field(description="Primary construction ID used by the recreation; 'uploaded_motif' for a copy.")
    secondary_construction: str = Field(description="Secondary construction ID, or 'none'.")
    measured: MeasuredDesign | None = Field(description="Values measured from the upload, or null for a Mandala Studio recipe or ZIP.")
    cleaned_image: str | None = Field(description="PNG data URI of the upload as it was read for this match (black is material), or null for a recipe.")
    notes: list[str] = Field(description="Plain-language remarks about assumptions and limits of this recreation.")
    recipe: dict[str, Any] = Field(description="Complete Design DNA recipe, ready for /api/preview, /api/export, or /api/projects.")
    preview: dict[str, Any] = Field(description="Full-tolerance preview with contours and manufacturing findings, as returned by /api/preview.")


class ReverseEngineerResult(BaseModel):
    """Finished recreation."""

    source: Literal["image", "vector", "recipe"] = Field(description="Kind of file that was uploaded.")
    matches: list[DesignMatch] = Field(
        description="Recreations, best first. A copy of the uploaded motif comes first when no mathematical construction is close."
    )
    candidates_compared: int = Field(description="Number of engine designs drawn and compared with the upload.")
    elapsed_s: float = Field(description="Search time in seconds.")


class ReverseEngineerJob(BaseModel):
    """State of a recreation job."""

    job_id: str = Field(description="Job identifier for polling and cancelling.", examples=["match_0123456789ab"])
    state: Literal["queued", "running", "completed", "cancelled", "failed"] = Field(description="Job state.")
    stage: str = Field(description="Current step in plain language.")
    progress: float = Field(description="Approximate progress, 0 to 1.")
    error: str | None = Field(default=None, description="Why the job failed, or null.")
    result: ReverseEngineerResult | None = Field(default=None, description="The recreation, present once state is 'completed'.")


JobId = Annotated[str, Path(description="Job identifier returned when the design was uploaded.", examples=["match_0123456789ab"])]
JOB_NOT_FOUND = {404: {"model": ErrorBody, "description": "No job has this ID, or its result was already dropped."}}


def _describe(job: MatchJob) -> ReverseEngineerJob:
    state = job.state  # read once: the job thread may finish while this runs
    return ReverseEngineerJob(
        job_id=job.job_id,
        state=state,
        stage=job.stage,
        progress=job.progress,
        error=job.error,
        result=job.result if state == "completed" else None,
    )


def _find(job_id: str) -> MatchJob:
    job = JOBS.get(job_id)
    if job is None:
        raise ApiError(404, "JOB_NOT_FOUND", "This upload is no longer available. Upload the file again.")
    return job


def _quality(score: float) -> str:
    return "close" if score >= CLOSE_SCORE else "similar" if score >= SIMILAR_SCORE else "loose"


def _match(score: float, quality: str, recipe: dict[str, Any], preview: dict[str, Any], **facts: Any) -> dict[str, Any]:
    return {
        "score": round(score, 3),
        "quality": quality,
        "construction": recipe["parameters"]["motif.primary"],
        "secondary_construction": recipe["parameters"]["motif.secondary"],
        "measured": None,
        "cleaned_image": None,
        "notes": [],
        "recipe": recipe,
        "preview": preview,
        **facts,
    }


def _open_recipe(data: dict[str, Any]) -> dict[str, Any]:
    recipe = DesignRecipe.from_dict(data, migrate=True)
    preview = run_pipeline(recipe, draft=False).to_preview_dict()
    notes = ["This is a Mandala Studio file, so its original parameters were loaded."]
    return {
        "source": "recipe",
        "matches": [_match(1.0, "exact", recipe.to_dict(), preview, notes=notes)],
        "candidates_compared": 0,
        "elapsed_s": 0.0,
    }


def _png_uri(material: np.ndarray) -> str:
    buf = io.BytesIO()
    Image.fromarray((255 - material * 255).astype(np.uint8)).save(buf, format="PNG", optimize=True)
    return "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode("ascii")


Bed = tuple[float, float] | None


def _width_source(requested: float | None, in_file: float | None, target: Target, bed: Bed) -> str:
    if requested is not None:
        return "request"
    if bed is not None and (in_file is None or target.width_mm < in_file - 0.1):
        return "laser_bed"
    return "file" if in_file else "current_design"


def _size_note(width_source: str, in_file: float | None, target: Target, bed: Bed) -> str | None:
    if width_source == "current_design":
        return f"The file has no physical size, so the current design's width was used ({target.width_mm:g} mm)."
    if bed is None or width_source == "file":
        return None
    bed_size = f"{bed[0]:g} × {bed[1]:g} mm"
    if width_source == "laser_bed":
        why = f"The size in the file ({in_file:g} mm wide) is larger than your laser bed" if in_file else "The file has no physical size"
        return f"{why}, so the design was made as large as the bed allows ({bed_size})."
    if min(target.width_mm, target.height_mm) > min(bed) or max(target.width_mm, target.height_mm) > max(bed):
        return f"At the width you entered, the design is larger than your laser bed ({bed_size})."
    return None


def _notes(target: Target, size_note: str | None, match: dict[str, Any], in_scene: bool, tilt_deg: float | None) -> list[str]:
    notes: list[str] = []
    if in_scene:
        notes.append("The design was found inside a larger picture. Everything around it was left out.")
    if tilt_deg is not None and tilt_deg >= 4:
        notes.append(f"The photo was taken at an angle of about {tilt_deg:.0f}°. The design's own symmetry was used to straighten it.")
    if match["copy"]:
        repeats = [n for n in match["repeats"] if n > 1]
        adjustable = "Repeats, rib width, size, rotation, and frame stay adjustable."
        if match["evened"]:
            notes.append(f"Your design is slightly irregular. This version repeats its most regular sector {repeats[0]} times. {adjustable}")
        elif len(repeats) > 1:
            notes.append(f"The design has rings that repeat differently, from the centre outwards: {', '.join(map(str, repeats))} times. {adjustable}")
        elif repeats:
            notes.append(f"One of {repeats[0]} equal sectors was taken from your upload and is repeated by the engine. {adjustable}")
        else:
            notes.append(
                "The motif was taken from your upload as a whole, because it does not repeat exactly around its centre. "
                "Rib width, size, rotation, and frame stay adjustable."
            )
        if match["thickened"]:
            width = match["recipe"]["parameters"]["mfg.min_bridge_width_mm"]
            notes.append(f"Hairlines far below your minimum web of {width:g} mm were made wider, so that they hold when they are cut.")
    elif _quality(match["score"]) == "loose":
        notes.append("This construction does not draw the same pattern. It only comes nearest among the engine's mathematical constructions.")
    tabs = len(match["preview"]["bridges_added"])
    if tabs:
        notes.append(f"{tabs} small bridge{'s were' if tabs > 1 else ' was'} added to hold loose parts.")
    if size_note:
        notes.append(size_note)
    if not target.panel.framed:
        notes.append("The upload has a free-form edge. The engine always cuts one of five panel shapes, so a panel was added around it.")
    elif not target.has_frame:
        notes.append("No solid frame was found. The engine always adds one, so the thinnest frame was used.")
    elif target.panel.overlap < 0.95:
        notes.append(f"The outline is only roughly a {target.panel.shape}.")
    if target.panel.angle_deg:
        notes.append(f"The upload was turned by {abs(target.panel.angle_deg):g}° and has been straightened.")
    return notes


def _measured(target: Target, width_source: str, match: dict[str, Any]) -> dict[str, Any]:
    return {
        "read_as": target.kind,
        "base_shape": target.panel.shape,
        "polygon_orientation": target.panel.orientation,
        "shape_overlap": target.panel.overlap,
        "width_mm": target.width_mm,
        "height_mm": target.height_mm,
        "width_source": width_source,
        "frame_width_mm": target.frame_mm if target.has_frame else None,
        "rib_width_mm": target.rib_mm,
        "symmetry_order": int(match["recipe"]["parameters"]["symmetry.order"]) if match["copy"] else target.symmetry_order,
        "straightened_deg": target.panel.angle_deg,
    }


def _recreate(job: MatchJob, upload: Upload, width: float | None, bed: Bed, base: dict[str, Any]) -> dict[str, Any]:
    if upload.recipe is not None:
        job.report("Opening the design", 0.5)
        return _open_recipe(upload.recipe)
    found = match_upload(
        upload,
        width,
        base=base,
        fallback_width_mm=float(base.get("parameters", {}).get("global.width_mm", DEFAULT_WIDTH_MM)),
        progress=job.report,
        cancelled=job.stop.is_set,
        bed_mm=bed,
    )
    pictures = {i: _png_uri(raster) for i, raster in found["cleaned"].items()}
    matches = []
    for m in found["matches"]:
        target: Target = found["targets"][m["reading"]]
        in_file = upload.readings[m["reading"]].width_mm
        width_source = _width_source(width, in_file, target, bed)
        m["recipe"]["name"] = builtin_names(DesignRecipe.from_dict(m["recipe"])).name
        matches.append(
            _match(
                m["score"],
                ("evened" if m["evened"] else "copy") if m["copy"] else _quality(m["score"]),
                m["recipe"],
                m["preview"],
                measured=_measured(target, width_source, m),
                cleaned_image=pictures[m["reading"]],
                notes=_notes(target, _size_note(width_source, in_file, target, bed), m, found["found_in_scene"], found["tilt_deg"]),
            )
        )
    return {"source": upload.source, "matches": matches, "candidates_compared": found["evaluated"], "elapsed_s": found["elapsed_s"]}


@router.post(
    "",
    summary="Upload a design and recreate it as engine parameters",
    description=(
        "Reads an uploaded picture, SVG, DXF, or Mandala Studio recipe/ZIP (in a photo of a room or a book cover it first finds the design, and it straightens a photo taken at an angle), measures its panel shape, size, frame, rib width, and "
        "rotational symmetry, then searches all constructions and their parameters for the closest recreation. It also copies one repeating "
        "sector of the motif itself, for designs no construction can draw. Returns at once with a "
        "job ID; poll GET /api/reverse-engineer/{job_id} for progress and the result (usually 20 to 75 seconds, using most processor "
        "cores at low priority). Manufacturing limits (mfg.*), material profile, and export profile are copied from `current_recipe` and "
        "never changed. Each design is named after its geometry, not after the file. The file is processed in memory and not stored, and no project is created or changed. Not idempotent: every call "
        "starts a new job."
    ),
    status_code=202,
    operation_id="start_reverse_engineer",
    responses={
        413: {"model": ErrorBody, "description": "The file is larger than 25 MB."},
        422: {"model": ErrorBody, "description": "The file type is not supported, or no design was found in it."},
        503: {"model": ErrorBody, "description": "Too many uploads are already waiting."},
    },
)
def start_reverse_engineer(
    file: Annotated[UploadFile, File(description="PNG, JPG, WebP, BMP, GIF, TIFF, SVG, ASCII DXF, recipe JSON, or export ZIP; at most 25 MB.")],
    current_recipe: Annotated[
        str | None,
        Form(description="Optional Design DNA JSON of the open design. Its manufacturing limits and profiles are kept, and its width is the fallback size."),
    ] = None,
    width_mm: Annotated[
        float | None,
        Form(ge=50, le=1200, description="Finished width in mm. Leave out to use the size stored in an SVG or DXF, or else the laser bed, or else the current design's width."),
    ] = None,
    bed_width_mm: Annotated[
        float | None,
        Form(ge=50, le=5000, description="Width of the laser bed in mm; needs `bed_height_mm` too. Without `width_mm`, a picture becomes as large as the bed allows, and an SVG or DXF that is larger than the bed is reduced to it. Does not apply to a recipe or ZIP."),
    ] = None,
    bed_height_mm: Annotated[float | None, Form(ge=50, le=5000, description="Height of the laser bed in mm; needs `bed_width_mm` too.")] = None,
    read_as: Annotated[
        ReadMode,
        Form(description="How to read a picture: 'auto', 'dark' or 'light' regions are material, or thin cut 'lines'. Ignored for DXF and recipes."),
    ] = "auto",
) -> ReverseEngineerJob:
    data = file.file.read(MAX_UPLOAD_BYTES + 1)
    if len(data) > MAX_UPLOAD_BYTES:
        raise ApiError(413, "UPLOAD_TOO_LARGE", f"The file is larger than {MAX_UPLOAD_BYTES // (1024 * 1024)} MB.")
    base: dict[str, Any] = {}
    if current_recipe:
        try:
            base = DesignRecipe.from_dict(json.loads(current_recipe), migrate=True).to_dict()
        except (ValueError, TypeError, AttributeError) as exc:
            raise ApiError(422, "CURRENT_RECIPE_INVALID", "The current design could not be read.") from exc
    try:
        upload = read_upload(data, file.filename or "", read_as)
        if upload.recipe is not None:
            DesignRecipe.from_dict(upload.recipe, migrate=True)
    except UploadError as exc:
        raise ApiError(422, "UPLOAD_UNREADABLE", str(exc)) from exc
    except (ValueError, TypeError, AttributeError) as exc:
        raise ApiError(422, "UPLOAD_UNREADABLE", "The recipe in this file is damaged or from an unknown version.") from exc

    bed = (bed_width_mm, bed_height_mm) if bed_width_mm and bed_height_mm else None
    try:
        job = JOBS.start(lambda j: _recreate(j, upload, width_mm, bed, base))
    except QueueFull as exc:
        raise ApiError(503, "QUEUE_FULL", "Other uploads are still being recreated. Try again in a minute.") from exc
    return _describe(job)


@router.get(
    "/{job_id}",
    summary="Read the progress and result of a recreation",
    description=(
        "Returns the job state, and the recreated designs once the state is 'completed'. Read-only. The last few results are kept in "
        "memory and are lost when the service restarts."
    ),
    operation_id="read_reverse_engineer",
    responses=JOB_NOT_FOUND,
)
def read_reverse_engineer(job_id: JobId) -> ReverseEngineerJob:
    return _describe(_find(job_id))


@router.post(
    "/{job_id}/cancel",
    summary="Stop a recreation",
    description=(
        "Asks a waiting or running job to stop and returns its state. A running job ends within a few seconds, so the returned state may "
        "still be 'running'. Idempotent: a finished job is left as it is."
    ),
    operation_id="cancel_reverse_engineer",
    responses=JOB_NOT_FOUND,
)
def cancel_reverse_engineer(job_id: JobId) -> ReverseEngineerJob:
    job = _find(job_id)
    JOBS.cancel(job)
    return _describe(job)
