"""Testes de aceitação obrigatórios antes de renderizar a nova prova do hook do peixe."""

from __future__ import annotations

import struct
import subprocess
import wave
from pathlib import Path

from PIL import Image

from services.api.audio.audio_mixer import AudioMixer
from services.api.audio.tts_service import MockTTSProvider, TTSService
from services.api.audio.whisperx_align import align_heard_to_script_tokens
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
    HighlightBox,
    Relato,
    VideoScript,
    WordTimestamp,
)
from tiplabs.validator import validate_script


def _make_valid_strict_br_hook(tmp_path: Path) -> VideoScript:
    """Constrói um Hook BR 100% aderente a todas as 10 travas (strict_render=True)."""
    cutout_png = tmp_path / "file_linguado.png"
    Image.new("RGBA", (256, 256), (240, 230, 220, 255)).save(cutout_png)

    pdf_png = tmp_path / "oceana_pt_300dpi.png"
    Image.new("RGB", (600, 800), (255, 255, 255)).save(pdf_png)

    broll_mp4 = tmp_path / "peixaria_real.mp4"
    broll_mp4.write_bytes(b"fake-mp4-for-validator")

    narration_b1 = "Olha essa etiqueta no balcão de peixes: 180 reais o quilo do linguado."
    narration_b2 = (
        "Quando pesquisadores da Oceana testaram o DNA das amostras, trinta e três por cento "
        "não eram a espécie escrita na etiqueta."
    )
    narration_b3 = (
        "Um ex-gerente relatou no fórum público que metade das caixas chegava sem identificação de espécie."
    )
    narration_b4 = (
        "Pesquisadores da Universidade da Califórnia mostram que, sem pele e sem cabeça, "
        "ninguém distingue o filé a olho nu."
    )
    narration_b5 = (
        "Um filé que sai do tanque por 20 reais salta para 180 reais na ponta final."
    )
    narration_b6 = (
        "Como um peixe barato atravessa toda a cadeia disfarçado de luxo e quem fica com a diferença?"
    )

    def _wt(text: str, dur_ms: int) -> list[WordTimestamp]:
        return align_heard_to_script_tokens(text, [], dur_ms)

    return VideoScript(
        script_id="hook_peixe_strict_br",
        title="A Ilusão do Filé de R$ 180",
        perfil="BR",
        moeda="BRL",
        concretude="fisico",
        central_questions_timestamp_s=62.0,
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
                        narration_text=narration_b1,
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
                                    right_label="Qual é a espécie real?",
                                    empty_right_slot=True,
                                    unit_suffix="/kg",
                                )
                            ),
                            visual_events_ms=[1800, 3800, 6200],
                        ),
                        audio=BeatAudio(duration_ms=8000, word_timestamps=_wt(narration_b1, 8000)),
                    ),
                    Beat(
                        beat_id="b_002",
                        camada_narrativa="dado",
                        narration_text=narration_b2,
                        voice_direction="ironic_emphasis",
                        fonte=Fonte(
                            nome="Oceana — Estudo Nacional sobre Fraude em Pescados",
                            data="2024-03-15",
                            url_ou_doi="https://oceana.org/reports/seafood-fraud-2024",
                        ),
                        media=BeatMedia(
                            visual_type="pdf_academico",
                            origem_url=str(pdf_png),
                            credito="Oceana (2024)",
                            licenca="dominio_publico",
                            highlight_boxes=[
                                HighlightBox(x0=0.1, y0=0.2, x1=0.8, y1=0.25, x=0.1, y=0.2, w=0.7, h=0.05, page=1, text="33% das amostras testadas estavam rotuladas errado")
                            ],
                            visual_props=BeatVisualProps(
                                document=DocumentIdentity(
                                    orgao="Oceana",
                                    titulo="Estudo Nacional sobre Fraude em Pescados",
                                    data="2024-03-15",
                                    doi_ou_url="https://oceana.org/reports/seafood-fraud-2024",
                                )
                            ),
                            visual_events_ms=[2000, 4500, 7500],
                        ),
                        audio=BeatAudio(duration_ms=10000, word_timestamps=_wt(narration_b2, 10000)),
                    ),
                    Beat(
                        beat_id="b_003",
                        camada_narrativa="relato",
                        narration_text=narration_b3,
                        voice_direction="curious",
                        relato=Relato(
                            url="https://www.reddit.com/r/KitchenConfidential/comments/real987/fish_labels/",
                            capturado_em="2026-12-01T14:20:00Z",
                            citacao_literal="Metade das caixas chegava fileteada e com etiqueta branca sem espécie.",
                        ),
                        media=BeatMedia(
                            visual_type="social_card",
                            credito="r/KitchenConfidential",
                            licenca="proprio",
                            visual_events_ms=[2200, 4800],
                        ),
                        audio=BeatAudio(duration_ms=7500, word_timestamps=_wt(narration_b3, 7500)),
                    ),
                    Beat(
                        beat_id="b_004",
                        camada_narrativa="autoridade",
                        narration_text=narration_b4,
                        voice_direction="calm_explanatory",
                        autoridade=Autoridade(
                            nome="Dra. Marina Costa",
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
                            visual_events_ms=[2600, 5200],
                        ),
                        audio=BeatAudio(duration_ms=8500, word_timestamps=_wt(narration_b4, 8500)),
                    ),
                    Beat(
                        beat_id="b_005",
                        camada_narrativa="mecanismo",
                        narration_text=narration_b5,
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
                            visual_events_ms=[2400, 5200],
                        ),
                        audio=BeatAudio(duration_ms=8000, word_timestamps=_wt(narration_b5, 8000)),
                    ),
                    Beat(
                        beat_id="b_006",
                        camada_narrativa="transicao",
                        narration_text=narration_b6,
                        voice_direction="tense",
                        is_central_question=True,
                        is_open_loop=True,
                        fonte=Fonte(
                            nome="Oceana — Estudo Nacional sobre Fraude em Pescados",
                            data="2024-03-15",
                            url_ou_doi="https://oceana.org/reports/seafood-fraud-2024",
                        ),
                        media=BeatMedia(
                            visual_type="footage_real",
                            origem_url=str(broll_mp4),
                            credito="TipLabs Footage",
                            licenca="proprio",
                            visual_events_ms=[2500, 5000],
                        ),
                        audio=BeatAudio(duration_ms=7000, word_timestamps=_wt(narration_b6, 7000)),
                    ),
                ],
            )
        ],
    )


