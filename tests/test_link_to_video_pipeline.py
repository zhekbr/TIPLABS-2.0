"""Testes automatizados do pipeline 'link -> vídeo' (TipLabs 2.0) e trava anti-cópia de 8 palavras."""

from __future__ import annotations

from pathlib import Path
from typing import TypeVar

import pytest
from pydantic import BaseModel

from tiplabs.pipeline.link_to_video import LinkToVideoPipeline, _BeatTableLLMOutput, _BeatTableRow
from tiplabs.pipeline.models import (
    ClaimToVerify,
    PackagingOption,
    PackagingReport,
    ReferenceChapter,
    ReferenceTranscriptSegment,
    ReferenceVideo,
    SkeletonBeatPlan,
    SkeletonChapterPlan,
    SkeletonReport,
)
from tiplabs.schemas import Beat, Chapter, VideoScript
from tiplabs.validator import validate_script

T = TypeVar("T", bound=BaseModel)


def test_validator_blocks_literal_ngram_above_8_words_from_reference() -> None:
    """Nenhuma frase literal (> 8 palavras) da transcrição de referência pode entrar no roteiro."""
    ref_transcript = (
        "In this video we investigate why one European eyewear conglomerate controls "
        "dozens of competing brands across American shopping malls every single day."
    )
    beat_copy = Beat(
        beat_id="b_copy",
        camada_narrativa="comentario",
        # 10 palavras literais copiadas da referência
        narration_text=(
            "Look closely: why one European eyewear conglomerate controls dozens of competing brands "
            "at the mall."
        ),
    )
    script = VideoScript(
        script_id="copy_test",
        title="Eyewear US",
        perfil="US",
        chapters=[Chapter(chapter_id="hook", kind="hook", title="Hook", beats=[beat_copy])],
    )
    res_bad = validate_script(script, reference_transcript=ref_transcript, max_literal_ngram=8)
    assert not res_bad.valid
    assert any(e.code == "REFERENCE_NGRAM_COPY_DETECTED" and e.beat_id == "b_copy" for e in res_bad.errors)

    # Texto original (sem n-grama de 9+ palavras da referência) passa limpo nessa trava
    script.chapters[0].beats[0].narration_text = (
        "A Ray-Ban Clubmaster with lenses costs $280 on Eyeglasses.com while a base frame on Zenni starts at $19.95."
    )
    res_ok = validate_script(script, reference_transcript=ref_transcript, max_literal_ngram=8)
    assert not any(e.code == "REFERENCE_NGRAM_COPY_DETECTED" for e in res_ok.errors)


