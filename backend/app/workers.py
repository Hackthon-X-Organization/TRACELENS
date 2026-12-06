"""Background worker pipeline.

A module-level ThreadPoolExecutor (bounded by ``settings.worker_threads``)
executes scan jobs that a small dispatcher daemon thread pops from a queue.
Every job uses its own SQLAlchemy session (SQLite-safe). A second daemon
thread wakes every 60 seconds to run due monitoring schedules.
"""
from __future__ import annotations

import logging
import queue
import threading
import time
from concurrent.futures import ThreadPoolExecutor

from .core.config import settings

logger = logging.getLogger("tracelens.worker")

_job_queue: "queue.Queue[str | None]" = queue.Queue()
_executor = ThreadPoolExecutor(
    max_workers=max(1, settings.worker_threads),
    thread_name_prefix="tracelens-worker",
)
_threads: list[threading.Thread] = []
_started = threading.Event()
MONITOR_INTERVAL_SECONDS = 60


def enqueue(job_id: str) -> None:
    """Hand a queued ScanJob id to the worker pool (no-op safe before start)."""
    _job_queue.put(job_id)


def start_workers() -> None:
    """Start the dispatcher + monitoring daemon threads (idempotent)."""
    if _started.is_set():
        return
    _started.set()
    dispatcher = threading.Thread(target=_dispatch_loop, name="tracelens-dispatcher", daemon=True)
    monitor = threading.Thread(target=_monitor_loop, name="tracelens-monitor", daemon=True)
    dispatcher.start()
    monitor.start()
    _threads.extend([dispatcher, monitor])
    logger.info("workers started: %d thread(s) in pool + monitoring loop every %ss",
                settings.worker_threads, MONITOR_INTERVAL_SECONDS)


def stop_workers() -> None:
    """Signal shutdown; daemon threads exit, the pool is released."""
    if not _started.is_set():
        return
    _started.clear()
    _job_queue.put(None)
    _executor.shutdown(wait=False)


def _dispatch_loop() -> None:
    while True:
        job_id = _job_queue.get()
        if job_id is None:  # shutdown sentinel
            break
        try:
            _executor.submit(_process_job, job_id)
        except RuntimeError:  # pool already shut down
            break
        finally:
            _job_queue.task_done()


def _process_job(job_id: str) -> None:
    from .database.session import SessionLocal
    from .integrations import get_integration_config
    from .models import Assessment, ScanJob
    from .models.assessment import STATUS_QUEUED, STATUS_RUNNING
    from .scanners.base import ScanContext, run_scan
    from .services.scan_service import ingest_outcome, mark_job_failed
    from .database.base import utcnow

    db = SessionLocal()
    try:
        job = db.get(ScanJob, job_id)
        if job is None or job.status != STATUS_QUEUED:
            return
        assessment = db.get(Assessment, job.assessment_id)
        if assessment is None:
            mark_job_failed(db, job, "Assessment no longer exists")
            return

        job.status = STATUS_RUNNING
        job.started_at = utcnow()
        job.progress = max(job.progress, 5)
        if assessment.status in ("draft", "queued"):
            assessment.status = STATUS_RUNNING
            if assessment.started_at is None:
                assessment.started_at = utcnow()
        db.commit()

        def _progress_cb(pct: int) -> None:
            try:
                job.progress = max(0, min(100, int(pct)))
                db.commit()
            except Exception:  # pragma: no cover
                db.rollback()

        try:
            integration_config = get_integration_config(db)
        except Exception:
            integration_config = {}

        ctx = ScanContext(
            module=job.module,
            target=job.target,
            assessment_id=job.assessment_id,
            workspace_id=assessment.workspace_id,
            is_demo=bool(assessment.is_demo),
            progress_cb=_progress_cb,
            integration_config=integration_config,
        )
        outcome = run_scan(job.module, ctx)
        ingest_outcome(db, job, outcome, ctx)
    except Exception as exc:
        try:
            db.rollback()
            from .models import ScanJob

            job = db.get(ScanJob, job_id)
            if job is not None:
                mark_job_failed(db, job, f"{type(exc).__name__}: {exc}")
        except Exception:  # pragma: no cover
            logger.exception("failed to mark job %s as failed", job_id)
        logger.exception("worker failed processing job %s", job_id)
    finally:
        db.close()


def _monitor_loop() -> None:
    from .database.session import SessionLocal
    from .services.monitoring_service import run_due_schedules

    while _started.is_set():
        time.sleep(MONITOR_INTERVAL_SECONDS)
        if not _started.is_set():
            break
        db = SessionLocal()
        try:
            ran = run_due_schedules(db)
            if ran:
                logger.info("monitoring loop executed %d schedule(s)", len(ran))
        except Exception:  # pragma: no cover - the loop must never die
            logger.exception("monitoring loop iteration failed")
        finally:
            db.close()
