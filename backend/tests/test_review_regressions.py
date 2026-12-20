import inspect

import pytest

from mandala_api.jobs import JobScheduler
from mandala_api.main import export_design, validate_design


async def test_history_limit_preserves_active_jobs():
    scheduler = JobScheduler()
    jobs = [scheduler.create_job("recipe", i) for i in range(66)]
    jobs[0].state = "running"
    assert all(scheduler.get_job(job.job_id) is job for job in jobs)
    await scheduler.run_job(jobs[1], lambda: {})
    assert scheduler.cancel_job(jobs[2].job_id)
    assert scheduler.get_job(jobs[0].job_id) is jobs[0]
    assert len(scheduler._jobs) == 64


@pytest.mark.parametrize("handler", [validate_design, export_design])
def test_blocking_geometry_uses_fastapi_worker_pool(handler):
    assert not inspect.iscoroutinefunction(handler)