def test_acceptance_valid_strict_hook_passes(tmp_path: Path) -> None:
    script = _make_valid_strict_br_hook(tmp_path)
    res = validate_script(script, strict_render=True)
    assert res.valid is True, res.errors
    assert res.errors == []


def test_acceptance_1_missing_price_prop_fails_naming_beat(tmp_path: Path) -> None:
    """Beat com prop de preço ausente -> validação falha nomeando o beat."""
    script = _make_valid_strict_br_hook(tmp_path)
    script.chapters[0].beats[0].media.visual_props = None
    script.chapters[0].beats[4].media.visual_props = None

    res = validate_script(script, strict_render=True)
    assert res.valid is False
    missing_beats = {e.beat_id for e in res.errors if e.code == "MISSING_REQUIRED_VISUAL_PROPS"}
    assert "b_001" in missing_beats
    assert "b_005" in missing_beats


def test_acceptance_2_missing_real_asset_fails_no_fallback(tmp_path: Path) -> None:
    """Beat com asset ausente -> validação falha, nenhum fallback renderiza."""
    script = _make_valid_strict_br_hook(tmp_path)
    script.chapters[0].beats[0].media.origem_url = ""  # colagem_2_5d sem PNG
    script.chapters[0].beats[5].media.origem_url = ""  # footage_real sem MP4

    res = validate_script(script, strict_render=True)
    assert res.valid is False
    asset_errors = {e.beat_id for e in res.errors if e.code == "MISSING_REAL_ASSET"}
    assert "b_001" in asset_errors
    assert "b_006" in asset_errors


