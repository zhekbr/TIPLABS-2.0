"""Testes automatizados da Fase 1 — DNA Elementar (PRD v2.1)."""

from __future__ import annotations

import copy
import pytest

from tiplabs.schemas import (
    Autoridade,
    Beat,
    BeatAudio,
    BeatMedia,
    Chapter,
    Fonte,
    HighlightBox,
    HookQuestion,
    Relato,
    SfxEvent,
    VideoScript,
    WordTimestamp,
)
from tiplabs.validator import validate_script


def _make_valid_script(perfil: str = "US") -> VideoScript:
    """Constrói um roteiro válido completo aderente a todas as regras da Fase 1."""
    # Para US, perguntas centrais em 50s (dentro de 45–65s).
    # Para BR, perguntas centrais em 75s (dentro de 60–110s).
    hook_setup_ms = 25000 if perfil == "US" else 37500

    return VideoScript(
        script_id="vid_001",
        title="The $12 Tilapia Illusion",
        perfil=perfil,  # type: ignore[arg-type]
        concretude="fisico",
        hook_questions=[
            HookQuestion(
                question="Por que um peixe barato custa o triplo no restaurante?",
                beat_id="b_003",
                answer_beat_id="b_006",
            )
        ],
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
                            "Olha essa etiqueta de peixe no balcão: quarenta e oito dólares o quilo."
                        ),
                        voice_direction="curious",
                        media=BeatMedia(
                            visual_type="colagem_2_5d",
                            origem_url="https://assets.example.com/price-tag-01.png",
                            licenca="proprio",
                        ),
                        audio=BeatAudio(
                            audio_url="https://cdn.example.com/b_001.wav",
                            duration_ms=hook_setup_ms,
                            word_timestamps=[],
                            sfx=[SfxEvent(file="price_pop.wav", trigger_ms=1000, volume=0.8)],
                        ),
                    ),
                    Beat(
                        beat_id="b_002",
                        camada_narrativa="dado",
                        narration_text=(
                            "Segundo relatório da Oceana, 33% das amostras testadas nos EUA estavam rotuladas errado."
                        ),
                        voice_direction="ironic_emphasis",
                        black_beat_after=True,
                        fonte=Fonte(
                            nome="Oceana National Seafood Fraud Study",
                            data="2024-03-15",
                            url_ou_doi="https://oceana.org/reports/seafood-fraud-2024",
                        ),
                        media=BeatMedia(
                            visual_type="pdf_academico",
                            origem_url="https://oceana.org/reports/seafood-fraud-2024.pdf",
                            credito="Oceana",
                            licenca="dominio_publico",
                            highlight_boxes=[
                                HighlightBox(x0=12.0, y0=40.0, x1=220.0, y1=58.0, page=1, text="33% mislabeled")
                            ],
                        ),
                        audio=BeatAudio(
                            audio_url="https://cdn.example.com/b_002.wav",
                            duration_ms=hook_setup_ms,
                            sfx=[SfxEvent(file="highlighter.wav", trigger_ms=2000, volume=0.7)],
                        ),
                    ),
                    Beat(
                        beat_id="b_003",
                        camada_narrativa="transicao",
                        narration_text=(
                            "Como isso acontece sem ninguém notar — e quem fica com a diferença?"
                        ),
                        voice_direction="tense",
                        is_central_question=True,
                        media=BeatMedia(
                            visual_type="source_callout",
                            origem_url="https://assets.example.com/hook-q.png",
                            licenca="proprio",
                        ),
                        audio=BeatAudio(
                            audio_url="https://cdn.example.com/b_003.wav",
                            duration_ms=10000,
                            sfx=[SfxEvent(file="riser_hit.wav", trigger_ms=1000, volume=0.8)],
                        ),
                    ),
                ],
            ),
            Chapter(
                chapter_id="ch_01",
                kind="conteudo",
                title="O caminho invisível do filé",
                music_mood="investigative_minimal",
                beats=[
                    Beat(
                        beat_id="b_004",
                        camada_narrativa="dado",
                        narration_text=(
                            "De acordo com processo federal do DOJ, a Acme Seafood trocou rótulos em 18 toneladas de filé."
                        ),
                        voice_direction="calm_explanatory",
                        empresa_nomeada=True,
                        fonte=Fonte(
                            nome="US Department of Justice — Case 24-CR-109",
                            data="2025-01-10",
                            url_ou_doi="https://www.justice.gov/opa/pr/acme-seafood-2025",
                        ),
                        media=BeatMedia(
                            visual_type="footage_real",
                            origem_url="https://assets.example.com/reuters-port.mp4",
                            credito="Reuters",
                            licenca="licenciado",
                        ),
                        audio=BeatAudio(
                            audio_url="https://cdn.example.com/b_004.wav",
                            duration_ms=15000,
                            sfx=[],
                        ),
                    ),
                    Beat(
                        beat_id="b_005",
                        camada_narrativa="relato",
                        narration_text=(
                            "Um ex-gerente de distribuição escreveu no Reddit que o peixe chegava sem pele já embalado."
                        ),
                        voice_direction="curious",
                        relato=Relato(
                            url="https://www.reddit.com/r/KitchenConfidential/comments/abc123/fish_labels/",
                            capturado_em="2026-12-01T14:20:00Z",
                            citacao_literal="Half the boxes arrived already filleted with generic white labels.",
                        ),
                        media=BeatMedia(
                            visual_type="social_card",
                            origem_url="https://assets.example.com/reddit-card-01.png",
                            licenca="proprio",
                        ),
                        audio=BeatAudio(
                            audio_url="https://cdn.example.com/b_005.wav",
                            duration_ms=12000,
                            sfx=[SfxEvent(file="card_in.wav", trigger_ms=500, volume=0.75)],
                        ),
                    ),
                    Beat(
                        beat_id="b_006",
                        camada_narrativa="mecanismo",
                        narration_text=(
                            "Sem pele nem cabeça, dois filés brancos ficam indistinguíveis a olho nu, e a margem triplica no intermediário."
                        ),
                        voice_direction="calm_explanatory",
                        media=BeatMedia(
                            visual_type="animated_chart",
                            origem_url="https://assets.example.com/margin-chart.json",
                            licenca="proprio",
                        ),
                        audio=BeatAudio(
                            audio_url="https://cdn.example.com/b_006.wav",
                            duration_ms=14000,
                            sfx=[SfxEvent(file="bar_grow.wav", trigger_ms=3000, volume=0.7)],
                        ),
                    ),
                    Beat(
                        beat_id="b_007",
                        camada_narrativa="autoridade",
                        narration_text=(
                            "A bióloga marinha Dra. Elena Vance explica que só teste de DNA fecha a conta."
                        ),
                        voice_direction="calm_explanatory",
                        autoridade=Autoridade(
                            nome="Dra. Elena Vance",
                            cargo_ou_instituicao="Professora de Biologia Marinha, UC Davis",
                        ),
                        fonte=Fonte(
                            nome="Journal of Marine Policy",
                            data="2024-09-01",
                            url_ou_doi="10.1016/j.marpol.2024.106123",
                        ),
                        media=BeatMedia(
                            visual_type="quote_card",
                            origem_url="https://assets.example.com/quote-vance.png",
                            licenca="proprio",
                        ),
                        audio=BeatAudio(
                            audio_url="https://cdn.example.com/b_007.wav",
                            duration_ms=10000,
                            sfx=[],
                        ),
                    ),
                ],
            ),
        ],
    )


