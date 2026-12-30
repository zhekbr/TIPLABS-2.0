"""Aplicação FastAPI do TipLabs 2.0 — Fases 2 e 3 (Roteiro Multi-Agente + Motor de Áudio)."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Optional

from fastapi import Depends, FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from pydantic import BaseModel, ConfigDict, Field

from services.api.config import load_local_env

load_local_env()

from services.api.agents.llm_client import (
    LLMClientError,
    StructuredLLMClient,
    UnifiedLLMClient,
)
from services.api.agents.models import GenerateScriptRequest, PipelineResult
from services.api.agents.orchestrator import ScriptOrchestrator
from services.api.audio.audio_mixer import (
    AudioMixer,
    AudioMixerError,
    TimelineAudioManifest,
)
from services.api.audio.tts_service import (
    TTSProvider,
    TTSResult,
    TTSService,
    TTSServiceError,
    create_tts_provider,
)
from services.api.audio.whisperx_align import (
    WhisperXAligner,
    WordAligner,
    align_beat,
    align_script,
)
from services.api.media.media_hunter import (
    MediaHunter,
    MediaHunterError,
    MediaHuntResult,
)
from services.api.media.vision_ranker import VisionRanker
from services.api.workers.render_worker import RenderJobStatus, RenderManager
from tiplabs.schemas import Beat, VideoScript, VoiceDirection
from tiplabs.validator import ValidationResult, validate_script

app = FastAPI(
    title="TipLabs 2.0 — DNA Elementar API",
    version="0.6.0",
    description="Pipeline multi-agente, motor de áudio, captura visual e render Remotion (PRD v2.1).",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# --- Dependencies (overrideable em testes) ---


def get_llm_client() -> StructuredLLMClient:
    return UnifiedLLMClient()


def get_tts_provider() -> TTSProvider:
    return create_tts_provider()


def get_word_aligner() -> WordAligner:
    backend = os.getenv("TIPLABS_ALIGNER_BACKEND", "auto")
    return WhisperXAligner(backend=backend)  # type: ignore[arg-type]


def get_audio_mixer() -> AudioMixer:
    return AudioMixer(
        music_dir=Path(os.getenv("TIPLABS_MUSIC_DIR", "assets/music")),
        sfx_dir=Path(os.getenv("TIPLABS_SFX_DIR", "assets/sfx")),
    )


_DEFAULT_RENDER_MANAGER = RenderManager()


def get_media_hunter() -> MediaHunter:
    llm = UnifiedLLMClient()
    return MediaHunter(vision_ranker=VisionRanker(llm))


def get_render_manager() -> RenderManager:
    return _DEFAULT_RENDER_MANAGER


# --- Request / Response models da Fase 3 ---


class SynthesizeAudioRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    script: VideoScript
    output_dir: Optional[str] = None
    voice_id: Optional[str] = None


class SynthesizeAudioResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    script: VideoScript
    manifest: TimelineAudioManifest


class RegenerateBeatRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    script: VideoScript
    beat_id: str = Field(..., min_length=1)
    new_voice_direction: VoiceDirection
    output_dir: Optional[str] = None
    voice_id: Optional[str] = None


class RegenerateBeatResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    beat: Beat
    tts_result: TTSResult


# --- Request / Response models da Fase 4 ---


class HuntMediaRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    script: VideoScript
    output_dir: Optional[str] = None


class SelectCandidateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    script: VideoScript
    beat_id: str = Field(..., min_length=1)
    candidate_id: str = Field(..., min_length=1)


class SelectCandidateResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    beat: Beat
    script: VideoScript


# --- Request / Response models da Fase 6 ---


class StartRenderRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    script: VideoScript
    manifest: TimelineAudioManifest
    composition_id: str = "ElementarDocumentary"
    show_subtitles: bool = True


# --- Rotas ---


@app.get("/health")
def healthcheck() -> dict[str, str]:
    return {"status": "ok", "phase": "6"}


@app.post("/api/v1/scripts/validate", response_model=ValidationResult)
def validate_script_endpoint(script: VideoScript) -> ValidationResult:
    return validate_script(script)


@app.post("/api/v1/scripts/generate", response_model=PipelineResult)
def generate_script(
    request: GenerateScriptRequest,
    llm: StructuredLLMClient = Depends(get_llm_client),
) -> PipelineResult:
    orchestrator = ScriptOrchestrator(llm)
    try:
        result = orchestrator.run(
            tema=request.tema,
            idioma=request.idioma,
            concretude=request.concretude,
            max_repair_attempts=request.max_repair_attempts,
        )
    except LLMClientError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc

    if not result.validation.valid:
        raise HTTPException(
            status_code=422,
            detail={
                "message": (
                    f"Roteiro permaneceu inválido após {len(result.repair_history)} "
                    "tentativas de auto-correção."
                ),
                "errors": [e.model_dump() for e in result.validation.errors],
                "repair_history": [r.model_dump() for r in result.repair_history],
            },
        )

    return result


@app.post("/api/v1/audio/synthesize", response_model=SynthesizeAudioResponse)
def synthesize_audio(
    request: SynthesizeAudioRequest,
    tts_provider: TTSProvider = Depends(get_tts_provider),
    aligner: WordAligner = Depends(get_word_aligner),
    mixer: AudioMixer = Depends(get_audio_mixer),
) -> SynthesizeAudioResponse:
    script = request.script.model_copy(deep=True)
    out_dir = (
        Path(request.output_dir)
        if request.output_dir
        else Path("output") / script.script_id / "audio"
    )
    beats_dir = out_dir / "beats"

    tts_service = TTSService(tts_provider)
    try:
        tts_service.synthesize_script(script, beats_dir, voice_id=request.voice_id)
        align_script(script, beats_dir, aligner)
        manifest = mixer.mix(script, out_dir)
    except (TTSServiceError, AudioMixerError, FileNotFoundError) as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc

    return SynthesizeAudioResponse(script=script, manifest=manifest)


@app.post("/api/v1/audio/regenerate-beat", response_model=RegenerateBeatResponse)
def regenerate_beat(
    request: RegenerateBeatRequest,
    tts_provider: TTSProvider = Depends(get_tts_provider),
    aligner: WordAligner = Depends(get_word_aligner),
) -> RegenerateBeatResponse:
    script = request.script.model_copy(deep=True)
    out_dir = (
        Path(request.output_dir)
        if request.output_dir
        else Path("output") / script.script_id / "audio" / "beats"
    )

    tts_service = TTSService(tts_provider)
    try:
        tts_result = tts_service.regenerate_beat_audio(
            script,
            request.beat_id,
            request.new_voice_direction,
            out_dir,
            voice_id=request.voice_id,
        )
        lang = "pt" if script.perfil == "BR" else "en"
        target_beat = next(
            b
            for ch in script.chapters
            for b in ch.beats
            if b.beat_id == request.beat_id
        )
        align_beat(target_beat, Path(tts_result.audio_path), aligner, language=lang)
    except TTSServiceError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc

    return RegenerateBeatResponse(beat=target_beat, tts_result=tts_result)


@app.post("/api/v1/media/hunt", response_model=MediaHuntResult)
def hunt_media(
    request: HuntMediaRequest,
    hunter: MediaHunter = Depends(get_media_hunter),
) -> MediaHuntResult:
    script = request.script.model_copy(deep=True)
    out_dir = (
        Path(request.output_dir)
        if request.output_dir
        else Path("output") / script.script_id / "media"
    )
    try:
        return hunter.hunt(script, out_dir)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@app.post("/api/v1/media/select-candidate", response_model=SelectCandidateResponse)
def select_media_candidate(
    request: SelectCandidateRequest,
) -> SelectCandidateResponse:
    script = request.script.model_copy(deep=True)
    try:
        beat = MediaHunter.select_candidate(
            script,
            beat_id=request.beat_id,
            candidate_id=request.candidate_id,
        )
    except MediaHunterError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return SelectCandidateResponse(beat=beat, script=script)


@app.post("/api/v1/render/start", response_model=RenderJobStatus)
def start_render(
    request: StartRenderRequest,
    manager: RenderManager = Depends(get_render_manager),
) -> RenderJobStatus:
    return manager.start_render(
        script=request.script,
        manifest=request.manifest,
        composition_id=request.composition_id,
        show_subtitles=request.show_subtitles,
    )


@app.get("/api/v1/render/status/{job_id}", response_model=RenderJobStatus)
def get_render_status(
    job_id: str,
    manager: RenderManager = Depends(get_render_manager),
) -> RenderJobStatus:
    status = manager.get_status(job_id)
    if status is None:
        raise HTTPException(status_code=404, detail=f"Job de render '{job_id}' não encontrado.")
    return status


@app.get("/api/v1/render/download/{job_id}")
def download_render(
    job_id: str,
    manager: RenderManager = Depends(get_render_manager),
) -> FileResponse:
    status = manager.get_status(job_id)
    if status is None:
        raise HTTPException(status_code=404, detail=f"Job de render '{job_id}' não encontrado.")
    if status.status != "completed" or not status.output_path:
        raise HTTPException(
            status_code=409,
            detail=f"Render '{job_id}' ainda não concluído (status={status.status}, progress={status.progress}%).",
        )
    file_path = Path(status.output_path)
    if not file_path.exists():
        raise HTTPException(status_code=404, detail="Arquivo MP4 renderizado não encontrado no disco.")
    return FileResponse(
        path=str(file_path),
        media_type="video/mp4",
        filename=file_path.name,
    )
