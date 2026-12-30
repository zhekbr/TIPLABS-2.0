"""Testes automatizados da Fase 2 — Pipeline Multi-Agente + Auto-Correção + FastAPI."""

from __future__ import annotations

import copy
import json
from pathlib import Path
from typing import Any, TypeVar

import httpx
from fastapi.testclient import TestClient
from pydantic import BaseModel

from services.api.agents.llm_client import UnifiedLLMClient
from services.api.agents.models import (
    Dossier,
    DossierAutoridade,
    DossierFact,
    DossierRelato,
    HookLadder,
    Outline,
    OutlineChapter,
    OutlineClosing,
    OutlineCtaSlot,
)
from services.api.agents.orchestrator import ScriptOrchestrator
from services.api.main import app, get_llm_client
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
)
from tiplabs.validator import validate_script

T = TypeVar("T", bound=BaseModel)


def _sample_dossier() -> Dossier:
    return Dossier(
        tema="Fraude de rotulagem de peixes nos EUA",
        idioma="en-US",
        perfil="US",
        concretude="fisico",
        fatos=[
            DossierFact(
                fact_id="f_01",
                resumo="33% das amostras de peixe testadas nos EUA estavam rotuladas incorretamente.",
                numero_chave="33%",
                fonte=Fonte(
                    nome="Oceana National Seafood Fraud Study",
                    data="2024-03-15",
                    url_ou_doi="https://oceana.org/reports/seafood-fraud-2024",
                ),
            ),
            DossierFact(
                fact_id="f_02",
                resumo="Processo federal do DOJ acusa a Acme Seafood de trocar rótulos em 18 toneladas.",
                numero_chave="18 toneladas",
                empresa_envolvida="Acme Seafood",
                atribuicao_sugerida="According to a federal lawsuit by the DOJ",
                fonte=Fonte(
                    nome="US Department of Justice — Case 24-CR-109",
                    data="2025-01-10",
                    url_ou_doi="https://www.justice.gov/opa/pr/acme-seafood-2025",
                ),
            ),
            DossierFact(
                fact_id="f_03",
                resumo="Margem bruta em substituições de filé branco chega a 240% no atacado.",
                numero_chave="240%",
                fonte=Fonte(
                    nome="NOAA Fisheries Market Report",
                    data="2024-11-20",
                    url_ou_doi="https://www.fisheries.noaa.gov/report-2024",
                ),
            ),
        ],
        relatos=[
            DossierRelato(
                relato_id="r_01",
                comunidade="r/KitchenConfidential",
                autor="u/linecook_ny",
                relato=Relato(
                    url="https://www.reddit.com/r/KitchenConfidential/comments/abc123/fish_labels/",
                    capturado_em="2026-12-01T14:20:00Z",
                    citacao_literal="Half the boxes arrived already filleted with generic white labels.",
                ),
            )
        ],
        autoridades=[
            DossierAutoridade(
                autoridade_id="a_01",
                autoridade=Autoridade(
                    nome="Dr. Elena Vance",
                    cargo_ou_instituicao="Marine Biology Professor, UC Davis",
                ),
                citacao_ou_tese="Once skin and head are removed, only DNA barcoding confirms species.",
                fonte=Fonte(
                    nome="Journal of Marine Policy",
                    data="2024-09-01",
                    url_ou_doi="10.1016/j.marpol.2024.106123",
                ),
            )
        ],
        empresas_citadas=["Acme Seafood"],
    )


def _sample_outline() -> Outline:
    return Outline(
        tema="Fraude de rotulagem de peixes nos EUA",
        idioma="en-US",
        perfil="US",
        concretude="fisico",
        title="The $48 White Fish Illusion",
        hook=HookLadder(
            prop_ou_cena="A $48/kg snapper label on an ordinary supermarket counter.",
            documento_prova="Oceana DNA testing report showing 33% mislabeling.",
            autoridade_escala="UC Davis marine biologists confirm visual inspection fails.",
            paradoxo="You pay luxury prices for one of the cheapest farmed fish on Earth.",
            perguntas_centrais=[
                "How does cheap tilapia become $48 snapper?",
                "Who actually pockets the difference?",
            ],
            central_questions_target_s=50.0,
        ),
        chapters=[
            OutlineChapter(
                chapter_id="ch_01",
                title="Why every white fillet looks the same",
                foco="Escala e mecanismo de substituição na cadeia de distribuição.",
            ),
            OutlineChapter(
                chapter_id="ch_02",
                title="The $12 to $48 paper trail",
                foco="Catálogo de casos com reversão (quando não é fraude intencional).",
                has_reversal=True,
            ),
            OutlineChapter(
                chapter_id="ch_03",
                title="The one test nobody wants to pay for",
                foco="Defesa, rastreabilidade por DNA e contraste final.",
            ),
        ],
        cta_slot=OutlineCtaSlot(
            target_pct=42.0,
            after_chapter_id="ch_01",
            open_loop_hook="Wait until you see what happens inside high-end sushi bars.",
            bridge_topic="Watch our investigation on olive oil adulteration next.",
        ),
        fechamento=OutlineClosing(
            contraste_final="A barcode tracks a $2 soda across 5 countries, not a $48 fillet.",
            pergunta_comentarios="Would you pay $3 more for DNA-verified seafood?",
            ponte_proximo_video="Next: how extra virgin olive oil fails the same test.",
        ),
    )


