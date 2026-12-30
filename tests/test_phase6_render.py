"""Testes automatizados da Fase 6 — Worker de Renderização e Endpoints FastAPI."""

from __future__ import annotations

import time
from pathlib import Path
from typing import Callable, Optional

from fastapi.testclient import TestClient

from services.api.audio.audio_mixer import TimelineAudioManifest, TimelineBeatEntry
from services.api.main import app, get_render_manager
from services.api.workers.render_worker import RenderManager
from tiplabs.schemas import Beat, Chapter, VideoScript


def _sample_script_and_manifest() -> tuple[VideoScript, TimelineAudioManifest]:
    script = VideoScript(
        script_id="vid_render_001",
        title="Render Test Documentary",
        perfil="US",
        concretude="fisico",
        chapters=[
            Chapter(
                chapter_id="ch_hook",
                kind="hook",
                title="Hook",
                beats=[
                    Beat(
                        beat_id="b_001",
                        camada_narrativa="comentario",
                        narration_text="Look at this $48 price tag.",
                    )
                ],
            )
        ],
    )
    manifest = TimelineAudioManifest(
        script_id="vid_render_001",
        master_audio_path="",
        total_duration_ms=2000,
        target_lufs=-14.0,
        beats=[
            TimelineBeatEntry(
                beat_id="b_001",
                chapter_id="ch_hook",
                start_ms=0,
                end_ms=2000,
                duration_ms=2000,
                black_beat_after=False,
                black_beat_silence_ms=0,
                is_open_loop=False,
                audio_path="",
            )
        ],
    )
    return script, manifest


def test_render_endpoints_start_status_and_download(tmp_path: Path) -> None:
    """Valida fila local em background: start -> status (0..100%) -> download MP4."""
    def fake_remotion_runner(
        *,
        props_path: Path,
        output_mp4: Path,
        remotion_dir: Path,
        composition_id: str = "ElementarDocumentary",
        on_progress: Optional[Callable[[int], None]] = None,
    ) -> Path:
        assert props_path.exists()
        if on_progress:
            on_progress(50)
        output_mp4.parent.mkdir(parents=True, exist_ok=True)
        output_mp4.write_bytes(b"\x00\x00\x00\x18ftypmp42-fake-1080p")
        if on_progress:
            on_progress(100)
        return output_mp4

    manager = RenderManager(
        output_root=tmp_path / "renders",
        use_celery=False,
        render_runner=fake_remotion_runner,
    )
    script, manifest = _sample_script_and_manifest()

    app.dependency_overrides[get_render_manager] = lambda: manager
    try:
        client = TestClient(app)

        # 1. Start render
        start_resp = client.post(
            "/api/v1/render/start",
            json={"script": script.model_dump(), "manifest": manifest.model_dump()},
        )
        assert start_resp.status_code == 200, start_resp.text
        job = start_resp.json()
        job_id = job["job_id"]
        assert job["backend"] == "local_background"

        # 2. Poll status até completar
        final_status = None
        for _ in range(30):
            st_resp = client.get(f"/api/v1/render/status/{job_id}")
            assert st_resp.status_code == 200
            final_status = st_resp.json()
            if final_status["status"] == "completed":
                break
            time.sleep(0.05)

        assert final_status is not None
        assert final_status["status"] == "completed"
        assert final_status["progress"] == 100

        # 3. Download do MP4 gerado
        dl_resp = client.get(f"/api/v1/render/download/{job_id}")
        assert dl_resp.status_code == 200
        assert dl_resp.headers["content-type"] == "video/mp4"
        assert dl_resp.content.startswith(b"\x00\x00\x00\x18ftypmp42")
    finally:
        app.dependency_overrides.clear()


def test_validate_script_endpoint_realtime() -> None:
    script, _ = _sample_script_and_manifest()
    client = TestClient(app)
    resp = client.post("/api/v1/scripts/validate", json=script.model_dump())
    assert resp.status_code == 200
    assert resp.json()["valid"] is True
