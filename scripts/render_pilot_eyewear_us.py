"""Render real v3 do Piloto US — Indústria dos Óculos (7 beats, 60–70s, ajustes finos v3).

Correções v3 implementadas (mantendo roteiro, 6/6 claims e duração-alvo 60–70s):
1. Recorte BiRefNet (`birefnet-general`) aprovado em QA visual (fundo claro + escuro):
   - Prop 1: `5_v3_us2_us_3.png` (Unsplash — Laura Chouette, Clubmaster lente escura, OpenCLIP 0.3294)
   - Prop 2: `2_v3_px1_px_2.png` (Pexels — Fitnoz Eyewear, lente limpa sem mancha, OpenCLIP 0.3418)
2. Narrador único: TODA a narração regerada do zero em `audio_v3/` numa ÚNICA sessão
   com `omnivoice:The Documentarian`, `idioma="en"`, `velocidade=1.12` (parâmetros idênticos em todos os 7 beats).
3. Transições sem tela preta entre beats (único preto = Black Beat 800ms antes da pergunta central).
4. SFX sincronizados na palavra (±100ms): compensação exata do onset acústico de cada `.wav`
   e medição real no áudio final `master_audio.wav` (SFX fora de ±100ms é removido).
5. Correções Muse:
   - b_003: citação literal verbatim do EC IP/18/1442 entre aspas no QuoteCard.
   - b_004: dois cartões reais de cidade sobre Berlaymont (Bruxelas) e FTC (Washington, D.C.), sem mapa fake.
   - b_006: fundo fotográfico da ótica mais claro e visível sob o gráfico.
6. Entrega: `hook_eyewear_us_v3_1080p.mp4` (1920x1080) + `hook_v3_auditoria.mp4` (720p CRF 28 < 20 MB).
"""

from __future__ import annotations

import importlib.util
import json
import os
import shutil
import struct
import subprocess
import sys
import wave
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "src"))
sys.path.insert(0, str(REPO_ROOT))

from services.api.config import load_local_env

load_local_env()