def _sample_valid_script(*, directed: bool = True) -> VideoScript:
    return VideoScript(
        script_id="vid_seafood_001",
        title="The $48 White Fish Illusion",
        perfil="US",
        concretude="fisico",
        hook_questions=[
            HookQuestion(
                question="How does cheap tilapia become $48 snapper?",
                beat_id="b_003",
                answer_beat_id="b_006",
            )
        ],
        chapters=[
            Chapter(
                chapter_id="ch_hook",
                kind="hook",
                title="The $48 label",
                music_mood="curious_pulse",
                beats=[
                    Beat(
                        beat_id="b_001",
                        camada_narrativa="comentario",
                        narration_text="Look at this $48-per-kilo snapper tag sitting on supermarket ice.",
                        voice_direction="curious",
                        media=BeatMedia(
                            visual_type="footage_real" if directed else "colagem_2_5d",
                            origem_url="https://assets.example.com/fish-counter.mp4",
                            credito="Reuters" if directed else "",
                            licenca="licenciado",
                            search_query_en="supermarket seafood counter fresh white fish fillets on ice" if directed else "",
                        ),
                        audio=BeatAudio(
                            duration_ms=25000,
                            sfx=[SfxEvent(file="price_pop.wav", trigger_ms=1000, volume=0.8)] if directed else [],
                        ),
                    ),
                    Beat(
                        beat_id="b_002",
                        camada_narrativa="dado",
                        narration_text="According to an Oceana study, 33% of tested US seafood samples were mislabeled.",
                        voice_direction="ironic_emphasis",
                        black_beat_after=directed,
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
                            highlight_boxes=[HighlightBox(x0=10, y0=20, x1=150, y1=35, page=1, text="33%")],
                        ),
                        audio=BeatAudio(
                            duration_ms=25000,
                            sfx=[SfxEvent(file="highlighter.wav", trigger_ms=2000, volume=0.7)] if directed else [],
                        ),
                    ),
                    Beat(
                        beat_id="b_003",
                        camada_narrativa="transicao",
                        narration_text="How does cheap tilapia become $48 snapper — and who pockets the difference?",
                        voice_direction="tense",
                        is_central_question=True,
                        is_open_loop=directed,
                        media=BeatMedia(
                            visual_type="source_callout",
                            origem_url="https://assets.example.com/hook-q.png",
                            licenca="proprio",
                        ),
                        audio=BeatAudio(
                            duration_ms=10000,
                            sfx=[SfxEvent(file="riser_hit.wav", trigger_ms=1000, volume=0.8)] if directed else [],
                        ),
                    ),
                ],
            ),
            Chapter(
                chapter_id="ch_01",
                kind="conteudo",
                title="Why every white fillet looks the same",
                music_mood="investigative_minimal",
                beats=[
                    Beat(
                        beat_id="b_004",
                        camada_narrativa="dado",
                        narration_text="According to a federal lawsuit by the DOJ, Acme Seafood relabeled 18 tons of white fish.",
                        voice_direction="calm_explanatory",
                        empresa_nomeada=True,
                        fonte=Fonte(
                            nome="US Department of Justice — Case 24-CR-109",
                            data="2025-01-10",
                            url_ou_doi="https://www.justice.gov/opa/pr/acme-seafood-2025",
                        ),
                        media=BeatMedia(
                            visual_type="footage_real",
                            origem_url="https://assets.example.com/cargo-port.mp4",
                            credito="Bloomberg" if directed else "",
                            licenca="licenciado",
                            search_query_en="commercial fishing port cold storage warehouse shipping boxes" if directed else "",
                        ),
                        audio=BeatAudio(duration_ms=15000, sfx=[]),
                    ),
                    Beat(
                        beat_id="b_005",
                        camada_narrativa="relato",
                        narration_text="A former kitchen manager wrote on Reddit that boxes arrived pre-filleted with blank tags.",
                        voice_direction="curious",
                        relato=Relato(
                            url="https://www.reddit.com/r/KitchenConfidential/comments/abc123/fish_labels/",
                            capturado_em="2026-12-01T14:20:00Z",
                            citacao_literal="Half the boxes arrived already filleted with generic white labels.",
                        ),
                        media=BeatMedia(
                            visual_type="social_card",
                            origem_url="https://assets.example.com/reddit-01.png",
                            licenca="proprio",
                        ),
                        audio=BeatAudio(
                            duration_ms=12000,
                            sfx=[SfxEvent(file="card_in.wav", trigger_ms=500, volume=0.75)] if directed else [],
                        ),
                    ),
                    Beat(
                        beat_id="b_006",
                        camada_narrativa="mecanismo",
                        narration_text="Once skin and bones disappear at the processor, wholesale margins jump 240% overnight.",
                        voice_direction="calm_explanatory",
                        media=BeatMedia(
                            visual_type="animated_chart",
                            origem_url="https://assets.example.com/margin-chart.json",
                            licenca="proprio",
                        ),
                        audio=BeatAudio(
                            duration_ms=14000,
                            sfx=[SfxEvent(file="bar_grow.wav", trigger_ms=3000, volume=0.7)] if directed else [],
                        ),
                    ),
                ],
            ),
        ],
    )


