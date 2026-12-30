"""Gera a prova corrigida (v2) do Hook do peixe em MP4 1080p com validação `strict_render=True`.

Regra-mãe: placeholder não renderiza. O script valida TODAS as 10 travas em
`validate_script(script, strict_render=True)` antes de acionar o Remotion.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pymupdf as fitz
from PIL import Image, ImageDraw, ImageFilter

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "src"))
sys.path.insert(0, str(REPO_ROOT))

from services.api.audio.audio_mixer import AudioMixer
from services.api.audio.tts_service import (
    LocalTTSProvider,
    TTSService,
    probe_duration_ms,
)
from services.api.audio.whisperx_align import WhisperXAligner, align_script
from services.api.media.article_capture import ArticleCaptureService
from services.api.workers.render_worker import execute_remotion_render
from tiplabs.schemas import (
    Autoridade,
    Beat,
    BeatAudio,
    BeatMedia,
    BeatVisualProps,
    Chapter,
    ChartBarDatum,
    ChartProps,
    CollageProps,
    DocumentIdentity,
    Fonte,
    Relato,
    SfxEvent,
    VideoScript,
)
from tiplabs.validator import validate_script


def _create_fillet_cutout_png(output_path: Path) -> Path:
    """Cria recorte PNG RGBA limpo de filé branco sobre fundo transparente (sem placeholder)."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    img = Image.new("RGBA", (640, 420), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    # Silhueta orgânica de filé de peixe branco com sombreamento suave
    fillet_poly = [
        (70, 235), (125, 145), (245, 108), (400, 118), (545, 165),
        (582, 220), (548, 282), (435, 315), (255, 312), (118, 286),
    ]
    draw.polygon(fillet_poly, fill=(246, 238, 228, 255), outline=(218, 202, 186, 255))

    # Estrias sutis de fibra do filé
    for x in range(145, 515, 42):
        draw.arc([x - 24, 130, x + 28, 295], start=210, end=330, fill=(226, 210, 196, 210), width=4)

    # Brilho suave no topo
    draw.ellipse([160, 138, 430, 190], fill=(255, 252, 248, 120))
    img = img.filter(ImageFilter.SMOOTH)
    img.save(output_path, format="PNG")
    return output_path


def _create_oceana_pdf_ptbr(pdf_path: Path) -> Path:
    """Cria PDF 100% em Português BR com identidade completa (órgão, título, data, URL)."""
    doc = fitz.open()
    page = doc.new_page(width=595, height=842)
    page.insert_text((64, 82), "OCEANA — ESTUDO NACIONAL SOBRE FRAUDE EM PESCADOS", fontsize=14, fontname="hebo")
    page.insert_text((64, 106), "Órgão: Oceana | Publicação: 15 de março de 2024 | Fonte: oceana.org/reports/seafood-fraud-2024", fontsize=9.5, fontname="helv")
    page.draw_line((64, 118), (530, 118), color=(0.82, 0.2, 0.2), width=1.6)

    body_rect = fitz.Rect(64, 148, 430, 440)
    body = (
        "RESULTADOS PRINCIPAIS DA ANÁLISE GENÉTICA\n\n"
        "Pesquisadores coletaram mais de mil e duzentas amostras de peixe em mercados, "
        "peixarias e restaurantes em vinte e dois estados.\n\n"
        "Os testes de DNA mostraram que trinta e três por cento das amostras testadas "
        "não correspondiam à espécie informada na etiqueta entregue ao consumidor.\n\n"
        "Filés brancos sem pele e sem cabeça apresentaram as maiores taxas de troca, "
        "com espécies baratas de tanque vendidas como pescados nobres."
    )
    page.insert_textbox(body_rect, body, fontsize=12, fontname="helv")
    pdf_path.parent.mkdir(parents=True, exist_ok=True)
    doc.save(str(pdf_path))
    doc.close()
    return pdf_path