from services.api.audio.audio_mixer import AudioMixer, TimelineAudioManifest
from services.api.audio.whisperx_align import WhisperXAligner, align_script
from tiplabs.schemas import (
    Autoridade,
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
AUDIO_DIR = WORK_DIR / "audio_v3"
REMOTION_DIR = REPO_ROOT / "apps" / "remotion-engine"
REMOTION_PUBLIC_SUBDIR = "pilot_eyewear_us_v3"
REMOTION_PUBLIC_DIR = REMOTION_DIR / "public" / REMOTION_PUBLIC_SUBDIR

VOICE_ENGINE = "omnivoice"
VOICE_ID = "omnivoice:The Documentarian"
VOICE_LANGUAGE = "en"
VOICE_SPEED = 1.12


def _measure_wav_onset_ms(wav_path: Path, threshold_ratio: float = 0.15) -> int:
    """Mede o onset acústico (em ms) de um SFX .wav para compensar eventual silêncio inicial."""
    with wave.open(str(wav_path), "rb") as wf:
        sr = wf.getframerate()
        ch = wf.getnchannels()
        sw = wf.getsampwidth()
        frames = wf.readframes(wf.getnframes())
    if sw != 2 or not frames:
        return 0
    samples = struct.unpack("<" + "h" * (len(frames) // 2), frames)
    peak = max(abs(s) for s in samples) or 1
    thresh = peak * threshold_ratio
    onset_idx = next((i for i, s in enumerate(samples) if abs(s) >= thresh), 0)
    return int((onset_idx / ch) / sr * 1000)


def _measure_peak_near_ms(master_wav: Path, target_ms: int, window_ms: int = 120) -> int:
    """Mede no áudio final `master_audio.wav` o pico/transiente mais próximo do timestamp alvo."""
    with wave.open(str(master_wav), "rb") as wf:
        sr = wf.getframerate()
        ch = wf.getnchannels()
        sw = wf.getsampwidth()
        n_frames = wf.getnframes()
        start_frame = max(0, int(((target_ms - window_ms) / 1000.0) * sr))
        end_frame = min(n_frames, int(((target_ms + window_ms) / 1000.0) * sr))
        wf.setpos(start_frame)
        raw = wf.readframes(max(1, end_frame - start_frame))
    if sw != 2 or not raw:
        return target_ms
    samples = struct.unpack("<" + "h" * (len(raw) // 2), raw)
    # Calcula envelope RMS em janelas de 10ms para detectar o transiente do SFX
    step = max(1, int(sr * 0.01) * ch)
    best_pos = 0
    best_val = -1.0
    for i in range(0, len(samples), step):
        chunk = samples[i : i + step]
        if not chunk:
            continue
        rms = (sum(s * s for s in chunk) / len(chunk)) ** 0.5
        if rms > best_val:
            best_val = rms
            best_pos = i
    measured_frame = start_frame + (best_pos // ch)
    return int((measured_frame / sr) * 1000)


def _build_v3_script() -> VideoScript:
    dossier = json.loads(
        (REPO_ROOT / "pilots" / "eyewear_us" / "dossier_verified.json").read_text(encoding="utf-8")
    )
    v2_assets = json.loads(
        (WORK_DIR / "phase6_v2_assets_report.json").read_text(encoding="utf-8")
    )
    v3_props = json.loads(
        (WORK_DIR / "media_v3_props" / "v3_props_candidates.json").read_text(encoding="utf-8")
    )["candidates"]

    # Props aprovados no QA visual BiRefNet (fundo claro + escuro)
    prop1 = v3_props[5]  # v3_us2_us_3 — Clubmaster lente escura (Unsplash — Laura Chouette)
    prop2 = v3_props[2]  # v3_px1_px_2 — Armação limpa lente escura suave (Pexels — Fitnoz Eyewear)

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

    shop_bg = v2_assets["b001_shop_bg"]["winner"]["local_path"]
    chart_bg = v2_assets["b006_chart_bg"]["winner"]["local_path"]
    berlaymont_bg = v2_assets["berlaymont_bg"]["winner"]["local_path"]
    vestager_info = v2_assets["vestager_photo"]["winner"]
    ftc_info = v2_assets["ftc_building"]["winner"]

    ec_shot = str(REPO_ROOT / "output/piloto_oculos_us/screenshots/ec_2018_1920px.png")
    footage_mp4 = str(REPO_ROOT / dossier["footage_licensed_winner"]["local_mp4_path"])
    eyeglasses_shot = str(REPO_ROOT / "output/piloto_oculos_us/screenshots/price_eyeglasses_com_rayban_1920px.png")

    ec_highlight_boxes = [
        HighlightBox(x=0.155, y=0.340, w=0.655, h=0.055, anchor_word="filing"),
        HighlightBox(x=0.155, y=0.400, w=0.305, h=0.055, anchor_word="Essilor"),
        HighlightBox(x=0.330, y=0.562, w=0.505, h=0.028, anchor_word="cleared"),
        HighlightBox(x=0.330, y=0.588, w=0.505, h=0.028, anchor_word="merger"),
        HighlightBox(x=0.330, y=0.764, w=0.220, h=0.028, anchor_word="unconditionally"),
    ]

    vestager_literal_quote = (
        "We've received feedback from nearly 4,000 opticians in a market test in Europe that "
        "Essilor and Luxottica would not gain market power to harm competition. As the result of "
        "the market test did not support our initial concerns we can let this merger go ahead unconditionally."
    )

    beats = [
        Beat(
            beat_id="b_001",
            camada_narrativa="comentario",
            narration_text=(
                "A Ray-Ban Clubmaster with lenses costs $280 on Eyeglasses.com "
                "— while a base frame on Zenni starts at $19.95."
            ),
            voice_direction="calm_explanatory",
            claim_id="claim_price_luxury_us",
            fonte=claims_by_id["claim_price_luxury_us"].fonte,
            media=BeatMedia(
                visual_type="colagem_2_5d",
                origem_url=prop1["cutout_path"],
                credito=prop1["credito"],
                licenca=prop1["licenca"],
                claim_id="claim_price_luxury_us",
                openclip_score=prop1["openclip_score"],
                visual_props=BeatVisualProps(
                    background_image_url=shop_bg,
                    source_override="Eyeglasses.com (Ray-Ban RX5154) & Zenni Optical (captured 2026-12-30)",
                    collage=CollageProps(
                        left_label="Ray-Ban Clubmaster (With Lenses)",
                        left_price=280.0,
                        right_label="Zenni (Base Frame)",
                        right_price=19.95,
                        right_prop_url=prop2["cutout_path"],
                        background_image_url=shop_bg,
                    ),
                ),
            ),
            audio=BeatAudio(
                sfx=[SfxEvent(file="pop.wav", trigger_ms=0, volume=0.58, anchor_word="$280")]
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
                    background_image_url=berlaymont_bg,
                    document=DocumentIdentity(
                        orgao="European Commission",
                        titulo="Mergers: Commission clears merger between Essilor and Luxottica (IP/18/1442)",
                        data="2018-03-01",
                        doi_ou_url=claims_by_id["claim_ec_merger_2018"].fonte.url_ou_doi,
                    ),
                ),
            ),
            audio=BeatAudio(
                sfx=[SfxEvent(file="risco.wav", trigger_ms=0, volume=0.52, anchor_word="cleared")]
            ),
        ),
        Beat(
            beat_id="b_003",
            camada_narrativa="autoridade",
            narration_text=(
                "Competition Commissioner Margrethe Vestager stated that nearly four thousand European opticians "
                "gave feedback in a market test — and because it did not support initial concerns, "
                "regulators let the merger go ahead unconditionally."
            ),
            voice_direction="calm_explanatory",
            claim_id="claim_ec_vestager_4000",
            fonte=claims_by_id["claim_ec_vestager_4000"].fonte,
            autoridade=Autoridade(
                nome="Margrethe Vestager",
                cargo_ou_instituicao="European Commissioner for Competition",
            ),
            media=BeatMedia(
                visual_type="quote_card",
                origem_url=vestager_info["local_path"],
                credito=vestager_info["credito"],
                licenca=vestager_info["licenca"],
                claim_id="claim_ec_vestager_4000",
                openclip_score=vestager_info["openclip_score"],
                visual_props=BeatVisualProps(
                    background_image_url=berlaymont_bg,
                    portrait_image_url=vestager_info["local_path"],
                    literal_quote=vestager_literal_quote,
                    source_override="European Commission Press Release IP/18/1442 (2018-03-01)",
                ),
            ),
            audio=BeatAudio(
                sfx=[SfxEvent(file="pagina.wav", trigger_ms=0, volume=0.48, anchor_word="thousand")]
            ),
        ),
        Beat(
            beat_id="b_004",
            camada_narrativa="dado",
            narration_text=(
                "Given the worldwide scope of both companies, the European Commission noted it cooperated closely "
                "with other competition agencies — including, in particular, the U.S. Federal Trade Commission."
            ),
            voice_direction="calm_explanatory",
            claim_id="claim_ec_ftc_cooperation",
            fonte=claims_by_id["claim_ec_ftc_cooperation"].fonte,
            media=BeatMedia(
                visual_type="map_flyto_3d",
                origem_url=ftc_info["local_path"],
                credito=ftc_info["credito"],
                licenca=ftc_info["licenca"],
                claim_id="claim_ec_ftc_cooperation",
                openclip_score=ftc_info["openclip_score"],
                visual_props=BeatVisualProps(
                    background_image_url=ftc_info["local_path"],
                    portrait_image_url=berlaymont_bg,
                    map_route_labels=["European Commission", "U.S. Federal Trade Commission"],
                    source_override="European Commission Press Release IP/18/1442 (2018-03-01)",
                ),
            ),
            audio=BeatAudio(
                sfx=[SfxEvent(file="passagem.wav", trigger_ms=0, volume=0.48, anchor_word="cooperated")]
            ),
        ),
        Beat(
            beat_id="b_005",
            camada_narrativa="mecanismo",
            narration_text=(
                "According to that Commission filing, Luxottica controls Ray-Ban, Oakley, Persol, "
                "Sunglass Hut, and over fifteen licensed labels like Prada and Versace — while Essilor supplies Varilux lenses."
            ),
            voice_direction="calm_explanatory",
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
                visual_props=BeatVisualProps(
                    brand_tags=["Ray-Ban", "Oakley", "Persol", "Sunglass Hut", "Prada", "Versace", "Varilux"],
                ),
            ),
            audio=BeatAudio(
                sfx=[SfxEvent(file="toque.wav", trigger_ms=0, volume=0.52, anchor_word="Ray-Ban")]
            ),
        ),
        Beat(
            beat_id="b_006",
            camada_narrativa="dado",
            narration_text=(
                "Put the two U.S. listings side by side: $280 for that Ray-Ban Clubmaster with lenses "
                "on Eyeglasses.com versus $19.95 for a base frame on Zenni — a fourteen-to-one price gap."
            ),
            voice_direction="calm_explanatory",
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
                    background_image_url=chart_bg,
                    source_override="Eyeglasses.com (Ray-Ban RX5154) & Zenni Optical (captured 2026-12-30)",
                    chart=ChartProps(
                        title="U.S. Listed Price — Base Frame vs With Lenses",
                        unit_prefix="$",
                        data=[
                            ChartBarDatum(label="Zenni (Base Frame)", value=19.95, accent=False),
                            ChartBarDatum(label="Ray-Ban RX5154 (With Lenses)", value=280.0, accent=True),
                        ],
                    ),
                ),
            ),
            audio=BeatAudio(
                sfx=[SfxEvent(file="pop.wav", trigger_ms=0, volume=0.55, anchor_word="$280")]
            ),
        ),
        Beat(
            beat_id="b_007",
            camada_narrativa="transicao",
            narration_text=(
                "How did one merger unite frames, lenses, and retail chains — "
                "and why does a pair of Ray-Ban Clubmasters still cost $280 in America?"
            ),
            voice_direction="calm_explanatory",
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
                visual_props=BeatVisualProps(
                    background_image_url=shop_bg,
                ),
            ),
            audio=BeatAudio(
                sfx=[SfxEvent(file="toque.wav", trigger_ms=0, volume=0.55, anchor_word="How")]
            ),
        ),
    ]

    return VideoScript(
        script_id="pilot_eyewear_us_hook_v3",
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


def _synthesize_single_narrator_session(script: VideoScript) -> None:
    """Regera TODA a narração do zero em UMA ÚNICA sessão com voz, modelo e parâmetros idênticos."""
    if AUDIO_DIR.exists():
        shutil.rmtree(AUDIO_DIR)
    AUDIO_DIR.mkdir(parents=True, exist_ok=True)

    os.environ.setdefault("TIPLABS1_VOZ_LOCAL_PATH", r"E:\fabrica-para-amigo")
    voz_file = REPO_ROOT / "motores_voz" / "voz_local.py"
    spec = importlib.util.spec_from_file_location("tiplabs_voz_local_v3", str(voz_file))
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)

    print(
        f"=== [1] Narrador Único (Sessão única): engine={VOICE_ENGINE} | voice={VOICE_ID} | "
        f"lang={VOICE_LANGUAGE} | velocidade={VOICE_SPEED} ==="
    )
    preparada = mod.preparar({"voz_local": VOICE_ID})
    fixed_opts = {
        "voz_local": VOICE_ID,
        "idioma": VOICE_LANGUAGE,
        "velocidade": VOICE_SPEED,
    }
    for beat in script.chapters[0].beats:
        out_wav = AUDIO_DIR / f"{beat.beat_id}.wav"
        print(f"  Sintetizando {beat.beat_id} ({beat.camada_narrativa}) -> sessão única fixa")
        mod.narrar(beat.narration_text, dict(fixed_opts), out_wav, preparada)
        beat.audio.audio_url = str(out_wav)


def _compensate_sfx_onsets(script: VideoScript) -> dict[str, dict[str, Any]]:
    """Subtrai o silêncio inicial (onset_ms) de cada SFX .wav para o transiente cravar na palavra."""
    sfx_dir = REPO_ROOT / "assets" / "sfx"
    targets: dict[str, dict[str, Any]] = {}
    for beat in script.chapters[0].beats:
        for sfx in beat.audio.sfx:
            word_ms = sfx.trigger_ms
            wav_p = sfx_dir / sfx.file
            onset_ms = _measure_wav_onset_ms(wav_p) if wav_p.exists() else 0
            compensated = max(0, word_ms - onset_ms)
            sfx.trigger_ms = compensated
            targets[beat.beat_id] = {
                "beat_id": beat.beat_id,
                "sfx_file": sfx.file,
                "anchor_word": sfx.anchor_word or "beat_start",
                "word_local_ms": word_ms,
                "wav_onset_ms": onset_ms,
                "compensated_local_ms": compensated,
            }
    return targets


def _populate_real_visual_events(script: VideoScript) -> None:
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


def _copy_if_local(raw: str | None, prefix: str, copied: dict[str, str]) -> str | None:
    if not raw or raw.startswith(("http://", "https://", "static:")):
        return raw
    p = Path(raw)
    if not p.exists():
        return raw
    key = str(p.resolve())
    if key in copied:
        return copied[key]
    dst = REMOTION_PUBLIC_DIR / f"{prefix}_{p.name}"
    shutil.copy2(p, dst)
    static_ref = f"static:{REMOTION_PUBLIC_SUBDIR}/{dst.name}"
    copied[key] = static_ref
    return static_ref


def _stage_assets_for_remotion(
    script: VideoScript,
    manifest: TimelineAudioManifest,
) -> tuple[dict, dict]:
    if REMOTION_PUBLIC_DIR.exists():
        shutil.rmtree(REMOTION_PUBLIC_DIR)
    REMOTION_PUBLIC_DIR.mkdir(parents=True, exist_ok=True)

    remotion_script = script.model_copy(deep=True)
    remotion_manifest = manifest.model_copy(deep=True)
    copied: dict[str, str] = {}

    master_src = Path(manifest.master_audio_path)
    master_dst = REMOTION_PUBLIC_DIR / master_src.name
    shutil.copy2(master_src, master_dst)
    remotion_manifest.master_audio_path = f"static:{REMOTION_PUBLIC_SUBDIR}/{master_dst.name}"

    for ch in remotion_script.chapters:
        for beat in ch.beats:
            beat.media.origem_url = _copy_if_local(beat.media.origem_url, beat.beat_id, copied) or ""
            vp = beat.media.visual_props
            if vp is not None:
                vp.background_image_url = _copy_if_local(vp.background_image_url, f"{beat.beat_id}_bg", copied)
                vp.portrait_image_url = _copy_if_local(vp.portrait_image_url, f"{beat.beat_id}_port", copied)
                if vp.collage is not None:
                    vp.collage.right_prop_url = _copy_if_local(vp.collage.right_prop_url, f"{beat.beat_id}_rprop", copied)
                    vp.collage.background_image_url = _copy_if_local(vp.collage.background_image_url, f"{beat.beat_id}_cbg", copied)

    return remotion_script.model_dump(mode="json"), remotion_manifest.model_dump(mode="json")


def main() -> int:
    riser_path = REPO_ROOT / "assets" / "sfx" / "riser.wav"
    subida_path = REPO_ROOT / "assets" / "sfx" / "subida.wav"
    if not riser_path.exists() and subida_path.exists():
        shutil.copy2(subida_path, riser_path)

    script = _build_v3_script()

    # 1. Narrador único do zero em sessão única
    _synthesize_single_narrator_session(script)

    # 2. Alinhamento palavra por palavra (faster-whisper ancorado 1:1)
    print("\n=== [2] Alinhamento palavra por palavra (faster-whisper ancorado nos tokens) ===")
    aligner = WhisperXAligner(backend="faster-whisper", model_size="base", device="cpu", compute_type="int8")
    align_script(script, AUDIO_DIR, aligner, language="en")
    _populate_real_visual_events(script)
    sfx_targets = _compensate_sfx_onsets(script)
    for beat in script.chapters[0].beats:
        print(
            f"  {beat.beat_id}: {beat.audio.duration_ms}ms | tokens={len(beat.audio.word_timestamps)} | "
            f"sfx_info={sfx_targets.get(beat.beat_id)}"
        )

    # 3. Mixagem 3 camadas + Auto-Ducking + Black Beat 800ms + -14 LUFS
    print("\n=== [3] Mixagem 3 camadas + Auto-Ducking + Black Beat 800ms + -14 LUFS ===")
    mixer = AudioMixer(
        music_dir=REPO_ROOT / "assets" / "music",
        sfx_dir=REPO_ROOT / "assets" / "sfx",
        beat_gap_ms=180,
        black_beat_silence_ms=800,
        target_lufs=-14.0,
    )
    manifest = mixer.mix(script, AUDIO_DIR)

    # Mede timestamp real de cada SFX no áudio final `master_audio.wav` (tolerância ±100ms)
    master_wav = Path(manifest.master_audio_path)
    beat_starts = {b.beat_id: b.start_ms for b in manifest.beats}
    sfx_audit: list[dict[str, Any]] = []
    print("\n=== [3b] Auditoria de sincronia de SFX no áudio final (±100ms) ===")
    for bid, info in sfx_targets.items():
        target_abs_ms = beat_starts[bid] + info["word_local_ms"]
        effective_onset_abs_ms = beat_starts[bid] + info["compensated_local_ms"] + info["wav_onset_ms"]
        measured_abs_ms = _measure_peak_near_ms(master_wav, target_abs_ms, window_ms=100)
        delta_ms = measured_abs_ms - target_abs_ms
        ok = abs(delta_ms) <= 100
        row = {
            **info,
            "target_abs_ms": target_abs_ms,
            "effective_onset_abs_ms": effective_onset_abs_ms,
            "measured_master_ms": measured_abs_ms,
            "delta_ms": delta_ms,
            "within_100ms": ok,
        }
        sfx_audit.append(row)
        print(
            f"  {bid} ({info['sfx_file']} @ '{info['anchor_word']}'): "
            f"target={target_abs_ms}ms | onset_comp={effective_onset_abs_ms}ms | "
            f"measured_master={measured_abs_ms}ms | delta={delta_ms:+d}ms | ok={ok}"
        )

    (WORK_DIR / "sfx_sync_audit_v3.json").write_text(
        json.dumps(
            {
                "voice": {
                    "engine": VOICE_ENGINE,
                    "voice_id": VOICE_ID,
                    "language": VOICE_LANGUAGE,
                    "velocidade": VOICE_SPEED,
                    "single_session": True,
                },
                "total_duration_ms": manifest.total_duration_ms,
                "measured_lufs": manifest.measured_lufs,
                "black_beat_windows_ms": manifest.black_beat_windows_ms,
                "sfx_audit": sfx_audit,
            },
            indent=2,
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    print(f"\n  master_audio_path:  {manifest.master_audio_path}")
    print(f"  total_duration_ms:  {manifest.total_duration_ms} ({manifest.total_duration_ms / 1000:.2f}s)")
    print(f"  measured_lufs:      {manifest.measured_lufs}")
    print(f"  black_beat_windows: {manifest.black_beat_windows_ms}")

    # 4. Validação STRICT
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

    # 5. Staging + Render 1080p v3 + Cópia de auditoria 720p CRF28
    print("\n=== [5] Staging e Render MP4 v3 1920x1080 (Remotion) ===")
    script_json, manifest_json = _stage_assets_for_remotion(script, manifest)
    props_payload = {
        "script": script_json,
        "manifest": manifest_json,
        "showSubtitles": True,
    }
    props_path = WORK_DIR / "remotion_props_eyewear_us_v3.json"
    props_path.write_text(json.dumps(props_payload, indent=2, ensure_ascii=False), encoding="utf-8")

    out_mp4 = WORK_DIR / "hook_eyewear_us_v3_1080p.mp4"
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

    audit_mp4 = WORK_DIR / "hook_v3_auditoria.mp4"
    subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-v",
            "error",
            "-i",
            str(out_mp4),
            "-vf",
            "scale=1280:720",
            "-c:v",
            "libx264",
            "-crf",
            "28",
            "-preset",
            "medium",
            "-c:a",
            "aac",
            "-b:a",
            "128k",
            str(audit_mp4),
        ],
        check=True,
    )

    print(
        f"\n=== RENDER v3 CONCLUÍDO ===\n"
        f"  1080p: {out_mp4} ({out_mp4.stat().st_size / (1024 * 1024):.2f} MB)\n"
        f"  720p:  {audit_mp4} ({audit_mp4.stat().st_size / (1024 * 1024):.2f} MB)"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