def _script_with_three_consecutive_dados() -> VideoScript:
    """Produz um roteiro inválido com 3 beats seguidos na camada 'dado'."""
    script = _sample_valid_script(directed=True)
    fonte_ok = Fonte(
        nome="NOAA Fisheries Market Report",
        data="2024-11-20",
        url_ou_doi="https://www.fisheries.noaa.gov/report-2024",
    )
    extra_dado_1 = Beat(
        beat_id="b_004a",
        camada_narrativa="dado",
        narration_text="NOAA data shows wholesale margins reach 240% on swapped white fillets.",
        fonte=fonte_ok,
        media=BeatMedia(visual_type="source_callout", origem_url="https://assets.example.com/d1.png", licenca="proprio"),
        audio=BeatAudio(duration_ms=10000),
    )
    extra_dado_2 = Beat(
        beat_id="b_004b",
        camada_narrativa="dado",
        narration_text="FDA inspections cover fewer than 2% of imported seafood shipments.",
        fonte=fonte_ok,
        media=BeatMedia(visual_type="source_callout", origem_url="https://assets.example.com/d2.png", licenca="proprio"),
        audio=BeatAudio(duration_ms=10000),
    )
    # b_004 (dado) + b_004a (dado) + b_004b (dado) = 3 dados seguidos!
    script.chapters[1].beats = [
        script.chapters[1].beats[0],
        extra_dado_1,
        extra_dado_2,
        *script.chapters[1].beats[1:],
    ]
    return script


class FakePipelineLLM:
    """Mock determinístico de StructuredLLMClient que registra todas as chamadas por agente."""

    def __init__(
        self,
        *,
        fail_first_with_3_dados: bool = False,
        fail_forever_with_3_dados: bool = False,
        fail_director_sfx_once: bool = False,
    ) -> None:
        self.fail_first_with_3_dados = fail_first_with_3_dados
        self.fail_forever_with_3_dados = fail_forever_with_3_dados
        self.fail_director_sfx_once = fail_director_sfx_once
        self.calls: list[dict[str, Any]] = []

    def generate_structured(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        response_model: type[T],
        temperature: float = 0.2,
        agent_name: str = "",
    ) -> T:
        self.calls.append(
            {
                "agent_name": agent_name,
                "response_model": response_model.__name__,
                "user_prompt": user_prompt,
            }
        )

        if agent_name == "researcher":
            return _sample_dossier()  # type: ignore[return-value]

        if agent_name == "architect":
            return _sample_outline()  # type: ignore[return-value]

        if agent_name == "scriptwriter":
            if self.fail_first_with_3_dados or self.fail_forever_with_3_dados:
                return _script_with_three_consecutive_dados()  # type: ignore[return-value]
            return _sample_valid_script(directed=False)  # type: ignore[return-value]

        if agent_name == "director":
            if self.fail_first_with_3_dados or self.fail_forever_with_3_dados:
                return _script_with_three_consecutive_dados()  # type: ignore[return-value]
            script = _sample_valid_script(directed=True)
            if self.fail_director_sfx_once:
                script.chapters[0].beats[0].audio.sfx = [
                    SfxEvent(file="pop1.wav", trigger_ms=1000, volume=0.8),
                    SfxEvent(file="pop2.wav", trigger_ms=2200, volume=0.8),
                ]
            return script  # type: ignore[return-value]

        if agent_name == "scriptwriter_repair":
            if self.fail_forever_with_3_dados:
                return _script_with_three_consecutive_dados()  # type: ignore[return-value]
            # Corrige os 3 dados seguidos retornando roteiro válido
            return _sample_valid_script(directed=True)  # type: ignore[return-value]

        if agent_name == "director_repair":
            return _sample_valid_script(directed=True)  # type: ignore[return-value]

        raise AssertionError(f"Agente inesperado no mock: {agent_name}")