class _MockPipelineLLM:
    def __init__(self, *, mechanism_exists: bool = True) -> None:
        self.mechanism_exists = mechanism_exists
        self.calls: list[str] = []

    def generate_structured(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        response_model: type[T],
        temperature: float = 0.2,
        agent_name: str = "",
    ) -> T:
        self.calls.append(agent_name)
        if response_model is PackagingReport:
            return PackagingReport(  # type: ignore[return-value]
                perfil="US",
                idioma="en-US",
                reference_title="Por que seus óculos são tão caros?",
                options=[
                    PackagingOption(
                        option_id=1,
                        title="Why Your Ray-Bans Cost $280 in America",
                        thumbnail_text="14X MARKUP",
                        promise="Expose how one vertical merger controls frames, lenses, and retail prices.",
                        angle="Price shock + EU/US antitrust record",
                    ),
                    PackagingOption(
                        option_id=2,
                        title="The $280 Eyewear Illusion: One Company Behind the Wall",
                        thumbnail_text="ONE OWNER",
                        promise="Show how competing optical brands trace back to a single merger.",
                        angle="Illusion of choice",
                    ),
                    PackagingOption(
                        option_id=3,
                        title="How One Merger Locked U.S. Eyeglass Prices",
                        thumbnail_text="MONOPOLY",
                        promise="Trace the 2018 EssilorLuxottica deal from Brussels to Washington.",
                        angle="Regulatory investigation",
                    ),
                ],
            )
        if response_model is SkeletonReport:
            return SkeletonReport(  # type: ignore[return-value]
                perfil="US",
                idioma="en-US",
                selected_title="Why Your Ray-Bans Cost $280 in America",
                mechanism_one_sentence="Vertical integration of lens manufacturing, frame licensing, and retail chains allows a single conglomerate to anchor high U.S. eyewear prices.",
                mechanism_exists_in_target_country=self.mechanism_exists,
                country_applicability_notes=(
                    "Fully applicable in the U.S. via EssilorLuxottica retail & online pricing."
                    if self.mechanism_exists
                    else "Mechanism does not exist in target country."
                ),
                cta_position_pct=42.0,
                target_total_minutes=13.0,
                chapters=[
                    SkeletonChapterPlan(
                        chapter_id="hook",
                        kind="hook",
                        title="The $280 vs $19.95 Gap",
                        target_duration_s=65,
                        beats=[
                            SkeletonBeatPlan(
                                beat_id="b_001",
                                funcao="Prop concreto + choque de preço em 15s",
                                camada_narrativa="comentario",
                                visual_pretendido="colagem_2_5d",
                                claim_ids=["claim_price_luxury_us"],
                            ),
                            SkeletonBeatPlan(
                                beat_id="b_002",
                                funcao="Documento primário da fusão",
                                camada_narrativa="dado",
                                visual_pretendido="pdf_academico",
                                claim_ids=["claim_ec_merger_2018"],
                                black_beat_after=True,
                            ),
                            SkeletonBeatPlan(
                                beat_id="b_003",
                                funcao="Perguntas centrais após Black Beat",
                                camada_narrativa="transicao",
                                visual_pretendido="source_callout",
                                is_open_loop=True,
                                is_central_question=True,
                            ),
                        ],
                    )
                ],
                claims_to_verify=[
                    ClaimToVerify(
                        claim_id="claim_ec_merger_2018",
                        afirmacao_alvo="European Commission approved Essilor-Luxottica merger in 2018",
                        tipo_fonte_primaria="European Commission Press Release IP/18/1442",
                        suggested_url_or_query="https://ec.europa.eu/commission/presscorner/detail/en/ip_18_1442",
                        requires_screenshot=True,
                        beat_ids=["b_002"],
                    )
                ],
            )
        if response_model is _BeatTableLLMOutput:
            return _BeatTableLLMOutput(  # type: ignore[return-value]
                title="Why Your Ray-Bans Cost $280 in America",
                beats=[
                    _BeatTableRow(
                        beat_id=f"b_00{i}",
                        chapter_id="hook",
                        camada_narrativa="comentario" if i % 2 else "dado",
                        fala=f"Original documentary sentence number {i} built from verified U.S. pricing.",
                        visual_pretendido="colagem_2_5d",
                    )
                    for i in range(1, 6)
                ],
            )
        raise AssertionError(f"Unexpected model {response_model}")


def _fake_ingest(url: str, work_dir: Path) -> ReferenceVideo:
    return ReferenceVideo(
        url=url,
        video_id="J_E1fm4AcNw",
        title="Por que seus óculos são tão caros?",
        channel="Elementar",
        duration_s=840.0,
        view_count=1200000,
        thumbnail_url="https://i.ytimg.com/vi/J_E1fm4AcNw/maxresdefault.jpg",
        chapters=[ReferenceChapter(title="Introdução", start_s=0.0, end_s=75.0)],
        transcript_segments=[
            ReferenceTranscriptSegment(start_s=0.0, end_s=5.0, text="Pegue um par de óculos na vitrine.")
        ],
        transcript_text="Pegue um par de óculos na vitrine e veja o preço.",
    )


