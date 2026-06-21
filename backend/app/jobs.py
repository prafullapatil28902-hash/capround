"""
MODULE 2 / 13 — Background ingestion jobs.

A small in-memory job registry that runs file ingestion on a worker thread so
the API never blocks and the frontend can poll progress (stage + percent +
live logs). For a multi-process deployment this would move to Redis/RQ, but for
a localhost single-process app a thread + dict is the right amount of machinery.
"""
from __future__ import annotations

import threading
import time
import uuid
from typing import Dict, List, Tuple

from .ingestion import ingest_files

_jobs: Dict[str, dict] = {}
_lock = threading.Lock()
_MAX_JOBS = 50


def create_job() -> str:
    job_id = uuid.uuid4().hex[:12]
    with _lock:
        _jobs[job_id] = {
            "id": job_id,
            "status": "queued",     # queued / running / done / error
            "stage": "Queued",
            "percent": 0,
            "logs": [],
            "result": None,
            "error": None,
            "started": time.time(),
            "finished": None,
        }
        # trim old jobs
        if len(_jobs) > _MAX_JOBS:
            oldest = sorted(_jobs.values(), key=lambda j: j["started"])[: len(_jobs) - _MAX_JOBS]
            for j in oldest:
                _jobs.pop(j["id"], None)
    return job_id


def get_job(job_id: str) -> dict | None:
    with _lock:
        j = _jobs.get(job_id)
        return dict(j) if j else None


def _update(job_id: str, **fields):
    with _lock:
        if job_id in _jobs:
            _jobs[job_id].update(fields)


def _log(job_id: str, msg: str):
    with _lock:
        if job_id in _jobs:
            _jobs[job_id]["logs"].append(msg)


def start_ingest_job(job_id: str, files: List[Tuple[str, bytes]],
                     default_year: str, default_round: str, default_admission: str):
    def progress(stage, pct, message):
        _update(job_id, stage=stage, percent=pct)
        _log(job_id, f"{stage}: {message}")

    def worker():
        _update(job_id, status="running", stage="Parsing file", percent=5)
        try:
            result = ingest_files(files, default_year=default_year,
                                  default_round=default_round,
                                  default_admission=default_admission,
                                  progress=progress)
            elapsed = round(time.time() - _jobs[job_id]["started"], 2)
            result["processing_seconds"] = elapsed
            _update(job_id, status="done", stage="Completed", percent=100,
                    result=result, finished=time.time())
            _log(job_id, f"Completed in {elapsed}s — "
                         f"{result['records_added']} added, {result['records_updated']} updated, "
                         f"{result['duplicates_skipped']} skipped")
        except Exception as e:  # noqa: BLE001
            _update(job_id, status="error", stage="Error", error=str(e), finished=time.time())
            _log(job_id, f"FATAL: {e}")

    threading.Thread(target=worker, daemon=True).start()