def test_full_pipeline_happy_path_and_artifact_export(tmp_path: Path) -> None:
    """Valida fluxo completo: dossier -> outline -> script -> director -> validate_script() == True."""
    mock_llm = FakePipelineLLM()
    orchestrator = ScriptOrchestrator(mock_llm)

    result = orchestrator.run(
        tema="Fraude de rotulagem de peixes nos EUA",
        idioma="en-US",
        concretude="fisico",
        output_dir=tmp_path,
    )

    assert result.validation.valid is True
    assert result.validation.errors == []
    assert result.attempts_used == 1
    assert result.repair_history == []
    assert validate_script(result.script).valid is True

    # Verifica ordem exata dos 4 agentes
    called_agents = [c["agent_name"] for c in mock_llm.calls]
    assert called_agents == ["researcher", "architect", "scriptwriter", "director"]

    # Verifica que footage_real recebeu search_query_en em inglês
    footage_beats = [
        b
        for ch in result.script.chapters
        for b in ch.beats
        if b.media.visual_type == "footage_real"
    ]
    assert len(footage_beats) >= 2
    assert all(b.media.search_query_en.strip() for b in footage_beats)

    # Verifica arquivos JSON persistidos
    assert (tmp_path / "dossier.json").exists()
    assert (tmp_path / "outline.json").exists()
    assert (tmp_path / "script.json").exists()


def test_self_correction_loop_repairs_three_consecutive_dados() -> None:
    """Quando o mock retorna 3 dados seguidos na 1ª tentativa, o orquestrador
    envia apenas os erros ao scriptwriter e a 2ª tentativa passa limpo no validador."""
    mock_llm = FakePipelineLLM(fail_first_with_3_dados=True)
    orchestrator = ScriptOrchestrator(mock_llm)

    result = orchestrator.run(
        tema="Fraude de rotulagem de peixes nos EUA",
        idioma="en-US",
        concretude="fisico",
        max_repair_attempts=3,
    )

    assert result.validation.valid is True
    assert result.validation.errors == []
    assert result.attempts_used == 2
    assert len(result.repair_history) == 1
    assert result.repair_history[0].routed_to == ["scriptwriter"]
    assert "NARRATIVE_SANDWICH_STREAK" in result.repair_history[0].error_codes

    # Confirma que o prompt enviado ao scriptwriter_repair contém o erro específico
    repair_calls = [c for c in mock_llm.calls if c["agent_name"] == "scriptwriter_repair"]
    assert len(repair_calls) == 1
    assert "NARRATIVE_SANDWICH_STREAK" in repair_calls[0]["user_prompt"]


def test_self_correction_routes_sfx_error_to_director() -> None:
    """Erros de economia de SFX devem ser roteados exclusivamente ao director_repair."""
    mock_llm = FakePipelineLLM(fail_director_sfx_once=True)
    orchestrator = ScriptOrchestrator(mock_llm)

    result = orchestrator.run(
        tema="Fraude de rotulagem de peixes nos EUA",
        idioma="en-US",
        concretude="fisico",
    )

    assert result.validation.valid is True
    assert len(result.repair_history) == 1
    assert result.repair_history[0].routed_to == ["director"]
    assert result.repair_history[0].error_codes == ["SFX_RATE_LIMIT_EXCEEDED"]
    assert not any(c["agent_name"] == "scriptwriter_repair" for c in mock_llm.calls)