def test_link_to_video_stops_at_gate1_gate2_and_missing_mechanism(tmp_path: Path) -> None:
    """Pipeline grava artefatos versionados e PARA nos Portões 1 e 2 sem nunca renderizar."""
    production_called = False

    def _never_run_prod(project_dir: Path, work_dir: Path) -> dict:
        nonlocal production_called
        production_called = True
        return {}

    llm = _MockPipelineLLM(mechanism_exists=True)
    pipe = LinkToVideoPipeline(
        projects_root=tmp_path / "projects",
        output_root=tmp_path / "output",
        llm_client=llm,
        ingest_fn=_fake_ingest,
        production_fn=_never_run_prod,
    )

    # 1. Sem aprovação -> para no PORTÃO 1 (Packaging)
    r1 = pipe.run("https://www.youtube.com/watch?v=J_E1fm4AcNw", perfil_raw="US", idioma_arg="en")
    assert r1.stopped_at == "PORTAO_1_PACKAGING"
    assert (Path(r1.project_dir) / "referencia.json").exists()
    assert (Path(r1.project_dir) / "packaging.md").exists()
    assert not (Path(r1.project_dir) / "esqueleto.md").exists()
    assert not production_called

    # 2. Aprovando PORTÃO 1 com opção 1 -> gera esqueleto e PARA no PORTÃO 2
    r2 = pipe.run(
        "https://www.youtube.com/watch?v=J_E1fm4AcNw",
        perfil_raw="US",
        idioma_arg="en",
        selected_option=1,
        approved_gate=1,
    )
    assert r2.stopped_at == "PORTAO_2_ESQUELETO"
    assert (Path(r2.project_dir) / "esqueleto.md").exists()
    assert not (Path(r2.project_dir) / "dossier.json").exists()
    assert not production_called

    # 3. Se mecanismo não existir no país-alvo -> PARA e reporta MECANISMO_INEXISTENTE_NO_PAIS
    pipe_missing = LinkToVideoPipeline(
        projects_root=tmp_path / "projects_missing",
        output_root=tmp_path / "output_missing",
        llm_client=_MockPipelineLLM(mechanism_exists=False),
        ingest_fn=_fake_ingest,
        production_fn=_never_run_prod,
    )
    r3 = pipe_missing.run(
        "https://www.youtube.com/watch?v=J_E1fm4AcNw",
        perfil_raw="US",
        idioma_arg="en",
        selected_option=1,
        approved_gate=1,
    )
    assert r3.stopped_at == "MECANISMO_INEXISTENTE_NO_PAIS"
    assert not production_called


