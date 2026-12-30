"""Worker assíncrono de renderização Remotion (Celery + Redis com fallback local em background)."""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field

from services.api.audio.audio_mixer import TimelineAudioManifest
from tiplabs.schemas import VideoScript

RenderStatusState = Literal["pending", "running", "completed", "failed"]

_REMOTION_PROGRESS_RE = re.compile(r"(\d{1,3})%")


class RenderJobStatus(BaseModel):
    model_config = ConfigDict(extra="forbid")

    job_id: str
    script_id: str
    status: RenderStatusState = "pending"
    progress: int = Field(default=0, ge=0, le=100)
    output_path: Optional[str] = None
    error: Optional[str] = None
    backend: Literal["celery", "local_background"] = "local_background"
    created_at: str
    updated_at: str


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _create_celery_app() -> Any:
    """Instancia o app Celery se a biblioteca estiver instalada e configurada."""
    try:
        from celery import Celery  # type: ignore[import-not-found]
    except ImportError:
        return None

    broker_url = os.getenv("CELERY_BROKER_URL", os.getenv("REDIS_URL", "redis://localhost:6379/0"))
    backend_url = os.getenv("CELERY_RESULT_BACKEND", broker_url)
    return Celery("tiplabs_render", broker=broker_url, backend=backend_url)


celery_app = _create_celery_app()


def execute_remotion_render(
    *,
    props_path: Path,
    output_mp4: Path,
    remotion_dir: Path,
    composition_id: str = "ElementarDocumentary",
    on_progress: Optional[Callable[[int], None]] = None,
) -> Path:
    """Executa `npx remotion render` em 1080p atualizando progresso de 0% a 100%."""
    output_mp4.parent.mkdir(parents=True, exist_ok=True)
    npx_bin = shutil.which("npx") or "npx"
    cmd = [
        npx_bin,
        "remotion",
        "render",
        "src/index.ts",
        composition_id,
        str(output_mp4.resolve()),
        f"--props={props_path.resolve()}",
        "--codec=h264",
    ]

    if on_progress:
        on_progress(5)

    proc = subprocess.Popen(
        cmd,
        cwd=str(remotion_dir),
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
    )
    output_lines: list[str] = []
    if proc.stdout is not None:
        for line in proc.stdout:
            output_lines.append(line)
            match = _REMOTION_PROGRESS_RE.search(line)
            if match and on_progress:
                pct = min(99, max(5, int(match.group(1))))
                on_progress(pct)

    ret = proc.wait()
    if ret != 0:
        tail = "".join(output_lines[-15:])
        raise RuntimeError(f"Remotion render falhou (exit {ret}): {tail}")

    if on_progress:
        on_progress(100)
    return output_mp4


if celery_app is not None:

    @celery_app.task(name="tiplabs.render_video", bind=True)
    def render_video_celery_task(
        self: Any,
        props_path: str,
        output_mp4: str,
        remotion_dir: str,
        composition_id: str = "ElementarDocumentary",
    ) -> dict[str, Any]:
        def _update(pct: int) -> None:
            self.update_state(state="PROGRESS", meta={"progress": pct})

        out = execute_remotion_render(
            props_path=Path(props_path),
            output_mp4=Path(output_mp4),
            remotion_dir=Path(remotion_dir),
            composition_id=composition_id,
            on_progress=_update,
        )
        return {"status": "completed", "progress": 100, "output_path": str(out)}


class RenderManager:
    """Gerencia fila de renderização (Celery+Redis ou fallback local em background)."""

    def __init__(
        self,
        *,
        remotion_dir: Path = Path("apps/remotion-engine"),
        output_root: Path = Path("output/renders"),
        use_celery: Optional[bool] = None,
        render_runner: Optional[
            Callable[..., Path]
        ] = None,
    ) -> None:
        self.remotion_dir = remotion_dir
        self.output_root = output_root
        env_celery = os.getenv("TIPLABS_USE_CELERY", "0").strip().lower() in ("1", "true", "yes")
        self.use_celery = (use_celery if use_celery is not None else env_celery) and (celery_app is not None)
        self._render_runner = render_runner or execute_remotion_render
        self._jobs: dict[str, RenderJobStatus] = {}
        self._lock = threading.Lock()

    def _persist_status(self, job: RenderJobStatus, job_dir: Path) -> None:
        job_dir.mkdir(parents=True, exist_ok=True)
        (job_dir / "job_status.json").write_text(
            job.model_dump_json(indent=2), encoding="utf-8"
        )

    def _update_job(
        self,
        job_id: str,
        job_dir: Path,
        *,
        status: Optional[RenderStatusState] = None,
        progress: Optional[int] = None,
        output_path: Optional[str] = None,
        error: Optional[str] = None,
    ) -> None:
        with self._lock:
            job = self._jobs[job_id]
            if status is not None:
                job.status = status
            if progress is not None:
                job.progress = max(0, min(100, progress))
            if output_path is not None:
                job.output_path = output_path
            if error is not None:
                job.error = error
            job.updated_at = _now_iso()
            self._persist_status(job, job_dir)

    def start_render(
        self,
        *,
        script: VideoScript,
        manifest: TimelineAudioManifest,
        composition_id: str = "ElementarDocumentary",
        show_subtitles: bool = True,
    ) -> RenderJobStatus:
        job_id = f"render_{uuid.uuid4().hex[:10]}"
        job_dir = self.output_root / job_id
        job_dir.mkdir(parents=True, exist_ok=True)

        props_path = job_dir / "props.json"
        props_payload = {
            "script": script.model_dump(),
            "manifest": manifest.model_dump(),
            "showSubtitles": show_subtitles,
        }
        props_path.write_text(json.dumps(props_payload, indent=2), encoding="utf-8")

        output_mp4 = job_dir / f"{script.script_id}_1080p.mp4"
        now = _now_iso()
        job = RenderJobStatus(
            job_id=job_id,
            script_id=script.script_id,
            status="pending",
            progress=0,
            output_path=None,
            backend="celery" if self.use_celery else "local_background",
            created_at=now,
            updated_at=now,
        )

        with self._lock:
            self._jobs[job_id] = job
            self._persist_status(job, job_dir)

        if self.use_celery and celery_app is not None:
            celery_app.send_task(
                "tiplabs.render_video",
                args=[str(props_path), str(output_mp4), str(self.remotion_dir), composition_id],
                task_id=job_id,
            )
            return job

        # Fallback: execução em background local (thread daemon)
        def _worker() -> None:
            self._update_job(job_id, job_dir, status="running", progress=10)
            try:
                final_path = self._render_runner(
                    props_path=props_path,
                    output_mp4=output_mp4,
                    remotion_dir=self.remotion_dir,
                    composition_id=composition_id,
                    on_progress=lambda pct: self._update_job(job_id, job_dir, progress=pct),
                )
                self._update_job(
                    job_id,
                    job_dir,
                    status="completed",
                    progress=100,
                    output_path=str(final_path),
                )
            except Exception as exc:
                self._update_job(
                    job_id,
                    job_dir,
                    status="failed",
                    error=str(exc),
                )

        thread = threading.Thread(target=_worker, daemon=True)
        thread.start()
        return job

    def get_status(self, job_id: str) -> Optional[RenderJobStatus]:
        with self._lock:
            if job_id in self._jobs:
                return self._jobs[job_id].model_copy(deep=True)
        status_file = self.output_root / job_id / "job_status.json"
        if status_file.exists():
            return RenderJobStatus.model_validate_json(status_file.read_text(encoding="utf-8"))
        return None