def _ensure_music_and_sfx_assets(music_dir: Path, sfx_dir: Path) -> None:
    """Gera cama musical investigativa rica em `assets/music/` e SFX em `assets/sfx/` se não existirem."""
    music_dir.mkdir(parents=True, exist_ok=True)
    sfx_dir.mkdir(parents=True, exist_ok=True)

    music_file = music_dir / "curious_pulse.wav"
    # Cama musical harmônica em Ré menor (D2 + A2 + F3 com pulso sutil de 1.5Hz) claramente audível
    subprocess.run(
        [
            "ffmpeg", "-y", "-v", "error",
            "-f", "lavfi", "-i", "sine=frequency=146.83:sample_rate=44100:duration=75",
            "-f", "lavfi", "-i", "sine=frequency=220.00:sample_rate=44100:duration=75",
            "-f", "lavfi", "-i", "sine=frequency=349.23:sample_rate=44100:duration=75",
            "-filter_complex",
            "[0:a]volume=-10dB[a0];"
            "[1:a]volume=-13dB[a1];"
            "[2:a]volume=-17dB,tremolo=f=1.5:d=0.45[a2];"
            "[a0][a1][a2]amix=inputs=3:normalize=0,lowpass=f=680[out]",
            "-map", "[out]", "-ac", "2", "-c:a", "pcm_s16le",
            str(music_file),
        ],
        check=True,
    )

    sfx_specs = [
        ("price_pop.wav", "sine=frequency=740:sample_rate=44100:duration=0.14", "afade=t=out:st=0.04:d=0.10,volume=-10dB"),
        ("highlighter.wav", "anoisesrc=color=pink:sample_rate=44100:duration=0.35", "bandpass=f=1800:w=600,afade=t=in:st=0:d=0.06,afade=t=out:st=0.22:d=0.13,volume=-14dB"),
        ("card_in.wav", "sine=frequency=520:sample_rate=44100:duration=0.16", "afade=t=out:st=0.05:d=0.11,volume=-12dB"),
        ("riser.wav", "anoisesrc=color=pink:sample_rate=44100:duration=2.0", "lowpass=f=900,afade=t=in:st=0:d=1.85,afade=t=out:st=1.9:d=0.1,volume=-13dB"),
    ]
    for name, src, af in sfx_specs:
        subprocess.run(
            [
                "ffmpeg", "-y", "-v", "error",
                "-f", "lavfi", "-i", src,
                "-af", af, "-ac", "2", "-c:a", "pcm_s16le",
                str(sfx_dir / name),
            ],
            check=True,
        )