def test_section6_json_schema_parses_cleanly() -> None:
    """O payload exato da Seção 6 do PRD deve ser aceito pelo schema Pydantic Beat."""
    raw = {
        "beat_id": "b_001",
        "camada_narrativa": "dado",
        "narration_text": "Segundo o relatório da FTC, 40% dos casos envolvem cobrança recorrente.",
        "voice_direction": "ironic_emphasis",
        "empresa_nomeada": False,
        "is_open_loop": False,
        "black_beat_after": False,
        "fonte": {"nome": "FTC", "data": "2025-05-01", "url_ou_doi": "https://ftc.gov/report"},
        "relato": {"url": "", "capturado_em": "", "citacao_literal": ""},
        "media": {
            "visual_type": "pdf_academico",
            "origem_url": "https://ftc.gov/report.pdf",
            "credito": "FTC",
            "licenca": "dominio_publico",
            "highlight_boxes": [],
        },
        "audio": {
            "audio_url": "https://cdn.example.com/b_001.wav",
            "duration_ms": 8000,
            "word_timestamps": [],
            "sfx": [{"file": "pop.wav", "trigger_ms": 1200, "volume": 0.8}],
        },
    }
    beat = Beat.model_validate(raw)
    assert beat.beat_id == "b_001"
    assert beat.camada_narrativa == "dado"
    assert beat.audio.sfx[0].volume == pytest.approx(0.8)