def test_rhythm_metrics_and_skeleton_anticopy_and_slot_mirror(tmp_path: Path) -> None:
    """Valida métricas de ritmo da Impressão Digital, trava anti-cópia (>8 palavras) no Esqueleto
    e renderização de slots trocados/cortados no `esqueleto.md`."""
    from tiplabs.pipeline.models import (
        ClassifiedScene,
        FingerprintBeat,
        FingerprintChapter,
        SlotAdaptation,
        StructuralFingerprint,
        SwapSlot,
    )
    from tiplabs.pipeline.reference_analyzer import compute_rhythm_metrics

    scenes = [
        ClassifiedScene(scene_index=0, start_s=0.0, end_s=8.0, duration_s=8.0, visual_type="prop", narrative_function="anomalia"),
        ClassifiedScene(scene_index=1, start_s=8.0, end_s=18.0, duration_s=10.0, visual_type="documento", narrative_function="escala"),
        ClassifiedScene(scene_index=2, start_s=18.0, end_s=32.0, duration_s=14.0, visual_type="footage", narrative_function="mecanismo"),
        ClassifiedScene(scene_index=3, start_s=32.0, end_s=50.0, duration_s=18.0, visual_type="grafico", narrative_function="caso"),
        ClassifiedScene(scene_index=4, start_s=50.0, end_s=62.0, duration_s=12.0, visual_type="pergunta", narrative_function="ponte"),
    ]
    beats = [
        FingerprintBeat(order=1, beat_id="rb_01", chapter_id="hook", narrative_function="anomalia", visual_type="prop", start_s=0.0, end_s=8.0, duration_s=8.0),
        FingerprintBeat(order=2, beat_id="rb_02", chapter_id="hook", narrative_function="ponte", visual_type="pergunta", start_s=50.0, end_s=62.0, duration_s=12.0, is_central_question=True, is_open_loop=True),
        FingerprintBeat(order=3, beat_id="rb_03", chapter_id="cta", narrative_function="CTA", visual_type="footage", start_s=352.0, end_s=370.0, duration_s=18.0, is_cta=True),
    ]
    rhythm = compute_rhythm_metrics(
        duration_s=840.0,
        total_scenes_detected=120,
        classified_scenes=scenes,
        fingerprint_beats=beats,
    )
    assert rhythm.total_scenes_detected == 120
    assert rhythm.avg_visual_change_s == 7.0
    assert rhythm.pct_footage == 20.0
    assert rhythm.pct_grafico_documento == 60.0
    assert rhythm.central_questions_position_s == 50.0
    assert rhythm.cta_position_pct == 41.9

    # Trava anti-cópia (>8 palavras) deve bloquear esqueleto que copie trecho literal da referência
    copied_phrase = (
        "one single company controls almost every major pharmacy benefit manager across the entire country"
    )
    ref_with_fp = ReferenceVideo(
        url="https://www.youtube.com/watch?v=rn9_gsHFZRM",
        video_id="rn9_gsHFZRM",
        title="The New Pharmacy SCAM",
        channel="Elementar",
        duration_s=840.0,
        transcript_text=f"Intro text here. {copied_phrase}. More text after.",
        scenes=scenes,
        structural_fingerprint=StructuralFingerprint(
            topic_domain="Pharmacy Benefit Managers & Prescription Pricing",
            core_mechanism_reference="Middlemen extract rebates from drugmakers while steering patients to owned pharmacies.",
            chapters=[
                FingerprintChapter(chapter_id="hook", title="Hook", function="anomalia", start_s=0.0, end_s=62.0, target_duration_s=62),
            ],
            beats=beats,
            rhythm=rhythm,
            slots_to_swap=[
                SwapSlot(
                    slot_id="slot_1",
                    slot_type="empresa",
                    original_reference_value="Rede de farmácias BR",
                    target_country_question="Which U.S. PBM controls the largest pharmacy network?",
                    beat_ids=["b_001"],
                )
            ],
        ),
    )

    class _CopyingSkeletonLLM(_MockPipelineLLM):
        def generate_structured(self, *, system_prompt, user_prompt, response_model, temperature=0.2, agent_name=""):
            res = super().generate_structured(
                system_prompt=system_prompt,
                user_prompt=user_prompt,
                response_model=response_model,
                temperature=temperature,
                agent_name=agent_name,
            )
            if response_model is SkeletonReport:
                res.mechanism_one_sentence = f"Exposed: {copied_phrase}."
            return res

    pipe_copy = LinkToVideoPipeline(
        projects_root=tmp_path / "proj_copy",
        output_root=tmp_path / "out_copy",
        llm_client=_CopyingSkeletonLLM(),
        ingest_fn=lambda url, wd: ref_with_fp,
    )
    with pytest.raises(ValueError, match="anti-cópia"):
        pipe_copy.run(
            "https://www.youtube.com/watch?v=rn9_gsHFZRM",
            perfil_raw="US",
            idioma_arg="en",
            selected_option=1,
            approved_gate=1,
        )

    # Sem cópia literal + com slot_adaptations -> passa e renderiza tabela de slots no esqueleto.md
    class _CleanSlotLLM(_MockPipelineLLM):
        def generate_structured(self, *, system_prompt, user_prompt, response_model, temperature=0.2, agent_name=""):
            res = super().generate_structured(
                system_prompt=system_prompt,
                user_prompt=user_prompt,
                response_model=response_model,
                temperature=temperature,
                agent_name=agent_name,
            )
            if response_model is SkeletonReport:
                res.slot_adaptations = [
                    SlotAdaptation(
                        slot_id="slot_1",
                        slot_type="empresa",
                        original_reference_value="Rede de farmácias BR",
                        target_country_value="CVS Caremark / Express Scripts / OptumRx",
                        status="swapped",
                        claim_id="claim_ftc_pbm_2024",
                        notes="Verified via FTC 2024 Interim Staff Report on PBMs.",
                    )
                ]
            return res

    pipe_ok = LinkToVideoPipeline(
        projects_root=tmp_path / "proj_ok",
        output_root=tmp_path / "out_ok",
        llm_client=_CleanSlotLLM(),
        ingest_fn=lambda url, wd: ref_with_fp,
    )
    r_ok = pipe_ok.run(
        "https://www.youtube.com/watch?v=rn9_gsHFZRM",
        perfil_raw="US",
        idioma_arg="en",
        selected_option=1,
        approved_gate=1,
    )
    assert r_ok.stopped_at == "PORTAO_2_ESQUELETO"
    md_text = (Path(r_ok.project_dir) / "esqueleto.md").read_text(encoding="utf-8")
    assert "Espelhamento de Slots" in md_text
    assert "CVS Caremark / Express Scripts / OptumRx" in md_text
    assert "120 cenas detectadas" in md_text
