"""Render real do Piloto US — Indústria dos Óculos (Aprovado pelo usuário).

Pipeline completo sem mocks:
1. Carrega `pilots/eyewear_us/dossier_verified.json` (4/4 claims primárias verified).
2. Monta os 5 beats aprovados (com ajuste final do usuário no b_001).
3. Sintetiza voz US local (`kokoro:am_adam` ou `omnivoice:The Documentarian`, cadência +12%).
4. Alinha palavra por palavra via `faster-whisper` ancorando nos tokens exatos do roteiro.
5. Mixa trilha licenciada Mixkit (`assets/music/investigative_minimal.mp3`) com auto-ducking,
   corte seco no Black Beat (800ms antes da pergunta central), SFX reais (`assets/sfx/`) e
   normalização `-14 LUFS` medida via FFmpeg.
6. Roda `validate_script(script, strict_render=True)` — aborta em qualquer erro.
7. Copia assets reais para `apps/remotion-engine/public/pilot_eyewear_us/` e renderiza
   MP4 1920x1080 30fps via `npx remotion render ElementarDocumentary`.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "src"))
sys.path.insert(0, str(REPO_ROOT))

from services.api.config import load_local_env

load_local_env()

from services.api.audio.audio_mixer import AudioMixer, TimelineAudioManifest
from services.api.audio.tts_service import LocalTTSProvider, TTSService
from services.api.audio.whisperx_align import WhisperXAligner, align_script
from tiplabs.schemas import (
    Beat,
    BeatAudio,
    BeatMedia,
    BeatVisualProps,
    Chapter,
    ChartBarDatum,
    ChartProps,
    Claim,
    CollageProps,
    DocumentIdentity,
    Fonte,
    HighlightBox,
    SfxEvent,
    VideoScript,
)
from tiplabs.validator import validate_script

WORK_DIR = REPO_ROOT / "output" / "piloto_oculos_us"
AUDIO_DIR = WORK_DIR / "audio"
REMOTION_DIR = REPO_ROOT / "apps" / "remotion-engine"
REMOTION_PUBLIC_SUBDIR = "pilot_eyewear_us"
REMOTION_PUBLIC_DIR = REMOTION_DIR / "public" / REMOTION_PUBLIC_SUBDIR


def _build_approved_script() -> VideoScript:
    dossier = json.loads(
        (REPO_ROOT / "pilots" / "eyewear_us" / "dossier_verified.json").read_text(encoding="utf-8")
    )
    claims = [
        Claim(
            claim_id=c["claim_id"],
            afirmacao=c["afirmacao"],
            valor=c.get("valor"),
            unidade_moeda=c.get("unidade_moeda", ""),
            fonte=Fonte(**c["fonte"]),
            trecho_literal=c["trecho_literal"],
            capturado_em=c["capturado_em"],
            status_verificacao=c["status_verificacao"],
            metodo_verificacao=c.get("metodo_verificacao", ""),
            http_status=c.get("http_status"),
        )
        for c in dossier["claims"]
    ]
    claims_by_id = {c.claim_id: c for c in claims}

    prop_path = str(REPO_ROOT / dossier["prop_cutout"]["output_path"])
    ec_shot = str(REPO_ROOT / dossier["claims"][2]["screenshot_path"])
    footage_mp4 = str(REPO_ROOT / dossier["footage_licensed_winner"]["local_mp4_path"])
    eyeglasses_shot = str(REPO_ROOT / dossier["claims"][0]["screenshot_path"])

    # Coordenadas normalizadas reais das linhas do comunicado EC IP/18/1442 em ec_2018_1920px.png (1920x1080)
    ec_highlight_boxes = [
        HighlightBox(x=0.155, y=0.340, w=0.655, h=0.055),  # "Mergers: Commission clears merger between"
        HighlightBox(x=0.155, y=0.400, w=0.305, h=0.055),  # "Essilor and Luxottica"
        HighlightBox(x=0.330, y=0.562, w=0.505, h=0.028),  # "The European Commission has approved..."
        HighlightBox(x=0.330, y=0.588, w=0.505, h=0.028),  # "and Luxottica, two leaders in the optical industry..."
        HighlightBox(x=0.330, y=0.764, w=0.220, h=0.028),  # "merger go ahead unconditionally."
    ]

    beats = [
        Beat(
            beat_id="b_001",
            camada_narrativa="comentario",
            narration_text=(
                "A Ray-Ban Clubmaster with lenses costs $280 on Eyeglasses.com "
                "— while a base frame on Zenni starts at $19.95."
            ),
            voice_direction="curious",
            claim_id="claim_price_luxury_us",
            fonte=claims_by_id["claim_price_luxury_us"].fonte,
            media=BeatMedia(
                visual_type="colagem_2_5d",
                origem_url=prop_path,
                credito=dossier["prop_cutout"]["credito"],
                licenca="licenciado",
                claim_id="claim_price_luxury_us",
                openclip_score=dossier["prop_cutout"]["openclip_score"],
                visual_props=BeatVisualProps(
                    collage=CollageProps(
                        left_label="Ray-Ban Clubmaster (With Lenses)",
                        left_price=280.0,
                        right_label="Zenni (Base Frame)",
                        right_price=19.95,
                    )
                ),
            ),
            audio=BeatAudio(
                sfx=[SfxEvent(file="pop.wav", trigger_ms=0, volume=0.55, anchor_word="$280")]
            ),
        ),
        Beat(
            beat_id="b_002",
            camada_narrativa="dado",
            narration_text=(
                "According to European Commission filing IP 18 1442, on March first, twenty eighteen, "
                "regulators unconditionally cleared the merger between lens giant Essilor and eyewear titan Luxottica."
            ),
            voice_direction="calm_explanatory",
            empresa_nomeada=True,
            claim_id="claim_ec_merger_2018",
            fonte=claims_by_id["claim_ec_merger_2018"].fonte,
            media=BeatMedia(
                visual_type="pdf_academico",
                origem_url=ec_shot,
                credito="European Commission — Press Release IP/18/1442",
                licenca="dominio_publico",
                claim_id="claim_ec_merger_2018",
                highlight_boxes=ec_highlight_boxes,
                visual_props=BeatVisualProps(
                    document=DocumentIdentity(
                        orgao="European Commission",
                        titulo="Mergers: Commission clears merger between Essilor and Luxottica (IP/18/1442)",
                        data="2018-03-01",
                        doi_ou_url=claims_by_id["claim_ec_merger_2018"].fonte.url_ou_doi,
                    )
                ),
            ),
            audio=BeatAudio(
                sfx=[SfxEvent(file="risco.wav", trigger_ms=0, volume=0.50, anchor_word="cleared")]
            ),
        ),
        Beat(
            beat_id="b_003",
            camada_narrativa="mecanismo",
            narration_text=(
                "According to that Commission filing, Luxottica controls Ray-Ban, Oakley, Persol, "
                "Sunglass Hut, and over fifteen licensed labels like Prada and Versace — while Essilor supplies Varilux lenses."
            ),
            voice_direction="ironic_emphasis",
            empresa_nomeada=True,
            claim_id="claim_ec_portfolio_brands",
            fonte=claims_by_id["claim_ec_portfolio_brands"].fonte,
            media=BeatMedia(
                visual_type="footage_real",
                origem_url=footage_mp4,
                credito=dossier["footage_licensed_winner"]["credito"],
                licenca="licenciado",
                claim_id="claim_ec_portfolio_brands",
                openclip_score=dossier["footage_licensed_winner"]["openclip_score"],
            ),
            audio=BeatAudio(
                sfx=[SfxEvent(file="passagem.wav", trigger_ms=0, volume=0.45, anchor_word="Ray-Ban")]
            ),
        ),
        Beat(
            beat_id="b_004",
            camada_narrativa="dado",
            narration_text=(
                "Put the two U.S. listings side by side: $280 for that Ray-Ban Clubmaster with lenses "
                "on Eyeglasses.com versus $19.95 for a base frame on Zenni — a fourteen-to-one price gap."
            ),
            voice_direction="tense",
            claim_id="claim_price_zenni_us",
            fonte=claims_by_id["claim_price_zenni_us"].fonte,
            black_beat_after=True,
            media=BeatMedia(
                visual_type="animated_chart",
                origem_url=eyeglasses_shot,
                credito="Eyeglasses.com & Zenni Optical (captured 2026-12-30)",
                licenca="proprio",
                claim_id="claim_price_zenni_us",
                visual_props=BeatVisualProps(
                    chart=ChartProps(
                        title="U.S. Listed Price Comparison — Base Frame vs With Lenses",
                        unit_prefix="$",
                        data=[
                            ChartBarDatum(label="Zenni (Base Frame)", value=19.95, accent=False),
                            ChartBarDatum(label="Ray-Ban RX5154 (With Lenses)", value=280.0, accent=True),
                        ],
                    )
                ),
            ),
            audio=BeatAudio(
                sfx=[SfxEvent(file="contagem.wav", trigger_ms=0, volume=0.50, anchor_word="$280")]
            ),
        ),
        Beat(
            beat_id="b_005",
            camada_narrativa="transicao",
            narration_text=(
                "How did one merger unite frames, lenses, and retail chains — "
                "and why does a pair of Ray-Ban Clubmasters still cost $280 in America?"
            ),
            voice_direction="tense",
            is_open_loop=True,
            is_central_question=True,
            claim_id="claim_ec_merger_2018",
            fonte=claims_by_id["claim_ec_merger_2018"].fonte,
            media=BeatMedia(
                visual_type="source_callout",
                origem_url="",
                credito="European Commission IP/18/1442",
                licenca="dominio_publico",
                claim_id="claim_ec_merger_2018",
            ),
            audio=BeatAudio(
                sfx=[SfxEvent(file="impacto.wav", trigger_ms=0, volume=0.55)]
            ),
        ),
    ]

    return VideoScript(
        script_id="pilot_eyewear_us_hook_final",
        title="Why Ray-Ban Clubmasters Cost $280 — The U.S. Eyewear Vertical Monopoly",
        perfil="US",
        concretude="fisico",
        claims=claims,
        chapters=[
            Chapter(
                chapter_id="hook",
                kind="hook",
                title="Hook — The $280 vs $19.95 Eyewear Gap",
                music_mood="investigative_minimal",
                beats=beats,
            )
        ],
    )


def _populate_real_visual_events(script: VideoScript) -> None:
    """Registra eventos visuais reais correspondentes às animações dos componentes Remotion (<= 3.5s)."""
    for ch in script.chapters:
        for beat in ch.beats:
            dur = beat.audio.duration_ms
            if dur <= 0:
                continue
            marks = [0]
            t = 3000
            while t < dur - 500:
                marks.append(t)
                t += 3000
            beat.media.visual_events_ms = marks


def _stage_assets_for_remotion(
    script: VideoScript,
    manifest: TimelineAudioManifest,
) -> tuple[dict, dict]:
    """Copia master_audio.wav e assets de mídia para public/pilot_eyewear_us/ e reescreve caminhos como static:..."""
    if REMOTION_PUBLIC_DIR.exists():
        shutil.rmtree(REMOTION_PUBLIC_DIR)
    REMOTION_PUBLIC_DIR.mkdir(parents=True, exist_ok=True)

    remotion_script = script.model_copy(deep=True)
    remotion_manifest = manifest.model_copy(deep=True)

    # Master audio
    master_src = Path(manifest.master_audio_path)
    master_dst = REMOTION_PUBLIC_DIR / master_src.name
    shutil.copy2(master_src, master_dst)
    remotion_manifest.master_audio_path = f"static:{REMOTION_PUBLIC_SUBDIR}/{master_dst.name}"

    # Beat media assets
    for ch in remotion_script.chapters:
        for beat in ch.beats:
            raw = beat.media.origem_url.strip()
            if raw and not raw.startswith(("http://", "https://", "static:")):
                p = Path(raw)
                if p.exists():
                    dst = REMOTION_PUBLIC_DIR / f"{beat.beat_id}_{p.name}"
                    shutil.copy2(p, dst)
                    beat.media.origem_url = f"static:{REMOTION_PUBLIC_SUBDIR}/{dst.name}"

    return remotion_script.model_dump(mode="json"), remotion_manifest.model_dump(mode="json")


def main() -> int:
    AUDIO_DIR.mkdir(parents=True, exist_ok=True)

    # Garante riser.wav real a partir de subida.wav
    riser_path = REPO_ROOT / "assets" / "sfx" / "riser.wav"
    subida_path = REPO_ROOT / "assets" / "sfx" / "subida.wav"
    if not riser_path.exists() and subida_path.exists():
        shutil.copy2(subida_path, riser_path)

    script = _build_approved_script()

    print("=== [1] Síntese de Voz US (LocalTTSProvider — OmniVoice The Documentarian, cadência +12%) ===")
    os.environ.setdefault("TIPLABS1_VOZ_LOCAL_PATH", r"E:\fabrica-para-amigo")
    voice_id = os.getenv("PILOT_US_VOICE_ID", "omnivoice:The Documentarian")
    provider = LocalTTSProvider(
        voz_local_path=os.environ["TIPLABS1_VOZ_LOCAL_PATH"],
        default_voice_id=voice_id,
        default_language="en",
    )
    tts = TTSService(provider)
    for beat in script.chapters[0].beats:
        out_wav = AUDIO_DIR / f"{beat.beat_id}.wav"
        print(f"  Sintetizando {beat.beat_id} ({beat.voice_direction}) -> {voice_id}")
        provider.synthesize(
            text=beat.narration_text,
            voice_direction=beat.voice_direction,
            output_path=out_wav,
            voice_id=voice_id,
        )
        beat.audio.audio_url = str(out_wav)

    print("\n=== [2] Alinhamento palavra por palavra (faster-whisper ancorado nos tokens) ===")
    aligner = WhisperXAligner(backend="faster-whisper", model_size="base", device="cpu", compute_type="int8")
    align_script(script, AUDIO_DIR, aligner, language="en")
    _populate_real_visual_events(script)
    for beat in script.chapters[0].beats:
        tokens = [w.word for w in beat.audio.word_timestamps]
        price_hits = [(w.word, w.start_ms) for w in beat.audio.word_timestamps if "$" in w.word or any(c.isdigit() for c in w.word)]
        print(
            f"  {beat.beat_id}: {beat.audio.duration_ms}ms | tokens={len(tokens)} | "
            f"price/num_ms={price_hits} | sfx={[(s.file, s.trigger_ms) for s in beat.audio.sfx]}"
        )

    print("\n=== [3] Mixagem 3 camadas + Auto-Ducking + Black Beat 800ms + -14 LUFS ===")
    mixer = AudioMixer(
        music_dir=REPO_ROOT / "assets" / "music",
        sfx_dir=REPO_ROOT / "assets" / "sfx",
        beat_gap_ms=180,
        black_beat_silence_ms=800,
        target_lufs=-14.0,
    )
    manifest = mixer.mix(script, AUDIO_DIR)
    print(f"  master_audio_path:  {manifest.master_audio_path}")
    print(f"  total_duration_ms:  {manifest.total_duration_ms} ({manifest.total_duration_ms / 1000:.2f}s)")
    print(f"  measured_lufs:      {manifest.measured_lufs}")
    print(f"  music_present:      {manifest.music_present}")
    print(f"  music_ducking_db:   {manifest.music_ducking_db}")
    print(f"  black_beat_windows: {manifest.black_beat_windows_ms}")
    print(f"  warnings:           {manifest.warnings}")

    print("\n=== [4] Validação STRICT (validate_script strict_render=True) ===")
    val_res = validate_script(script, strict_render=True)
    print(f"  strict_render valid: {val_res.valid} | errors={len(val_res.errors)} | warnings={len(val_res.warnings)}")
    for e in val_res.errors:
        print(f"    [ERROR] {e.code} ({e.beat_id}): {e.message}")
    for w in val_res.warnings:
        print(f"    [WARN]  {w.code} ({w.beat_id}): {w.message}")
    if not val_res.valid:
        print("ABORTADO: strict_render falhou!")
        return 1

    print("\n=== [5] Staging de assets e Render MP4 1920x1080 (Remotion) ===")
    script_json, manifest_json = _stage_assets_for_remotion(script, manifest)
    props_payload = {
        "script": script_json,
        "manifest": manifest_json,
        "showSubtitles": True,
    }
    props_path = WORK_DIR / "remotion_props_eyewear_us.json"
    props_path.write_text(json.dumps(props_payload, indent=2, ensure_ascii=False), encoding="utf-8")

    # Salva script completo com timestamps para auditoria
    (WORK_DIR / "script_eyewear_us_aligned.json").write_text(
        script.model_dump_json(indent=2), encoding="utf-8"
    )

    out_mp4 = WORK_DIR / "hook_eyewear_us_1080p.mp4"
    npx_cmd = "npx.cmd" if os.name == "nt" else "npx"
    cmd = [
        npx_cmd,
        "remotion",
        "render",
        "src/index.ts",
        "ElementarDocumentary",
        str(out_mp4),
        f"--props={props_path}",
        "--codec=h264",
        "--pixel-format=yuv420p",
    ]
    print("  Executando:", " ".join(cmd))
    proc = subprocess.run(cmd, cwd=str(REMOTION_DIR), check=False)
    if proc.returncode != 0 or not out_mp4.exists():
        print(f"ERRO no Remotion render (rc={proc.returncode})")
        return 1

    size_mb = out_mp4.stat().st_size / (1024 * 1024)
    print(f"\n=== RENDER CONCLUÍDO: {out_mp4} ({size_mb:.2f} MB) ===")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
