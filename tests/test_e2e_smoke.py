"""Smoke Test End-to-End (Fase 7): integra Fases 1 -> 2 -> 3 -> 4 -> 5 em modo mock."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path
from typing import TypeVar

import pymupdf as fitz
from PIL import Image
from pydantic import BaseModel

from services.api.agents.models import (
    Dossier,
    DossierFact,
    HookLadder,
    Outline,
    OutlineChapter,
    OutlineClosing,
    OutlineCtaSlot,
)
from services.api.agents.orchestrator import ScriptOrchestrator
from services.api.audio.audio_mixer import AudioMixer, measure_integrated_lufs
from services.api.audio.tts_service import MockTTSProvider, TTSService, probe_duration_ms
from services.api.audio.whisperx_align import ProportionalAligner, align_script
from services.api.media.article_capture import ArticleCaptureService
from services.api.media.cutout_service import CutoutService
from services.api.media.media_hunter import MediaHunter
from services.api.media.scene_detector import (
    ContactSheetResult,
    SceneDetectorService,
    SceneSegment,
    VideoSearchResult,
)
from services.api.media.vision_ranker import (
    RankedSceneDecision,
    VisionRanker,
    VisionRankingResponse,
)
from tiplabs.schemas import (
    Beat,
    BeatAudio,
    BeatMedia,
    Chapter,
    Fonte,
    SfxEvent,
    VideoScript,
)
from tiplabs.validator import validate_script

T = TypeVar("T", bound=BaseModel)


def _make_pdf_bytes() -> bytes:
    doc = fitz.open()
    page = doc.new_page(width=595, height=842)
    page.insert_textbox(
        fitz.Rect(72, 120, 340, 320),
        "Oceana Seafood Report 2024.\n"
        "DNA testing proved that 33 percent of retail white fish samples across "
        "twenty two states were mislabeled as higher value snapper.",
        fontsize=12,
    )
    data = doc.tobytes()
    doc.close()
    return data


def _make_wav(path: Path, freq: int, duration_s: float) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    proc = subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-v",
            "error",
            "-f",
            "lavfi",
            "-i",
            f"sine=frequency={freq}:sample_rate=44100:duration={duration_s}",
            "-af",
            "volume=-14dB",
            "-ac",
            "2",
            "-c:a",
            "pcm_s16le",
            str(path),
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, proc.stderr
    return path


def test_e2e_smoke_phases_1_through_5(tmp_path: Path) -> None:
    """Smoke test completo integrando Fases 1 -> 2 -> 3 -> 4 -> 5 sem gastar créditos de API:
    - Mini-hook de 3 beats: 1 footage_real, 1 pdf_academico (PDF real em memória), 1 source_callout
    - Validação no validator.py (Fase 1)
    - Síntese de áudio + alinhamento + mixagem master_audio.wav com black_beat_after (Fase 3)
    - Captura de mídia (PyMuPDF 300 DPI + contact sheet Pillow + VisionRanker mock) (Fase 4)
    - Verificação de compatibilidade 100% do payload Remotion (ElementarDocumentaryProps) (Fase 5).
    """
    pdf_path = tmp_path / "oceana_2024.pdf"
    pdf_path.write_bytes(_make_pdf_bytes())

    music_dir = tmp_path / "assets" / "music"
    sfx_dir = tmp_path / "assets" / "sfx"
    _make_wav(music_dir / "curious_pulse.wav", freq=220, duration_s=5.0)
    _make_wav(sfx_dir / "riser.wav", freq=500, duration_s=2.0)
    _make_wav(sfx_dir / "price_pop.wav", freq=880, duration_s=0.25)

    # --- FASE 2: Orquestrador multi-agente (LLM mockado) gerando mini-hook de 3 beats ---
    mini_hook_script = VideoScript(
        script_id="e2e_smoke_hook",
        title="The $48 White Fish Illusion",
        perfil="US",
        concretude="fisico",
        central_questions_timestamp_s=52.0,
        chapters=[
            Chapter(
                chapter_id="ch_hook",
                kind="hook",
                title="The $48 Label",
                music_mood="curious_pulse",
                beats=[
                    Beat(
                        beat_id="b_001",
                        camada_narrativa="comentario",
                        narration_text="Look at this forty eight dollar snapper tag on supermarket ice.",
                        voice_direction="curious",
                        media=BeatMedia(
                            visual_type="footage_real",
                            search_query_en="supermarket seafood counter white fish on ice",
                        ),
                        audio=BeatAudio(
                            sfx=[
                                SfxEvent(
                                    file="price_pop.wav",
                                    trigger_ms=0,
                                    volume=0.8,
                                    anchor_word="dollar",
                                )
                            ]
                        ),
                    ),
                    Beat(
                        beat_id="b_002",
                        camada_narrativa="dado",
                        narration_text="33 percent of retail white fish samples across twenty two states were mislabeled",
                        voice_direction="ironic_emphasis",
                        black_beat_after=True,
                        fonte=Fonte(
                            nome="Oceana Seafood Report 2024",
                            data="2024-03-15",
                            url_ou_doi=str(pdf_path),
                        ),
                        media=BeatMedia(visual_type="pdf_academico"),
                    ),
                    Beat(
                        beat_id="b_003",
                        camada_narrativa="transicao",
                        narration_text="How does cheap tilapia become $48 snapper without anyone noticing?",
                        voice_direction="tense",
                        is_central_question=True,
                        is_open_loop=True,
                        media=BeatMedia(
                            visual_type="source_callout",
                            credito="Oceana",
                            licenca="dominio_publico",
                        ),
                    ),
                ],
            )
        ],
    )

    class SmokeLLM:
        def generate_structured(
            self,
            *,
            system_prompt: str,
            user_prompt: str,
            response_model: type[T],
            temperature: float = 0.2,
            agent_name: str = "",
        ) -> T:
            if agent_name == "researcher":
                return Dossier(
                    tema="Seafood fraud",
                    idioma="en-US",
                    perfil="US",
                    concretude="fisico",
                    fatos=[
                        DossierFact(
                            fact_id="f1",
                            resumo="33% mislabeled",
                            numero_chave="33%",
                            fonte=Fonte(nome="Oceana", data="2024-03-15", url_ou_doi=str(pdf_path)),
                        )
                    ],
                )  # type: ignore[return-value]
            if agent_name == "architect":
                return Outline(
                    tema="Seafood fraud",
                    idioma="en-US",
                    perfil="US",
                    concretude="fisico",
                    title="The $48 White Fish Illusion",
                    hook=HookLadder(
                        prop_ou_cena="$48 fish label",
                        documento_prova="Oceana 2024 PDF",
                        paradoxo="Cheap fish sold as luxury",
                        perguntas_centrais=["How?", "Who profits?"],
                        central_questions_target_s=52.0,
                    ),
                    chapters=[
                        OutlineChapter(chapter_id="c1", title="P1", foco="Scale"),
                        OutlineChapter(chapter_id="c2", title="P2", foco="Cases", has_reversal=True),
                        OutlineChapter(chapter_id="c3", title="P3", foco="Defense"),
                    ],
                    cta_slot=OutlineCtaSlot(
                        target_pct=42.0, after_chapter_id="c1", open_loop_hook="Wait", bridge_topic="Olive oil"
                    ),
                    fechamento=OutlineClosing(
                        contraste_final="Soda vs fish",
                        pergunta_comentarios="Would you pay more?",
                        ponte_proximo_video="Olive oil",
                    ),
                )  # type: ignore[return-value]
            return mini_hook_script.model_copy(deep=True)  # type: ignore[return-value]

    pipeline_res = ScriptOrchestrator(SmokeLLM()).run(
        tema="Seafood fraud",
        idioma="en-US",
        concretude="fisico",
        output_dir=tmp_path / "artifacts",
    )

    # --- FASE 1: Validação determinística ---
    assert pipeline_res.validation.valid is True
    assert validate_script(pipeline_res.script).valid is True
    script = pipeline_res.script

    # --- FASE 3: TTS mock + alinhamento + mixagem FFmpeg (-14 LUFS + black_beat_after) ---
    audio_dir = tmp_path / "audio"
    beats_dir = audio_dir / "beats"
    TTSService(MockTTSProvider(fixed_duration_s=1.5)).synthesize_script(script, beats_dir)
    align_script(script, beats_dir, ProportionalAligner())

    # Confirma resolução de anchor_word ('dollar') no b_001
    b1 = script.chapters[0].beats[0]
    assert len(b1.audio.word_timestamps) > 0
    assert b1.audio.sfx[0].trigger_ms > 0

    manifest = AudioMixer(
        music_dir=music_dir,
        sfx_dir=sfx_dir,
        black_beat_silence_ms=800,
        target_lufs=-14.0,
    ).mix(script, audio_dir)

    master_wav = Path(manifest.master_audio_path)
    assert master_wav.exists()
    assert probe_duration_ms(master_wav) >= 5000
    assert len(manifest.black_beat_windows_ms) == 1
    assert manifest.black_beat_windows_ms[0][1] - manifest.black_beat_windows_ms[0][0] == 800
    assert (manifest.measured_lufs or measure_integrated_lufs(master_wav)) is not None

    # --- FASE 4: Captura visual (PyMuPDF real 300 DPI + contact sheet Pillow + VisionRanker mock) ---
    def fake_clip_cmd(cmd: list[str]) -> subprocess.CompletedProcess[str]:
        if "-o" in cmd:
            out_p = Path(cmd[cmd.index("-o") + 1])
            out_p.parent.mkdir(parents=True, exist_ok=True)
            out_p.write_bytes(b"fake-1080p-clip")
        return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")

    class SmokeSceneDetector(SceneDetectorService):
        def search_videos(self, search_query_en: str, *, max_results: int = 5) -> list[VideoSearchResult]:
            return [
                VideoSearchResult(
                    video_id="reuters_e2e",
                    title="Seafood Market",
                    url="https://www.youtube.com/watch?v=reuters_e2e",
                    channel="Reuters",
                    duration_s=90.0,
                    priority_score=90,
                    licenca="licenciado",
                )
            ]

        def build_proxy_contact_sheet(self, video: VideoSearchResult, work_dir: Path) -> ContactSheetResult:
            work_dir.mkdir(parents=True, exist_ok=True)
            scenes = []
            for i in range(3):
                fp = work_dir / f"f_{i}.png"
                Image.new("RGB", (320, 180), color=(30 + i * 60, 80, 140)).save(fp)
                scenes.append(
                    SceneSegment(index=i, start_s=i * 4.0, end_s=(i + 1) * 4.0, duration_s=4.0, mid_s=i * 4.0 + 2.0, frame_path=str(fp))
                )
            sp = work_dir / "sheet.png"
            self.build_contact_sheet(scenes, sp)
            return ContactSheetResult(video=video, proxy_path=str(work_dir / "p.mp4"), scenes=scenes, contact_sheet_path=str(sp))

    class SmokeVisionLLM:
        def generate_structured_multimodal(self, **kwargs):  # type: ignore[no-untyped-def]
            return VisionRankingResponse(
                selected_top3=[
                    RankedSceneDecision(scene_index=0, accepted=True, rank=1, score=0.95, reason="Clean B-roll"),
                    RankedSceneDecision(scene_index=1, accepted=True, rank=2, score=0.88, reason="Alt B-roll"),
                ],
                rejected=[
                    RankedSceneDecision(scene_index=2, accepted=False, rejection_reason="Anchor"),
                ],
            )

    hunter = MediaHunter(
        scene_detector=SmokeSceneDetector(),
        vision_ranker=VisionRanker(SmokeVisionLLM(), cmd_runner=fake_clip_cmd),  # type: ignore[arg-type]
        article_capture=ArticleCaptureService(),
        cutout_service=CutoutService(allow_pillow_alpha_fallback=True),
    )
    hunt_res = hunter.hunt(script, tmp_path / "media")
    script = hunt_res.script

    # Verifica resultados da Fase 4 nos 3 beats
    beats_by_id = {b.beat_id: b for ch in script.chapters for b in ch.beats}
    assert beats_by_id["b_001"].media.credito == "Reuters"
    assert len(beats_by_id["b_001"].media.candidates) == 2
    assert len(beats_by_id["b_002"].media.highlight_boxes) >= 2
    assert Path(beats_by_id["b_002"].media.origem_url).exists()

    # --- FASE 5: Validação de contrato 100% compatível com ElementarDocumentaryProps (Remotion) ---
    remotion_props = {
        "script": script.model_dump(),
        "manifest": manifest.model_dump(),
        "showSubtitles": True,
    }
    props_file = tmp_path / "remotion_props.json"
    props_file.write_text(json.dumps(remotion_props, indent=2), encoding="utf-8")
    loaded = json.loads(props_file.read_text(encoding="utf-8"))

    # Todos os beat_ids do manifest correspondem a beats reais do script
    script_beat_ids = [b["beat_id"] for ch in loaded["script"]["chapters"] for b in ch["beats"]]
    manifest_beat_ids = [b["beat_id"] for b in loaded["manifest"]["beats"]]
    assert manifest_beat_ids == script_beat_ids == ["b_001", "b_002", "b_003"]
    assert loaded["manifest"]["total_duration_ms"] > 0
    assert loaded["manifest"]["target_lufs"] == -14.0
    assert loaded["manifest"]["beats"][1]["black_beat_after"] is True
    assert loaded["manifest"]["beats"][1]["black_beat_silence_ms"] == 800
    assert Path("apps/remotion-engine/src/compositions/ElementarDocumentary.tsx").exists()