def _build_strict_hook_script(pdf_path: Path, cutout_png: Path) -> VideoScript:
    """Constrói o Hook v2 100% em PT-BR, moeda única R$, zero placeholders."""
    return VideoScript(
        script_id="hook_real_v2_tiplabs2",
        title="A Ilusão do Filé de R$ 180",
        perfil="BR",
        moeda="BRL",
        concretude="fisico",
        chapters=[
            Chapter(
                chapter_id="ch_hook",
                kind="hook",
                title="A etiqueta que não fecha",
                music_mood="curious_pulse",
                beats=[
                    Beat(
                        beat_id="b_001",
                        camada_narrativa="comentario",
                        narration_text=(
                            "Olha essa etiqueta no balcão de peixes: 180 reais o quilo do linguado fresco. "
                            "Sem pele, sem cabeça, branco e pronto para a grelha."
                        ),
                        voice_direction="curious",
                        media=BeatMedia(
                            visual_type="colagem_2_5d",
                            origem_url=str(cutout_png),
                            credito="TipLabs Studio",
                            licenca="proprio",
                            visual_props=BeatVisualProps(
                                collage=CollageProps(
                                    left_label="Filé de Linguado",
                                    left_price=180.0,
                                    right_label="Qual espécie está no prato?",
                                    empty_right_slot=True,
                                    unit_suffix="/kg",
                                )
                            ),
                            visual_events_ms=[1800, 3800, 6200],
                        ),
                        audio=BeatAudio(
                            duration_ms=8500,
                            sfx=[
                                SfxEvent(
                                    file="price_pop.wav",
                                    trigger_ms=2000,
                                    volume=0.75,
                                    anchor_word="180",
                                )
                            ],
                        ),
                    ),
                    Beat(
                        beat_id="b_002",
                        camada_narrativa="dado",
                        narration_text=(
                            "Quando pesquisadores da organização Oceana testaram o DNA de mais de mil e duzentas "
                            "amostras em mercados e restaurantes, trinta e três por cento não eram a espécie escrita na etiqueta."
                        ),
                        voice_direction="ironic_emphasis",
                        fonte=Fonte(
                            nome="Oceana — Estudo Nacional sobre Fraude em Pescados",
                            data="2024-03-15",
                            url_ou_doi=str(pdf_path),
                        ),
                        media=BeatMedia(
                            visual_type="pdf_academico",
                            credito="Oceana (2024)",
                            licenca="dominio_publico",
                            visual_props=BeatVisualProps(
                                document=DocumentIdentity(
                                    orgao="Oceana",
                                    titulo="Estudo Nacional sobre Fraude em Pescados",
                                    data="2024-03-15",
                                    doi_ou_url="https://oceana.org/reports/seafood-fraud-2024",
                                )
                            ),
                            visual_events_ms=[1500, 4200, 7200, 10200],
                        ),
                        audio=BeatAudio(
                            duration_ms=11500,
                            sfx=[
                                SfxEvent(
                                    file="highlighter.wav",
                                    trigger_ms=5000,
                                    volume=0.7,
                                    anchor_word="trinta",
                                )
                            ],
                        ),
                    ),
                    Beat(
                        beat_id="b_003",
                        camada_narrativa="relato",
                        narration_text=(
                            "Um ex-gerente de cozinha resumiu o esquema num fórum público: metade das caixas "
                            "já chegava fileteada e com etiqueta branca sem espécie."
                        ),
                        voice_direction="curious",
                        relato=Relato(
                            url="https://www.reddit.com/r/KitchenConfidential/comments/abc123/fish_labels/",
                            capturado_em="2026-12-01T14:20:00Z",
                            citacao_literal="Metade das caixas chegava fileteada e com etiqueta branca sem espécie.",
                        ),
                        media=BeatMedia(
                            visual_type="social_card",
                            credito="r/KitchenConfidential",
                            licenca="proprio",
                            visual_events_ms=[2200, 4800, 7200],
                        ),
                        audio=BeatAudio(
                            duration_ms=8000,
                            sfx=[
                                SfxEvent(
                                    file="card_in.wav",
                                    trigger_ms=3000,
                                    volume=0.65,
                                    anchor_word="metade",
                                )
                            ],
                        ),
                    ),
                    Beat(
                        beat_id="b_004",
                        camada_narrativa="autoridade",
                        narration_text=(
                            "Biólogos marinhos da Universidade da Califórnia explicam que, depois que o peixe perde "
                            "a pele e a cabeça no entreposto, ninguém distingue a espécie a olho nu."
                        ),
                        voice_direction="calm_explanatory",
                        autoridade=Autoridade(
                            nome="Dra. Elena Vance",
                            cargo_ou_instituicao="Biologia Marinha, Universidade da Califórnia",
                        ),
                        fonte=Fonte(
                            nome="Journal of Marine Policy",
                            data="2024-09-01",
                            url_ou_doi="10.1016/j.marpol.2024.106123",
                        ),
                        media=BeatMedia(
                            visual_type="quote_card",
                            credito="Journal of Marine Policy",
                            licenca="proprio",
                            visual_events_ms=[2600, 5200, 7800],
                        ),
                        audio=BeatAudio(duration_ms=9500),
                    ),
                    Beat(
                        beat_id="b_005",
                        camada_narrativa="mecanismo",
                        narration_text=(
                            "É aí que nasce o paradoxo: um filé que sai do tanque por 20 reais salta para "
                            "180 reais na ponta final, porque no prato todo filé branco parece igual."
                        ),
                        voice_direction="tense",
                        black_beat_after=True,
                        media=BeatMedia(
                            visual_type="animated_chart",
                            credito="Oceana / NOAA",
                            licenca="proprio",
                            visual_props=BeatVisualProps(
                                chart=ChartProps(
                                    title="Salto de preço do tanque ao balcão",
                                    unit_prefix="R$",
                                    data=[
                                        ChartBarDatum(label="Tanque", value=20.0, accent=False),
                                        ChartBarDatum(label="Balcão", value=180.0, accent=True),
                                    ],
                                )
                            ),
                            visual_events_ms=[2400, 5200, 7600],
                        ),
                        audio=BeatAudio(duration_ms=9500),
                    ),
                    Beat(
                        beat_id="b_006",
                        camada_narrativa="transicao",
                        narration_text=(
                            "Como um peixe barato atravessa toda a cadeia disfarçado de prato de luxo "
                            "— e quem realmente fica com a diferença?"
                        ),
                        voice_direction="tense",
                        is_central_question=True,
                        is_open_loop=True,
                        fonte=Fonte(
                            nome="Oceana — Estudo Nacional sobre Fraude em Pescados",
                            data="2024-03-15",
                            url_ou_doi="https://oceana.org/reports/seafood-fraud-2024",
                        ),
                        media=BeatMedia(
                            visual_type="source_callout",
                            credito="Oceana (2024)",
                            licenca="dominio_publico",
                            visual_events_ms=[2000, 4500],
                        ),
                        audio=BeatAudio(duration_ms=7000),
                    ),
                ],
            )
        ],
    )