def test_acceptance_3_price_speech_tag_chart_consistency_and_single_currency(tmp_path: Path) -> None:
    """Preço da fala = preço da etiqueta = preço do gráfico (mesmo campo / moeda única)."""
    script = _make_valid_strict_br_hook(tmp_path)
    # Divergência: fala diz 180 reais, etiqueta mostra 12
    script.chapters[0].beats[0].media.visual_props.collage.left_price = 12.0  # type: ignore[union-attr]
    # Divergência: gráfico usa $ em perfil BR e valores 12/48
    script.chapters[0].beats[4].media.visual_props.chart.unit_prefix = "$"  # type: ignore[union-attr]
    script.chapters[0].beats[4].media.visual_props.chart.data = [  # type: ignore[union-attr]
        ChartBarDatum(label="Base", value=12.0),
        ChartBarDatum(label="Varejo", value=48.0),
    ]

    res = validate_script(script, strict_render=True)
    assert res.valid is False
    codes = {e.code for e in res.errors}
    assert "PRICE_SPEECH_SCREEN_MISMATCH" in codes
    assert "PRICE_CURRENCY_MISMATCH" in codes


def test_acceptance_4_subtitles_match_approved_script_tokens_exactly(tmp_path: Path) -> None:
    """Legenda nasce do roteiro aprovado; tokens colados do ASR são corrigidos pelo alinhador
    e qualquer divergência reprova no validador."""
    approved = "Olha o filé na grelha e o ex-gerente do mercado."
    # Simula Whisper juntando 'agrelha' e 'exgerente'
    noisy_heard = [
        WordTimestamp(word="Olha", start_ms=0, end_ms=300),
        WordTimestamp(word="o", start_ms=300, end_ms=450),
        WordTimestamp(word="filé", start_ms=450, end_ms=900),
        WordTimestamp(word="agrelha", start_ms=900, end_ms=1600),
        WordTimestamp(word="e", start_ms=1600, end_ms=1750),
        WordTimestamp(word="o", start_ms=1750, end_ms=1900),
        WordTimestamp(word="exgerente", start_ms=1900, end_ms=2800),
        WordTimestamp(word="do", start_ms=2800, end_ms=3000),
        WordTimestamp(word="mercado.", start_ms=3000, end_ms=3800),
    ]
    aligned = align_heard_to_script_tokens(approved, noisy_heard, duration_ms=4000)
    assert [w.word for w in aligned] == approved.split()
    assert "agrelha" not in [w.word for w in aligned]
    assert "exgerente" not in [w.word for w in aligned]

    # Validador deve reprovar se alguém injetar tokens divergentes
    script = _make_valid_strict_br_hook(tmp_path)
    script.chapters[0].beats[0].audio.word_timestamps = noisy_heard
    res = validate_script(script, strict_render=True)
    assert res.valid is False
    assert any(e.code == "SUBTITLE_SCRIPT_MISMATCH" and e.beat_id == "b_001" for e in res.errors)


def test_acceptance_5_no_placeholder_strings_and_content_locks(tmp_path: Path) -> None:
    """Nenhuma string de placeholder ('OPEN LOOP', 'Produto A', 'B-ROLL', 'EXECUTIVE SUMMARY'),
    documento com identidade, QuoteCard com documento-fonte e idioma único por perfil."""
    script = _make_valid_strict_br_hook(tmp_path)
    script.chapters[0].beats[0].media.visual_props.collage.left_label = "Produto A"  # type: ignore[union-attr]
    script.chapters[0].beats[1].media.visual_props.document.titulo = "EXECUTIVE SUMMARY"  # type: ignore[union-attr]
    script.chapters[0].beats[2].relato.citacao_literal = "Half the boxes arrived already filleted with generic white labels."  # type: ignore[union-attr]
    script.chapters[0].beats[3].fonte = None

    res = validate_script(script, strict_render=True)
    assert res.valid is False
    codes = {e.code for e in res.errors}
    assert "FORBIDDEN_PLACEHOLDER_TEXT" in codes
    assert "LANGUAGE_MIX_DETECTED" in codes
    assert "QUOTE_MISSING_SOURCE_DOCUMENT" in codes