def test_valid_script_passes_without_errors_or_warnings() -> None:
    script = _make_valid_script(perfil="US")
    result = validate_script(script)

    assert result.valid is True
    assert result.errors == []
    assert result.warnings == []


def test_three_consecutive_dados_fails_sandwich_rule() -> None:
    script = _make_valid_script(perfil="US")
    fonte_ok = Fonte(nome="FAO Report", data="2025-01-01", url_ou_doi="https://fao.org/r1")

    # Insere 3 beats seguidos de 'dado' no início do capítulo 1
    script.chapters[1].beats = [
        Beat(
            beat_id="b_d1",
            camada_narrativa="dado",
            narration_text="Dado 1 com fonte.",
            fonte=fonte_ok,
        ),
        Beat(
            beat_id="b_d2",
            camada_narrativa="dado",
            narration_text="Dado 2 com fonte.",
            fonte=fonte_ok,
        ),
        Beat(
            beat_id="b_d3",
            camada_narrativa="dado",
            narration_text="Dado 3 com fonte.",
            fonte=fonte_ok,
        ),
        *script.chapters[1].beats[1:],
    ]

    result = validate_script(script)
    assert result.valid is False
    codes = [e.code for e in result.errors]
    assert "NARRATIVE_SANDWICH_STREAK" in codes
    msg = next(e.message for e in result.errors if e.code == "NARRATIVE_SANDWICH_STREAK")
    assert "3 beats seguidos" in msg
    assert "dado" in msg


def test_relato_without_url_fails_with_clear_message() -> None:
    script = _make_valid_script(perfil="US")
    relato_beat = next(b for b in script.chapters[1].beats if b.camada_narrativa == "relato")
    relato_beat.relato = Relato(
        url="",
        capturado_em="2026-12-01T14:20:00Z",
        citacao_literal="Chegou sem rótulo.",
    )

    result = validate_script(script)
    assert result.valid is False
    codes = [e.code for e in result.errors]
    assert "RELATO_MISSING_FIELDS" in codes
    msg = next(e.message for e in result.errors if e.code == "RELATO_MISSING_FIELDS")
    assert relato_beat.beat_id in msg
    assert "url" in msg


def test_relato_with_invalid_url_fails() -> None:
    script = _make_valid_script(perfil="US")
    relato_beat = next(b for b in script.chapters[1].beats if b.camada_narrativa == "relato")
    relato_beat.relato = Relato(
        url="reddit-print-sem-http",
        capturado_em="2026-12-01T14:20:00Z",
        citacao_literal="Chegou sem rótulo.",
    )

    result = validate_script(script)
    assert result.valid is False
    assert any(e.code == "RELATO_INVALID_URL" for e in result.errors)


def test_dado_without_source_fails_with_clear_message() -> None:
    script = _make_valid_script(perfil="US")
    dado_beat = next(b for b in script.chapters[0].beats if b.camada_narrativa == "dado")
    dado_beat.fonte = None

    result = validate_script(script)
    assert result.valid is False
    codes = [e.code for e in result.errors]
    assert "DADO_MISSING_SOURCE" in codes
    msg = next(e.message for e in result.errors if e.code == "DADO_MISSING_SOURCE")
    assert dado_beat.beat_id in msg
    assert "fonte obrigatória" in msg


def test_named_company_without_attribution_fails_legal_lock() -> None:
    script = _make_valid_script(perfil="US")
    company_beat = next(b for b in script.chapters[1].beats if b.empresa_nomeada)
    # Remove a atribuição à fonte e afirma fraude em voz própria
    company_beat.narration_text = "A Acme Seafood comete fraude deliberada e engana consumidores todo dia."

    result = validate_script(script)
    assert result.valid is False
    codes = [e.code for e in result.errors]
    assert "NAMED_COMPANY_NO_ATTRIBUTION" in codes
    msg = next(e.message for e in result.errors if e.code == "NAMED_COMPANY_NO_ATTRIBUTION")
    assert "Trava jurídica" in msg
    assert company_beat.beat_id in msg