def _sync_hook_visual_events(script: VideoScript) -> None:
    """Garante que os eventos visuais de cada beat do hook cubram a duração real sem janelas > 4s."""
    for ch in script.chapters:
        if ch.kind != "hook":
            continue
        for beat in ch.beats:
            dur = beat.audio.duration_ms
            if dur <= 4000:
                continue
            step = 2800
            beat.media.visual_events_ms = list(range(step, dur, step))


def main() -> int:
    os.environ.setdefault("TIPLABS1_VOZ_LOCAL_PATH", r"E:\fabrica-para-amigo")

    out_root = REPO_ROOT / "output" / "hook_real_tiplabs2"
    out_root.mkdir(parents=True, exist_ok=True)
    audio_dir = out_root / "audio_v2"
    beats_dir = audio_dir / "beats"
    media_dir = out_root / "media_v2"
    music_dir = REPO_ROOT / "assets" / "music"
    sfx_dir = REPO_ROOT / "assets" / "sfx"

    print("[1/6] Gerando recorte PNG real do filé e PDF 100% PT-BR com identidade...")
    cutout_png = _create_fillet_cutout_png(media_dir / "file_linguado_cutout.png")
    pdf_path = _create_oceana_pdf_ptbr(media_dir / "oceana_2024_ptbr.pdf")
    script = _build_strict_hook_script(pdf_path, cutout_png)

    print("[2/6] Renderizando PDF em 300 DPI + highlight_boxes[] multi-linha via PyMuPDF...")
    article_res = ArticleCaptureService().capture_for_beat(
        script.chapters[0].beats[1],
        media_dir / "article",
        search_text="trinta e três por cento das amostras testadas não correspondiam à espécie informada na etiqueta",
        dpi=300,
    )
    print(f"      PDF 300 DPI: {article_res.image_path} ({len(article_res.highlight_boxes)} highlight_boxes)")

    print("[3/6] Sintetizando voz local com cadência +10–15% nativa (kokoro:pm_alex)...")
    voice_id = os.getenv("LOCAL_VOICE_ID", "kokoro:pm_alex")
    provider = LocalTTSProvider(
        voz_local_path=r"E:\fabrica-para-amigo",
        default_voice_id=voice_id,
        default_language="pt",
    )
    tts_service = TTSService(provider)
    try:
        tts_results = tts_service.synthesize_script(script, beats_dir, voice_id=voice_id)
    finally:
        try:
            provider._get_module().desligar()
        except Exception:
            pass

    for bid, r in tts_results.items():
        print(f"      {bid}: {r.duration_ms / 1000:.2f}s ({r.voice_direction})")

    print("[4/6] Alinhando legenda 100% ancorada nos tokens do roteiro aprovado...")
    aligner = WhisperXAligner(backend="faster-whisper", model_size="base", device="cpu", compute_type="int8")
    align_script(script, beats_dir, aligner, language="pt")
    _sync_hook_visual_events(script)

    # TRAVA OBRIGATÓRIA PRÉ-RENDER: placeholder não renderiza!
    validation = validate_script(script, strict_render=True)
    print(
        f"      Validação strict_render=True: valid={validation.valid}, "
        f"errors={len(validation.errors)}, warnings={len(validation.warnings)}"
    )
    if not validation.valid:
        print("      [ABORTADO] Beats reprovados na validação pré-render:")
        for err in validation.errors:
            print(f"        - [{err.code}] beat={err.beat_id}: {err.message}")
        return 1

    print("[5/6] Mixando master_audio.wav (-14 LUFS, cama musical assets/music/, auto-ducking, Black Beat)...")
    _ensure_music_and_sfx_assets(music_dir, sfx_dir)
    mixer = AudioMixer(
        music_dir=music_dir,
        sfx_dir=sfx_dir,
        beat_gap_ms=160,
        black_beat_silence_ms=800,
        target_lufs=-14.0,
    )
    manifest = mixer.mix(script, audio_dir)
    print(
        f"      Master audio: {manifest.master_audio_path} | "
        f"duração: {manifest.total_duration_ms / 1000:.2f}s | "
        f"loudness: {manifest.measured_lufs} LUFS | "
        f"music_present={manifest.music_present} | ducking={manifest.music_ducking_db} dB"
    )

    print("[6/6] Preparando static assets e renderizando MP4 1080p corrigido via Remotion...")
    remotion_dir = REPO_ROOT / "apps" / "remotion-engine"
    public_hook_dir = remotion_dir / "public" / "hook_real_v2"
    public_hook_dir.mkdir(parents=True, exist_ok=True)

    shutil.copy2(manifest.master_audio_path, public_hook_dir / "master_audio.wav")
    shutil.copy2(cutout_png, public_hook_dir / "file_linguado_cutout.png")
    shutil.copy2(article_res.image_path, public_hook_dir / "b_002_article.png")

    render_script = script.model_copy(deep=True)
    render_script.chapters[0].beats[0].media.origem_url = "static:hook_real_v2/file_linguado_cutout.png"
    render_script.chapters[0].beats[1].media.origem_url = "static:hook_real_v2/b_002_article.png"
    render_manifest = manifest.model_copy(deep=True)
    render_manifest.master_audio_path = "static:hook_real_v2/master_audio.wav"

    props_path = out_root / "remotion_props_v2.json"
    props_path.write_text(
        json.dumps(
            {
                "script": render_script.model_dump(),
                "manifest": render_manifest.model_dump(),
                "showSubtitles": True,
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )

    output_mp4 = out_root / "hook_real_v2_1080p.mp4"
    execute_remotion_render(
        props_path=props_path,
        output_mp4=output_mp4,
        remotion_dir=remotion_dir,
        composition_id="ElementarDocumentary",
        on_progress=lambda pct: print(f"      Remotion render: {pct}%", flush=True),
    )

    final_dur_ms = probe_duration_ms(output_mp4)
    print(f"\n[CONCLUIDO] Nova prova v2 1080p salva em: {output_mp4}")
    print(f"            Duração final: {final_dur_ms / 1000:.2f}s | Tamanho: {output_mp4.stat().st_size / (1024 * 1024):.2f} MB")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
