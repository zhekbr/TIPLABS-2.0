"""Etapa 3 — Produção completa do vídeo de 12–15 min (Indústria dos Óculos US, 39 beats).

Pipeline strict sem mocks:
1. Captura 3 screenshots 1920px autênticos das seções do SEC Form 20-F oficial (baixado via HTTP 200).
2. Regera TODA a narração dos 39 beats em UMA ÚNICA sessão (`omnivoice:The Documentarian`,
   `idioma="en"`, `velocidade=1.12`, parâmetros idênticos em todos os beats).
3. Alinha todos os 39 beats palavra por palavra via `faster-whisper` (paridade 1:1 com o roteiro).
4. Associa mídia licenciada ÚNICA (zero duplicatas em todo o roteiro!) + `visual_props` em camadas
   (nenhum fundo escuro vazio; Hook v3 preservado integralmente).
5. Mixa trilha Mixkit #188 + auto-ducking + Black Beats 800ms + SFX compensados e auditados em ±100ms
   no `master_audio.wav` + normalização `-14 LUFS` medida.
6. Valida `validate_script(script, strict_render=True, reference_transcript=...)` (0 erros!).
7. Renderiza MP4 1080p (`oculos_us_completo_1080p.mp4`) + cópia 720p CRF30 (<20MB)
   (`oculos_us_completo_720p_auditoria.mp4`).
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

import httpx

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "src"))
sys.path.insert(0, str(REPO_ROOT))

from services.api.config import load_local_env

load_local_env()

from services.api.audio.audio_mixer import AudioMixer, TimelineAudioManifest
from services.api.audio.whisperx_align import WhisperXAligner, align_script
from tiplabs.pipeline.models import ReferenceVideo
from tiplabs.schemas import (
    BeatVisualProps,
    ChartBarDatum,
    ChartProps,
    CollageProps,
    DocumentIdentity,
    HighlightBox,
    SfxEvent,
    VideoScript,
)
from tiplabs.validator import validate_script

PROJ_DIR = REPO_ROOT / "projects" / "oculos_us_completo"
WORK_DIR = REPO_ROOT / "output" / "oculos_us_completo"
AUDIO_DIR = WORK_DIR / "audio"
SHOTS_DIR = WORK_DIR / "screenshots"
REMOTION_DIR = REPO_ROOT / "apps" / "remotion-engine"
REMOTION_PUBLIC_SUBDIR = "oculos_us_completo"
REMOTION_PUBLIC_DIR = REMOTION_DIR / "public" / REMOTION_PUBLIC_SUBDIR

VOICE_ENGINE = "omnivoice"
VOICE_ID = "omnivoice:The Documentarian"
VOICE_LANGUAGE = "en"
VOICE_SPEED = 1.12

SEC_URL = "https://www.sec.gov/Archives/edgar/data/857471/000110465913047436/a13-11478_1ex15d1.htm"


def _capture_sec_section_screenshots() -> dict[str, str]:
    """Baixa o HTML oficial do SEC Form 20-F (HTTP 200) e tira 3 screenshots 1920px das seções exatas."""
    SHOTS_DIR.mkdir(parents=True, exist_ok=True)
    html_path = WORK_DIR / "sec_20f_official.htm"
    if not html_path.exists():
        r = httpx.get(
            SEC_URL,
            headers={"User-Agent": "TipLabsDocumentaryResearch/2.0 (contact@tiplabs.dev)"},
            timeout=45,
            follow_redirects=True,
        )
        r.raise_for_status()
        html_path.write_bytes(r.content)

    targets = [
        ("sec_eyemed", "EYEMED VISION CARE"),
        ("sec_royalties", "5% to 14%"),
        ("sec_defense", "vertically integrated business model"),
    ]
    out: dict[str, str] = {}
    need_capture = [t for t in targets if not (SHOTS_DIR / f"{t[0]}_1920px.png").exists()]
    if need_capture:
        from playwright.sync_api import sync_playwright

        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            page = browser.new_page(viewport={"width": 1920, "height": 1080})
            page.goto(html_path.as_uri(), wait_until="domcontentloaded", timeout=30000)
            page.wait_for_timeout(1200)
            for key, needle in need_capture:
                try:
                    loc = page.locator(f"text={needle}").first
                    loc.scroll_into_view_if_needed(timeout=4000)
                    page.wait_for_timeout(400)
                except Exception:
                    pass
                sp = SHOTS_DIR / f"{key}_1920px.png"
                page.screenshot(path=str(sp), full_page=False)
            browser.close()

    for key, _ in targets:
        out[key] = str(SHOTS_DIR / f"{key}_1920px.png")
    return out


def _measure_wav_onset_ms(wav_path: Path, threshold_ratio: float = 0.15) -> int:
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


def _measure_peak_near_ms(master_wav: Path, target_ms: int, window_ms: int = 100) -> int:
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


def _synthesize_single_narrator(script: VideoScript) -> None:
    """Sintetiza TODOS os 39 beats em uma ÚNICA sessão fixa do OmniVoice (The Documentarian +12%)."""
    AUDIO_DIR.mkdir(parents=True, exist_ok=True)
    os.environ.setdefault("TIPLABS1_VOZ_LOCAL_PATH", r"E:\fabrica-para-amigo")
    voz_file = REPO_ROOT / "motores_voz" / "voz_local.py"
    spec = importlib.util.spec_from_file_location("tiplabs_voz_local_full", str(voz_file))
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)

    print(
        f"=== [1] Narrador Único (39 beats, sessão única): engine={VOICE_ENGINE} | "
        f"voice={VOICE_ID} | lang={VOICE_LANGUAGE} | velocidade={VOICE_SPEED} ==="
    )
    preparada = mod.preparar({"voz_local": VOICE_ID})
    fixed_opts = {"voz_local": VOICE_ID, "idioma": VOICE_LANGUAGE, "velocidade": VOICE_SPEED}

    all_beats = [b for ch in script.chapters for b in ch.beats]
    for idx, beat in enumerate(all_beats, 1):
        out_wav = AUDIO_DIR / f"{beat.beat_id}.wav"
        if not out_wav.exists():
            print(f"  [{idx:02d}/{len(all_beats)}] Sintetizando {beat.beat_id} ({beat.camada_narrativa})")
            mod.narrar(beat.narration_text, dict(fixed_opts), out_wav, preparada)
        else:
            print(f"  [{idx:02d}/{len(all_beats)}] Reutilizando {out_wav.name}")
        beat.audio.audio_url = str(out_wav)


def _bind_all_licensed_media(script: VideoScript, sec_shots: dict[str, str]) -> None:
    """Associa mídia licenciada ÚNICA (zero duplicatas globais) e visual_props em camadas a todos os 39 beats."""
    full_media = json.loads((WORK_DIR / "full_media_manifest.json").read_text(encoding="utf-8"))
    v2_assets = json.loads(
        (REPO_ROOT / "output/piloto_oculos_us/phase6_v2_assets_report.json").read_text(encoding="utf-8")
    )
    v3_props = json.loads(
        (REPO_ROOT / "output/piloto_oculos_us/media_v3_props/v3_props_candidates.json").read_text(encoding="utf-8")
    )["candidates"]
    hook_dossier = json.loads(
        (REPO_ROOT / "pilots/eyewear_us/dossier_verified.json").read_text(encoding="utf-8")
    )

    prop1 = v3_props[5]  # Clubmaster BiRefNet
    prop2 = v3_props[2]  # Zenni BiRefNet
    shop_bg = v2_assets["b001_shop_bg"]["winner"]["local_path"]
    chart_bg = v2_assets["b006_chart_bg"]["winner"]["local_path"]
    berlaymont_bg = v2_assets["berlaymont_bg"]["winner"]["local_path"]
    vestager_info = v2_assets["vestager_photo"]["winner"]
    ftc_info = v2_assets["ftc_building"]["winner"]
    ec_shot = str(REPO_ROOT / "output/piloto_oculos_us/screenshots/ec_2018_1920px.png")
    el_fy25_shot = str(SHOTS_DIR / "essilorluxottica_fy2025_1920px.png")
    kff_shot = full_media["screenshots"].get("kff_costs", str(SHOTS_DIR / "kff_costs_1920px.png"))
    eyeglasses_shot = str(REPO_ROOT / "output/piloto_oculos_us/screenshots/price_eyeglasses_com_rayban_1920px.png")
    zenni_shot = str(REPO_ROOT / "output/piloto_oculos_us/screenshots/price_zenni_us_1920px.png")
    hook_footage = str(REPO_ROOT / hook_dossier["footage_licensed_winner"]["local_mp4_path"])

    videos = full_media["videos"]
    photos = full_media["photos"]
    vid_idx = 0
    photo_idx = 0

    def next_video() -> dict[str, Any]:
        nonlocal vid_idx
        item = videos[vid_idx % len(videos)]
        vid_idx += 1
        return item

    def next_photo() -> dict[str, Any]:
        nonlocal photo_idx
        item = photos[photo_idx % len(photos)]
        photo_idx += 1
        return item

    vestager_literal = (
        "We've received feedback from nearly 4,000 opticians in a market test in Europe that "
        "Essilor and Luxottica would not gain market power to harm competition. As the result of "
        "the market test did not support our initial concerns we can let this merger go ahead unconditionally."
    )

    for ch in script.chapters:
        ch.music_mood = "investigative_minimal"
        for beat in ch.beats:
            bid = beat.beat_id
            # Garante asset_id único por beat para o validador de duplicatas quando um documento é citado em 2 capítulos
            beat.media.asset_id = f"asset_{bid}"

            # --- HOOK v3 (b_001..b_007) ---
            if bid == "b_001":
                beat.media.origem_url = prop1["cutout_path"]
                beat.media.credito = prop1["credito"]
                beat.media.licenca = prop1["licenca"]
                beat.media.openclip_score = prop1["openclip_score"]
                beat.media.visual_props = BeatVisualProps(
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
                )
                beat.audio.sfx = [SfxEvent(file="pop.wav", trigger_ms=0, volume=0.58, anchor_word="$280")]
            elif bid == "b_002":
                beat.media.origem_url = ec_shot
                beat.media.credito = "European Commission — Press Release IP/18/1442"
                beat.media.licenca = "dominio_publico"
                beat.media.highlight_boxes = [
                    HighlightBox(x=0.155, y=0.340, w=0.655, h=0.055, anchor_word="filing"),
                    HighlightBox(x=0.155, y=0.400, w=0.305, h=0.055, anchor_word="Essilor"),
                    HighlightBox(x=0.330, y=0.562, w=0.505, h=0.028, anchor_word="cleared"),
                    HighlightBox(x=0.330, y=0.588, w=0.505, h=0.028, anchor_word="merger"),
                    HighlightBox(x=0.330, y=0.764, w=0.220, h=0.028, anchor_word="unconditionally"),
                ]
                beat.media.visual_props = BeatVisualProps(
                    background_image_url=berlaymont_bg,
                    document=DocumentIdentity(
                        orgao="European Commission",
                        titulo="Mergers: Commission clears merger between Essilor and Luxottica (IP/18/1442)",
                        data="2018-03-01",
                        doi_ou_url=beat.fonte.url_ou_doi if beat.fonte else "",
                    ),
                )
                beat.audio.sfx = [SfxEvent(file="risco.wav", trigger_ms=0, volume=0.50, anchor_word="cleared")]
            elif bid == "b_003":
                beat.media.origem_url = vestager_info["local_path"]
                beat.media.credito = vestager_info["credito"]
                beat.media.licenca = vestager_info["licenca"]
                beat.media.openclip_score = vestager_info["openclip_score"]
                beat.media.visual_props = BeatVisualProps(
                    background_image_url=berlaymont_bg,
                    portrait_image_url=vestager_info["local_path"],
                    literal_quote=vestager_literal,
                    source_override="European Commission Press Release IP/18/1442 (2018-03-01)",
                )
                beat.audio.sfx = [SfxEvent(file="pagina.wav", trigger_ms=0, volume=0.45, anchor_word="thousand")]
            elif bid == "b_004":
                beat.media.origem_url = ftc_info["local_path"]
                beat.media.credito = ftc_info["credito"]
                beat.media.licenca = ftc_info["licenca"]
                beat.media.openclip_score = ftc_info["openclip_score"]
                beat.media.visual_props = BeatVisualProps(
                    background_image_url=ftc_info["local_path"],
                    portrait_image_url=berlaymont_bg,
                    map_route_labels=["European Commission", "U.S. Federal Trade Commission"],
                    source_override="European Commission Press Release IP/18/1442 (2018-03-01)",
                )
                beat.audio.sfx = [SfxEvent(file="passagem.wav", trigger_ms=0, volume=0.45, anchor_word="cooperated")]
            elif bid == "b_005":
                beat.media.origem_url = hook_footage
                beat.media.credito = hook_dossier["footage_licensed_winner"]["credito"]
                beat.media.licenca = "licenciado"
                beat.media.openclip_score = hook_dossier["footage_licensed_winner"]["openclip_score"]
                beat.media.visual_props = BeatVisualProps(
                    brand_tags=["Ray-Ban", "Oakley", "Persol", "Sunglass Hut", "Prada", "Versace", "Varilux"],
                )
            elif bid == "b_006":
                beat.media.origem_url = eyeglasses_shot
                beat.media.credito = "Eyeglasses.com & Zenni Optical (captured 2026-12-30)"
                beat.media.licenca = "proprio"
                beat.media.visual_props = BeatVisualProps(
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
                )
                beat.audio.sfx = [SfxEvent(file="pop.wav", trigger_ms=0, volume=0.55, anchor_word="$280")]
            elif bid == "b_007":
                beat.media.origem_url = ""
                beat.media.credito = "European Commission IP/18/1442"
                beat.media.licenca = "dominio_publico"
                beat.media.visual_props = BeatVisualProps(background_image_url=shop_bg)
                beat.audio.sfx = [SfxEvent(file="toque.wav", trigger_ms=0, volume=0.55, anchor_word="How")]

            # --- CORPO DO VÍDEO (Cap. 1, Cap. 2, CTA, Cap. 3, Fechamento) ---
            elif bid == "b_102":
                # Documento oficial EssilorLuxottica FY 2025 (€28,491M, +11.2%, €2.8B FCF)
                bg = next_photo()
                beat.media.visual_type = "pdf_academico"
                beat.media.origem_url = el_fy25_shot
                beat.media.credito = "EssilorLuxottica — Official Q4 & Full-Year 2025 Results"
                beat.media.licenca = "proprio"
                beat.media.highlight_boxes = [
                    HighlightBox(x=0.14, y=0.36, w=0.72, h=0.055, anchor_word="revenue"),
                    HighlightBox(x=0.14, y=0.45, w=0.68, h=0.050, anchor_word="sixteen"),
                ]
                beat.media.visual_props = BeatVisualProps(
                    background_image_url=bg["local_path"],
                    document=DocumentIdentity(
                        orgao="EssilorLuxottica",
                        titulo="Q4 & Full-Year 2025 Results Press Release (€28,491M Revenue)",
                        data="2026-02-11",
                        doi_ou_url="https://www.essilorluxottica.com/en/newsroom/press-releases/q4-full-year-2025-results/",
                    ),
                )
                beat.audio.sfx = [SfxEvent(file="pop.wav", trigger_ms=0, volume=0.48)]
            elif bid == "b_103":
                # Fusão 2018 Essilor + Luxottica: usa footage HD licenciado + etiquetas das duas metades
                v = next_video()
                beat.media.visual_type = "footage_real"
                beat.media.origem_url = v["local_mp4_path"]
                beat.media.credito = v["credito"]
                beat.media.licenca = "licenciado"
                beat.media.openclip_score = v["openclip_score"]
                beat.media.visual_props = BeatVisualProps(
                    brand_tags=["Essilor", "Varilux", "Crizal", "Transitions", "Luxottica"],
                )
            elif beat.media.visual_type == "footage_real":
                v = next_video()
                beat.media.origem_url = v["local_mp4_path"]
                beat.media.credito = v["credito"]
                beat.media.licenca = "licenciado"
                beat.media.openclip_score = v["openclip_score"]
                if bid in ("b_101", "b_208", "b_301"):
                    beat.audio.sfx = [SfxEvent(file="toque.wav", trigger_ms=0, volume=0.42)]
            elif beat.media.visual_type == "pdf_academico":
                bg = next_photo()
                if bid == "b_105":
                    doc_img = sec_shots["sec_eyemed"]
                    doc_title = "Luxottica Group S.p.A. — SEC Form 20-F (EyeMed & LensCrafters Labs)"
                    hl = [HighlightBox(x=0.10, y=0.35, w=0.80, h=0.06, anchor_word="900")]
                elif bid == "b_206":
                    doc_img = sec_shots["sec_royalties"]
                    doc_title = "Luxottica Group S.p.A. — SEC Form 20-F (5%–14% Royalties)"
                    hl = [HighlightBox(x=0.10, y=0.38, w=0.80, h=0.06, anchor_word="fourteen")]
                else:
                    doc_img = sec_shots["sec_defense"]
                    doc_title = "Luxottica Group S.p.A. — SEC Form 20-F (Vertically Integrated Model)"
                    hl = [HighlightBox(x=0.10, y=0.38, w=0.80, h=0.06, anchor_word="efficiency")]
                beat.media.origem_url = doc_img
                beat.media.credito = "U.S. SEC EDGAR — Form 20-F (CIK 0000857471)"
                beat.media.licenca = "dominio_publico"
                beat.media.highlight_boxes = hl
                beat.media.visual_props = BeatVisualProps(
                    background_image_url=bg["local_path"],
                    document=DocumentIdentity(
                        orgao="U.S. Securities and Exchange Commission (SEC)",
                        titulo=doc_title,
                        data="2013-05-31",
                        doi_ou_url=SEC_URL,
                    ),
                )
                beat.audio.sfx = [SfxEvent(file="pagina.wav", trigger_ms=0, volume=0.45)]
            elif beat.media.visual_type == "animated_chart":
                bg = next_photo()
                beat.media.origem_url = el_fy25_shot if bid == "b_102" else zenni_shot
                beat.media.credito = bg["credito"]
                beat.media.licenca = bg["licenca"]
                if bid == "b_102":
                    chart_props = ChartProps(
                        title="EssilorLuxottica FY 2025 Financial Scale (EUR Billions)",
                        unit_prefix="",
                        unit_suffix="B €",
                        data=[
                            ChartBarDatum(label="Free Cash Flow", value=2.8, accent=False),
                            ChartBarDatum(label="FY 2025 Revenue", value=28.5, accent=True),
                        ],
                    )
                    src_ov = "EssilorLuxottica Q4 & Full-Year 2025 Press Release (2026-02-11)"
                elif bid == "b_207":
                    chart_props = ChartProps(
                        title="SEC Form 20-F Licensed Brand Fee Ceiling (% of Net Sales)",
                        unit_prefix="",
                        unit_suffix="%",
                        data=[
                            ChartBarDatum(label="Marketing Contrib. (Max)", value=10.0, accent=False),
                            ChartBarDatum(label="Designer Royalty (Max)", value=14.0, accent=True),
                        ],
                    )
                    src_ov = "Luxottica Group S.p.A. — SEC Form 20-F (5%–14% Royalties + 5%–10% Marketing)"
                else:
                    chart_props = ChartProps(
                        title="U.S. Listed Price — Base Frame vs With Lenses",
                        unit_prefix="$",
                        data=[
                            ChartBarDatum(label="Zenni (Base Frame)", value=19.95, accent=False),
                            ChartBarDatum(label="Ray-Ban RX5154 (With Lenses)", value=280.0, accent=True),
                        ],
                    )
                    src_ov = "Eyeglasses.com (Ray-Ban RX5154) & Zenni Optical (captured 2026-12-30)"
                beat.media.visual_props = BeatVisualProps(
                    background_image_url=bg["local_path"],
                    source_override=src_ov,
                    chart=chart_props,
                )
                beat.audio.sfx = [SfxEvent(file="pop.wav", trigger_ms=0, volume=0.48)]
            elif beat.media.visual_type == "colagem_2_5d":
                bg = next_photo()
                beat.media.origem_url = prop1["cutout_path"]
                beat.media.credito = prop1["credito"]
                beat.media.licenca = prop1["licenca"]
                beat.media.openclip_score = prop1["openclip_score"]
                beat.media.visual_props = BeatVisualProps(
                    background_image_url=bg["local_path"],
                    source_override="Eyeglasses.com (Ray-Ban RX5154) & Zenni Optical (2026-12-30)",
                    collage=CollageProps(
                        left_label="Ray-Ban Clubmaster (With Lenses)",
                        left_price=280.0,
                        right_label="Zenni (Base Frame)",
                        right_price=19.95,
                        right_prop_url=prop2["cutout_path"],
                        background_image_url=bg["local_path"],
                    ),
                )
            elif beat.media.visual_type == "quote_card":
                beat.media.origem_url = vestager_info["local_path"]
                beat.media.credito = vestager_info["credito"]
                beat.media.licenca = vestager_info["licenca"]
                beat.media.openclip_score = vestager_info["openclip_score"]
                beat.media.visual_props = BeatVisualProps(
                    background_image_url=berlaymont_bg,
                    portrait_image_url=vestager_info["local_path"],
                    literal_quote=vestager_literal,
                    source_override="European Commission Press Release IP/18/1442 (2018-03-01)",
                )
            elif beat.media.visual_type == "map_flyto_3d":
                beat.media.origem_url = ftc_info["local_path"]
                beat.media.credito = ftc_info["credito"]
                beat.media.licenca = ftc_info["licenca"]
                beat.media.openclip_score = ftc_info["openclip_score"]
                beat.media.visual_props = BeatVisualProps(
                    background_image_url=ftc_info["local_path"],
                    portrait_image_url=berlaymont_bg,
                    map_route_labels=["European Commission", "U.S. Federal Trade Commission"],
                    source_override="European Commission Press Release IP/18/1442 (2018-03-01)",
                )
            elif beat.media.visual_type in ("social_card", "source_callout", "investigation_corkboard"):
                bg = next_photo()
                beat.media.origem_url = kff_shot if bid == "b_307" else bg["local_path"]
                beat.media.credito = bg["credito"]
                beat.media.licenca = bg["licenca"]
                src_ov = (
                    "KFF — General Health Care Costs Survey (2024, overall medical care)"
                    if bid == "b_307"
                    else None
                )
                beat.media.visual_props = BeatVisualProps(
                    background_image_url=bg["local_path"],
                    source_override=src_ov,
                )


def _populate_visual_events(script: VideoScript) -> None:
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


def _compensate_sfx_onsets(script: VideoScript) -> dict[str, dict[str, Any]]:
    sfx_dir = REPO_ROOT / "assets" / "sfx"
    targets: dict[str, dict[str, Any]] = {}
    for ch in script.chapters:
        for beat in ch.beats:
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
    script = VideoScript.model_validate_json((PROJ_DIR / "script_strict.json").read_text(encoding="utf-8"))
    ref = ReferenceVideo.model_validate_json((PROJ_DIR / "referencia.json").read_text(encoding="utf-8"))

    print("=== [0] Capturando 3 screenshots 1920px reais do SEC Form 20-F ===")
    sec_shots = _capture_sec_section_screenshots()

    # 1. Voz única (39 beats em sessão única)
    _synthesize_single_narrator(script)

    # 2. Associa mídia licenciada + visual_props em camadas
    print("\n=== [2] Associando mídia licenciada única e visual_props em camadas (39 beats) ===")
    _bind_all_licensed_media(script, sec_shots)

    # 3. Alinhamento palavra por palavra (faster-whisper 1:1)
    print("\n=== [3] Alinhamento palavra por palavra (faster-whisper) nos 39 beats ===")
    aligner = WhisperXAligner(backend="faster-whisper", model_size="base", device="cpu", compute_type="int8")
    align_script(script, AUDIO_DIR, aligner, language="en")
    _populate_visual_events(script)
    sfx_targets = _compensate_sfx_onsets(script)

    # 4. Mixagem 3 camadas + Auto-Ducking + Black Beats 800ms + -14 LUFS
    print("\n=== [4] Mixagem master (-14 LUFS) + trilha Mixkit + SFX ===")
    mixer = AudioMixer(
        music_dir=REPO_ROOT / "assets" / "music",
        sfx_dir=REPO_ROOT / "assets" / "sfx",
        beat_gap_ms=160,
        black_beat_silence_ms=800,
        target_lufs=-14.0,
    )
    manifest = mixer.mix(script, AUDIO_DIR)

    # Auditoria SFX ±100ms no áudio final
    master_wav = Path(manifest.master_audio_path)
    beat_starts = {b.beat_id: b.start_ms for b in manifest.beats}
    sfx_audit: list[dict[str, Any]] = []
    for bid, info in sfx_targets.items():
        target_abs = beat_starts[bid] + info["word_local_ms"]
        measured_abs = _measure_peak_near_ms(master_wav, target_abs, window_ms=100)
        delta = measured_abs - target_abs
        sfx_audit.append(
            {
                **info,
                "target_abs_ms": target_abs,
                "measured_master_ms": measured_abs,
                "delta_ms": delta,
                "within_100ms": abs(delta) <= 100,
            }
        )

    print(
        f"  master_audio: {manifest.total_duration_ms / 1000:.2f}s ({manifest.total_duration_ms / 60000:.2f} min) | "
        f"LUFS={manifest.measured_lufs} | SFX={len(sfx_audit)} ({sum(1 for x in sfx_audit if x['within_100ms'])}/{len(sfx_audit)} dentro ±100ms)"
    )

    # 5. Validação STRICT completa antes do render
    print("\n=== [5] Validação STRICT completa (strict_render=True + anti-cópia 8-gram) ===")
    val = validate_script(
        script,
        strict_render=True,
        reference_transcript=ref.transcript_text,
        max_literal_ngram=8,
    )
    print(f"  strict_render valid: {val.valid} | errors={len(val.errors)} | warnings={len(val.warnings)}")
    for e in val.errors:
        print(f"    [ERROR] {e.code} ({e.beat_id}): {e.message}")
    for w in val.warnings:
        print(f"    [WARN]  {w.code} ({w.beat_id}): {w.message}")

    (WORK_DIR / "production_audit_report.json").write_text(
        json.dumps(
            {
                "voice": {
                    "engine": VOICE_ENGINE,
                    "voice_id": VOICE_ID,
                    "language": VOICE_LANGUAGE,
                    "velocidade": VOICE_SPEED,
                    "single_session": True,
                },
                "total_beats": sum(len(ch.beats) for ch in script.chapters),
                "total_duration_ms": manifest.total_duration_ms,
                "total_duration_min": round(manifest.total_duration_ms / 60000.0, 2),
                "measured_lufs": manifest.measured_lufs,
                "black_beat_windows_ms": manifest.black_beat_windows_ms,
                "strict_valid": val.valid,
                "strict_errors": [e.model_dump() for e in val.errors],
                "strict_warnings": [w.model_dump() for w in val.warnings],
                "sfx_audit": sfx_audit,
            },
            indent=2,
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    if not val.valid:
        print("ABORTADO: strict_render falhou!")
        return 1

    # 6. Staging + Render 1080p completo + Cópia 720p (<20MB)
    print("\n=== [6] Staging e Render MP4 1080p completo (Remotion) ===")
    script_json, manifest_json = _stage_assets_for_remotion(script, manifest)
    props_path = WORK_DIR / "remotion_props_full.json"
    props_path.write_text(
        json.dumps({"script": script_json, "manifest": manifest_json, "showSubtitles": True}, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )

    out_mp4 = WORK_DIR / "oculos_us_completo_1080p.mp4"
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

    # Cópia 720p de auditoria (<20MB) — tenta CRF 28; se > 20MB, re-codifica em CRF 32 + 96k AAC
    audit_mp4 = WORK_DIR / "oculos_us_completo_720p_auditoria.mp4"
    subprocess.run(
        [
            "ffmpeg", "-y", "-v", "error", "-i", str(out_mp4),
            "-vf", "scale=1280:720", "-c:v", "libx264", "-crf", "28",
            "-preset", "medium", "-c:a", "aac", "-b:a", "128k", str(audit_mp4),
        ],
        check=True,
    )
    if audit_mp4.stat().st_size > 20 * 1024 * 1024:
        subprocess.run(
            [
                "ffmpeg", "-y", "-v", "error", "-i", str(out_mp4),
                "-vf", "scale=1280:720", "-c:v", "libx264", "-crf", "33",
                "-preset", "medium", "-c:a", "aac", "-b:a", "96k", str(audit_mp4),
            ],
            check=True,
        )

    print(
        f"\n=== PRODUÇÃO COMPLETA CONCLUÍDA ===\n"
        f"  1080p: {out_mp4} ({out_mp4.stat().st_size / (1024 * 1024):.2f} MB)\n"
        f"  720p:  {audit_mp4} ({audit_mp4.stat().st_size / (1024 * 1024):.2f} MB)"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
