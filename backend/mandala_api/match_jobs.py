"""Background jobs that recreate an uploaded design. One search runs at a time; results stay in memory."""

from __future__ import annotations

import logging
import threading
import time
import uuid
from collections import OrderedDict
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from typing import Any

from mandala_core.reverse_engineer import MatchCancelled
from mandala_core.upload_reader import UploadError

log = logging.getLogger("uvicorn.error")

MAX_WAITING = 3
MAX_KEPT = 6
ACTIVE = ("queued", "running")


@dataclass
class MatchJob:
    """Progress and result of one upload."""

    job_id: str
    state: str = "queued"  # queued | running | completed | cancelled | failed
    stage: str = "Waiting for another upload to finish"
    progress: float = 0.0
    error: str | None = None
    result: dict[str, Any] | None = None
    created: float = field(default_factory=time.time)
    stop: threading.Event = field(default_factory=threading.Event)

    def report(self, stage: str, progress: float) -> None:
        self.stage, self.progress = stage, round(progress, 3)


class QueueFull(Exception):
    """Too many uploads are already waiting."""


class MatchJobs:
    """Runs searches one after another, because each one uses most of the processor."""

    def __init__(self) -> None:
        self._jobs: OrderedDict[str, MatchJob] = OrderedDict()
        self._lock = threading.Lock()
        self._runner = ThreadPoolExecutor(max_workers=1, thread_name_prefix="recreate")

    def start(self, work: Callable[[MatchJob], dict[str, Any]]) -> MatchJob:
        job = MatchJob(job_id=f"match_{uuid.uuid4().hex[:12]}")
        with self._lock:
            if sum(j.state in ACTIVE for j in self._jobs.values()) > MAX_WAITING:
                raise QueueFull
            self._jobs[job.job_id] = job
            for old in [k for k, j in self._jobs.items() if j.state not in ACTIVE]:
                if len(self._jobs) <= MAX_KEPT:
                    break
                del self._jobs[old]
        self._runner.submit(self._run, job, work)
        return job

    def get(self, job_id: str) -> MatchJob | None:
        with self._lock:
            return self._jobs.get(job_id)

    def cancel(self, job: MatchJob) -> bool:
        """Ask a job to stop. Returns False when it had already ended."""
        if job.state not in ACTIVE:
            return False
        job.stop.set()
        if job.state == "queued":
            job.state, job.stage = "cancelled", "Cancelled"
        return True

    def _run(self, job: MatchJob, work: Callable[[MatchJob], dict[str, Any]]) -> None:
        if job.stop.is_set():
            return
        job.state = "running"
        try:
            job.result = work(job)
            job.progress, job.stage, job.state = 1.0, "Done", "completed"
        except MatchCancelled:
            job.stage, job.state = "Cancelled", "cancelled"
        except UploadError as exc:
            job.error, job.stage, job.state = str(exc), "Failed", "failed"
        except Exception:
            log.exception("Recreating an uploaded design failed")
            job.error = "The design could not be recreated because of an internal error."
            job.stage, job.state = "Failed", "failed"