def test_sfx_rate_limit_blocks_intervals_under_4s() -> None:
    script = _make_valid_script(perfil="US")
    # Coloca dois SFX com apenas 1.5s de intervalo no mesmo beat
    script.chapters[0].beats[0].audio.sfx = [
        SfxEvent(file="pop1.wav", trigger_ms=1000, volume=0.8),
        SfxEvent(file="pop2.wav", trigger_ms=2500, volume=0.8),
    ]

    result = validate_script(script)
    assert result.valid is False
    assert any(e.code == "SFX_RATE_LIMIT_EXCEEDED" for e in result.errors)


def test_sfx_between_4s_and_6s_emits_warning_only() -> None:
    script = _make_valid_script(perfil="US")
    script.chapters[0].beats[0].audio.sfx = [
        SfxEvent(file="pop1.wav", trigger_ms=1000, volume=0.8),
        SfxEvent(file="pop2.wav", trigger_ms=6000, volume=0.8),  # 5.0s de intervalo
    ]

    result = validate_script(script)
    assert result.valid is True
    assert any(w.code == "SFX_DENSE_CADENCE" for w in result.warnings)


def test_central_questions_window_us_and_br() -> None:
    # US válido (50s dentro de 45–65s)
    us_ok = _make_valid_script(perfil="US")
    assert validate_script(us_ok).warnings == []

    # US fora da faixa (30s < 45s)
    us_early = copy.deepcopy(us_ok)
    us_early.central_questions_timestamp_s = 30.0
    res_us_early = validate_script(us_early)
    assert res_us_early.valid is True  # aviso, não erro bloqueante
    assert any(w.code == "CENTRAL_QUESTIONS_OUT_OF_WINDOW" for w in res_us_early.warnings)

    # BR válido (75s dentro de 60–110s)
    br_ok = _make_valid_script(perfil="BR")
    assert validate_script(br_ok).warnings == []

    # BR fora da faixa (125s > 110s)
    br_late = copy.deepcopy(br_ok)
    br_late.central_questions_timestamp_s = 125.0
    res_br_late = validate_script(br_late)
    assert res_br_late.valid is True
    assert any(w.code == "CENTRAL_QUESTIONS_OUT_OF_WINDOW" for w in res_br_late.warnings)


def test_chapter_only_statistics_fails_balance() -> None:
    script = _make_valid_script(perfil="US")
    fonte_ok = Fonte(nome="IBGE", data="2025-02-01", url_ou_doi="https://ibge.gov.br/x")
    script.chapters[1].beats = [
        Beat(beat_id="b_006", camada_narrativa="dado", narration_text="Estatística 1.", fonte=fonte_ok),
        Beat(beat_id="b_008", camada_narrativa="transicao", narration_text="E mais:"),
        Beat(beat_id="b_009", camada_narrativa="dado", narration_text="Estatística 2.", fonte=fonte_ok),
    ]

    result = validate_script(script)
    assert result.valid is False
    assert any(e.code == "CHAPTER_BALANCE_INCOMPLETE" for e in result.errors)


def test_forbidden_opening_and_ai_cliche_fail() -> None:
    script = _make_valid_script(perfil="US")
    script.chapters[0].beats[0].narration_text = "Olá pessoal, hoje vamos falar sobre peixes!"
    script.chapters[1].beats[2].narration_text = "Em suma, o mercado funciona assim."

    result = validate_script(script)
    assert result.valid is False
    codes = {e.code for e in result.errors}
    assert "FORBIDDEN_OPENING" in codes
    assert "FORBIDDEN_AI_CLICHE" in codes


def test_unanswered_hook_question_and_duplicate_adjacent_asset_fail() -> None:
    script = _make_valid_script(perfil="US")
    script.hook_questions[0].answer_beat_id = None
    script.chapters[0].beats[1].media.origem_url = script.chapters[0].beats[0].media.origem_url

    result = validate_script(script)
    assert result.valid is False
    codes = {e.code for e in result.errors}
    assert "HOOK_QUESTION_UNANSWERED" in codes
    assert "ADJACENT_DUPLICATE_ASSET" in codes