def test_acceptance_6_music_ducking_measured_and_black_beat_silent(tmp_path: Path) -> None:
    """Trilha presente com ducking medido; black beat sem trilha; sem trilha -> aviso explícito."""
    music_dir = tmp_path / "music"
    sfx_dir = tmp_path / "sfx"
    music_dir.mkdir()
    sfx_dir.mkdir()

    # Cria cama musical real
    subprocess.run(
        [
            "ffmpeg", "-y", "-v", "error",
            "-f", "lavfi", "-i", "sine=frequency=220:sample_rate=44100:duration=8",
            "-af", "volume=-10dB", "-ac", "2", "-c:a", "pcm_s16le",
            str(music_dir / "curious_pulse.wav"),
        ],
        check=True,
    )

    script = VideoScript(
        script_id="ducking_test",
        title="Ducking",
        perfil="BR",
        concretude="fisico",
        chapters=[
            Chapter(
                chapter_id="ch_hook",
                kind="hook",
                title="Hook",
                music_mood="curious_pulse",
                beats=[
                    Beat(beat_id="b1", camada_narrativa="comentario", narration_text="Primeira frase.", black_beat_after=True),
                    Beat(beat_id="b2", camada_narrativa="mecanismo", narration_text="Segunda frase."),
                ],
            )
        ],
    )
    beats_dir = tmp_path / "beats"
    TTSService(MockTTSProvider(fixed_duration_s=1.5)).synthesize_script(script, beats_dir)

    # Com trilha: ducking medido > 0 e black beat silencioso
    manifest = AudioMixer(music_dir=music_dir, sfx_dir=sfx_dir, black_beat_silence_ms=800).mix(
        script, tmp_path / "mix_with_music"
    )
    assert manifest.music_present is True
    assert manifest.music_ducking_db is not None and manifest.music_ducking_db > 6.0
    assert manifest.warnings == []

    bb_start, bb_end = manifest.black_beat_windows_ms[0]
    with wave.open(manifest.master_audio_path, "rb") as wf:
        sr = wf.getframerate()
        wf.setpos(int(((bb_start + 80) / 1000.0) * sr))
        raw = wf.readframes(int(((bb_end - bb_start - 160) / 1000.0) * sr))
        peak = max((abs(s) for s in struct.unpack(f"<{len(raw) // 2}h", raw)), default=0)
    assert peak < 500

    # Sem trilha: aviso explícito no relatório (nunca silêncio disfarçado)
    empty_music = tmp_path / "empty_music"
    empty_music.mkdir()
    manifest_no_music = AudioMixer(music_dir=empty_music, sfx_dir=sfx_dir).mix(
        script, tmp_path / "mix_no_music"
    )
    assert manifest_no_music.music_present is False
    assert any("Sem trilha musical" in w for w in manifest_no_music.warnings)


def test_acceptance_7_hook_no_4s_window_without_visual_change(tmp_path: Path) -> None:
    """Hook: nenhum trecho de 4s sem mudança visual."""
    script = _make_valid_strict_br_hook(tmp_path)
    # Remove eventos visuais do beat de 8s no hook -> janela estática de 8s > 4s
    script.chapters[0].beats[0].media.visual_events_ms = []

    res = validate_script(script, strict_render=True)
    assert res.valid is False
    assert any(e.code == "HOOK_STATIC_WINDOW_EXCEEDED" and e.beat_id == "b_001" for e in res.errors)
