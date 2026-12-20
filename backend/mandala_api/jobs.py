"""Bounded async job scheduler with revision tracking, cancellation, and SSE progress events."""

from __future__ import annotations

import asyncio
import time
import uuid
from dataclasses import dataclass, field
from typing import Any, AsyncGenerator, Callable


@dataclass
class GeometryJob:
    job_id: str
    recipe_hash: str
    revision: int
    state: str = "queued"  # queued | running | completed | cancelled | failed
    progress: float = 0.0
    stage: str = "queued"
    error: str | None = None
    result: dict[str, Any] | None = None
    created_at: float = field(default_factory=time.time)
    cancelled: bool = False

    def summary(self) -> dict[str, Any]:
        return {
            "job_id": self.job_id,
            "recipe_hash": self.recipe_hash,
            "revision": self.revision,
            "state": self.state,
            "progress": round(self.progress, 3),
            "stage": self.stage,
            "error": self.error,
        }


class JobScheduler:
    """Bounded concurrency scheduler that cancels obsolete revisions per client session."""

    def __init__(self, max_workers: int = 2) -> None:
        self._sem = asyncio.Semaphore(max_workers)
        self._jobs: dict[str, GeometryJob] = {}
        self._latest_revision_by_client: dict[str, int] = {}

    def create_job(self, recipe_hash: str, revision: int, client_id: str | None = None) -> GeometryJob:
        if client_id:
            prev = self._latest_revision_by_client.get(client_id, 0)
            self._latest_revision_by_client[client_id] = max(prev, revision)
            # Cancel older queued/running jobs for this same client session
            for j in self._jobs.values():
                if getattr(j, "_client_id", None) == client_id and j.revision < revision and j.state in ("queued", "running"):
                    j.cancelled = True
                    j.state = "cancelled"
        job = GeometryJob(
            job_id=f"job_{uuid.uuid4().hex[:10]}",
            recipe_hash=recipe_hash,
            revision=revision,
        )
        setattr(job, "_client_id", client_id)
        self._jobs[job.job_id] = job
        self._trim_history()
        return job

    def _trim_history(self) -> None:
        if len(self._jobs) <= 64:
            return
        finished = [key for key, job in self._jobs.items() if job.state not in ("queued", "running")]
        for key in finished[:len(self._jobs) - 64]:
            del self._jobs[key]

    def get_job(self, job_id: str) -> GeometryJob | None:
        return self._jobs.get(job_id)

    def cancel_job(self, job_id: str) -> bool:
        job = self._jobs.get(job_id)
        if not job:
            return False
        job.cancelled = True
        if job.state in ("queued", "running"):
            job.state = "cancelled"
        self._trim_history()
        return True

    def _is_superseded(self, job: GeometryJob) -> bool:
        cid = getattr(job, "_client_id", None)
        if not cid:
            return False
        return job.revision < self._latest_revision_by_client.get(cid, 0)

    async def run_job(self, job: GeometryJob, fn: Callable[[], dict[str, Any]]) -> GeometryJob:
        try:
            async with self._sem:
                if job.cancelled or self._is_superseded(job):
                    job.state = "cancelled"
                    return job
                job.state = "running"
                job.stage = "computing"
                job.progress = 0.25
                try:
                    res = await asyncio.to_thread(fn)
                    if job.cancelled or self._is_superseded(job):
                        job.state = "cancelled"
                        return job
                    job.result = res
                    job.progress = 1.0
                    job.stage = "completed"
                    job.state = "completed"
                except Exception as exc:
                    job.state = "failed"
                    job.stage = "failed"
                    job.error = str(exc)
                return job
        finally:
            self._trim_history()

    async def stream_job_events(self, job_id: str) -> AsyncGenerator[dict[str, Any], None]:
        """Yield SSE progress dictionaries until job reaches a terminal state."""
        for _ in range(120):
            job = self._jobs.get(job_id)
            if not job:
                yield {"event": "error", "data": {"message": f"Unknown job_id '{job_id}'"}}
                return
            yield {"event": "progress", "data": job.summary()}
            if job.state in ("completed", "cancelled", "failed"):
                return
            await asyncio.sleep(0.1)