def test_self_correction_stops_after_max_3_attempts() -> None:
    """Se os erros persistirem, o loop para após exatamente 3 tentativas de correção."""
    mock_llm = FakePipelineLLM(fail_forever_with_3_dados=True)
    orchestrator = ScriptOrchestrator(mock_llm)

    result = orchestrator.run(
        tema="Fraude de rotulagem de peixes nos EUA",
        idioma="en-US",
        concretude="fisico",
        max_repair_attempts=3,
    )

    assert result.validation.valid is False
    assert len(result.repair_history) == 3
    assert result.attempts_used == 4


def test_fastapi_generate_endpoint_success_and_repair() -> None:
    """Valida POST /api/v1/scripts/generate com LLM mockado (incluindo auto-correção)."""
    mock_llm = FakePipelineLLM(fail_first_with_3_dados=True)
    app.dependency_overrides[get_llm_client] = lambda: mock_llm
    try:
        client = TestClient(app)
        resp = client.post(
            "/api/v1/scripts/generate",
            json={
                "tema": "Fraude de rotulagem de peixes nos EUA",
                "idioma": "en-US",
                "concretude": "fisico",
                "max_repair_attempts": 3,
            },
        )
    finally:
        app.dependency_overrides.clear()

    assert resp.status_code == 200
    body = resp.json()
    assert body["validation"]["valid"] is True
    assert body["attempts_used"] == 2
    assert body["repair_history"][0]["routed_to"] == ["scriptwriter"]


def test_fastapi_generate_endpoint_returns_422_when_unrepairable() -> None:
    mock_llm = FakePipelineLLM(fail_forever_with_3_dados=True)
    app.dependency_overrides[get_llm_client] = lambda: mock_llm
    try:
        client = TestClient(app)
        resp = client.post(
            "/api/v1/scripts/generate",
            json={
                "tema": "Fraude de rotulagem de peixes nos EUA",
                "idioma": "en-US",
                "concretude": "fisico",
                "max_repair_attempts": 3,
            },
        )
    finally:
        app.dependency_overrides.clear()

    assert resp.status_code == 422
    detail = resp.json()["detail"]
    assert len(detail["repair_history"]) == 3
    assert any(e["code"] == "NARRATIVE_SANDWICH_STREAK" for e in detail["errors"])


def test_unified_llm_client_structured_outputs_openrouter_and_gemini() -> None:
    """Garante que UnifiedLLMClient envia JSON Schema corretamente para OpenRouter e Gemini."""
    dossier_json = _sample_dossier().model_dump_json()

    # 1. OpenRouter
    captured_or: dict[str, Any] = {}

    def openrouter_handler(request: httpx.Request) -> httpx.Response:
        captured_or["url"] = str(request.url)
        captured_or["body"] = json.loads(request.content)
        return httpx.Response(
            200,
            json={"choices": [{"message": {"content": dossier_json}}]},
        )

    or_client = UnifiedLLMClient(
        provider="openrouter",
        api_key="test-or-key",
        model="google/gemini-2.5-flash",
        http_client=httpx.Client(transport=httpx.MockTransport(openrouter_handler)),
    )
    out_or = or_client.generate_structured(
        system_prompt="sys",
        user_prompt="usr",
        response_model=Dossier,
        agent_name="researcher",
    )
    assert out_or.tema == _sample_dossier().tema
    assert captured_or["body"]["response_format"]["type"] == "json_schema"
    assert captured_or["body"]["response_format"]["json_schema"]["name"] == "Dossier"

    # 2. Gemini API
    captured_gm: dict[str, Any] = {}

    def gemini_handler(request: httpx.Request) -> httpx.Response:
        captured_gm["url"] = str(request.url)
        captured_gm["body"] = json.loads(request.content)
        return httpx.Response(
            200,
            json={"candidates": [{"content": {"parts": [{"text": dossier_json}]}}]},
        )

    gm_client = UnifiedLLMClient(
        provider="gemini",
        api_key="test-gm-key",
        model="gemini-2.5-flash",
        http_client=httpx.Client(transport=httpx.MockTransport(gemini_handler)),
    )
    out_gm = gm_client.generate_structured(
        system_prompt="sys",
        user_prompt="usr",
        response_model=Dossier,
        agent_name="researcher",
    )
    assert out_gm.perfil == "US"
    assert captured_gm["body"]["generationConfig"]["responseMimeType"] == "application/json"
    assert "responseJsonSchema" in captured_gm["body"]["generationConfig"]
