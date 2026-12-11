"""Background job queue and job state management."""

from __future__ import annotations

import atexit
import json
import shutil
import threading
import uuid
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from pathlib import Path
from typing import Any, Callable

from core.config import settings


class JobStatus(str, Enum):
    QUEUED = "queued"
    RUNNING = "running"
    DONE = "done"
    ERROR = "error"


@dataclass
class Job:
    id: str
    module_name: str
    input_data: dict[str, Any]
    output_dir: Path
    status: JobStatus = JobStatus.QUEUED
    progress: int = 0
    stage: str = "Menunggu antrean..."
    error: str | None = None
    result: dict[str, Any] | None = None
    logs: list[str] = field(default_factory=list)
    cancelled: bool = False
    created_at: str = field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat()
    )
    updated_at: str = field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat()
    )
    _lock: threading.Lock = field(default_factory=threading.Lock, repr=False)

    def update(self, progress: int, stage: str) -> None:
        """Update job progress percentage (0-100) and stage message."""
        if self.cancelled:
            raise RuntimeError("Dibatalkan oleh pengguna.")
        with self._lock:
            self.progress = max(0, min(100, int(progress)))
            self.stage = stage
            self.logs.append(f"[{self.progress:3d}%] {stage}")
            if len(self.logs) > 50:
                self.logs = self.logs[-50:]
            self.updated_at = datetime.now(timezone.utc).isoformat()
            self._persist()

    def log(self, message: str) -> None:
        """Append a detailed CLI log line without changing progress/stage."""
        with self._lock:
            self.logs.append(f"  > {message}")
            if len(self.logs) > 50:
                self.logs = self.logs[-50:]
            self.updated_at = datetime.now(timezone.utc).isoformat()
            self._persist()

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "module_name": self.module_name,
            "input_data": self.input_data,
            "status": self.status.value,
            "progress": self.progress,
            "stage": self.stage,
            "error": self.error,
            "result": self.result,
            "logs": self.logs,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
        }

    def _persist(self) -> None:
        self.output_dir.mkdir(parents=True, exist_ok=True)
        meta_path = self.output_dir / "job.json"
        meta_path.write_text(
            json.dumps(self.to_dict(), indent=2, ensure_ascii=False),
            encoding="utf-8",
        )


class JobQueue:
    """Thread-pool backed background job queue."""

    def __init__(self, max_workers: int = 2) -> None:
        self._executor = ThreadPoolExecutor(max_workers=max_workers)
        self._jobs: dict[str, Job] = {}
        self._lock = threading.Lock()
        self._load_existing()

    def _load_existing(self) -> None:
        if not settings.output_dir.exists():
            return
        for entry in settings.output_dir.iterdir():
            if not entry.is_dir() or entry.name.startswith("_"):
                continue
            meta = entry / "job.json"
            if not meta.exists():
                continue
            try:
                data = json.loads(meta.read_text(encoding="utf-8"))
                job = Job(
                    id=data["id"],
                    module_name=data["module_name"],
                    input_data=data.get("input_data", {}),
                    output_dir=entry,
                    status=JobStatus(data.get("status", "error")),
                    progress=int(data.get("progress", 0)),
                    stage=data.get("stage", ""),
                    error=data.get("error"),
                    result=data.get("result"),
                    created_at=data.get("created_at", ""),
                    updated_at=data.get("updated_at", ""),
                )
                self._jobs[job.id] = job
            except Exception:
                continue

    def cancel(self, job_id: str) -> bool:
        job = self.get(job_id)
        if not job:
            return False
        with job._lock:
            job.cancelled = True
            job.status = JobStatus.ERROR
            job.error = "Dibatalkan oleh pengguna."
            job.stage = "Dibatalkan"
            job.logs.append("[---] Dibatalkan oleh pengguna.")
            job._persist()
        return True

    def delete(self, job_id: str) -> bool:
        with self._lock:
            existed = self._jobs.pop(job_id, None) is not None
        job_dir = settings.output_dir / job_id
        if job_dir.exists():
            (job_dir / "job.json").unlink(missing_ok=True)
            shutil.rmtree(job_dir, ignore_errors=True)
            existed = True
        return existed

    def submit(
        self,
        module_name: str,
        input_data: dict[str, Any],
        runner: Callable[[dict[str, Any], Job], dict[str, Any]],
    ) -> Job:
        job_id = uuid.uuid4().hex[:12]
        output_dir = settings.output_dir / job_id
        output_dir.mkdir(parents=True, exist_ok=True)

        job = Job(
            id=job_id,
            module_name=module_name,
            input_data=input_data,
            output_dir=output_dir,
        )
        job._persist()

        with self._lock:
            self._jobs[job_id] = job

        self._executor.submit(self._execute, job, runner)
        return job

    def _execute(
        self,
        job: Job,
        runner: Callable[[dict[str, Any], Job], dict[str, Any]],
    ) -> None:
        job.status = JobStatus.RUNNING
        job.update(5, "Memulai modul...")
        try:
            result = runner(job.input_data, job)
            job.result = result
            job.status = JobStatus.DONE
            job.update(100, "Selesai")
        except Exception as exc:
            job.status = JobStatus.ERROR
            job.error = str(exc)
            job.update(job.progress, f"Error: {exc}")

    def get(self, job_id: str) -> Job | None:
        with self._lock:
            return self._jobs.get(job_id)

    def list_jobs(self) -> list[dict[str, Any]]:
        with self._lock:
            jobs = sorted(
                self._jobs.values(),
                key=lambda j: j.created_at,
                reverse=True,
            )
            items = []
            for j in jobs:
                d = j.to_dict()
                size_bytes = 0
                if j.output_dir.exists():
                    for f in j.output_dir.rglob("*"):
                        if f.is_file():
                            size_bytes += f.stat().st_size
                d["size_bytes"] = size_bytes
                items.append(d)
            return items


job_queue = JobQueue()
atexit.register(lambda: job_queue._executor.shutdown(wait=False, cancel_futures=True))
