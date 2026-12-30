"""Modelos Pydantic do pipeline 'link -> vídeo' (TipLabs 2.0)."""

from __future__ import annotations

from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict, Field

from tiplabs.schemas import CamadaNarrativa, Claim, PerfilCanal, VisualType

SceneVisualType = Literal[
    "prop",
    "documento",
    "grafico",
    "footage",
    "retrato",
    "mapa",
    "relato",
    "pergunta",
]

SceneNarrativeFunction = Literal[
    "anomalia",
    "escala",
    "mecanismo",
    "caso",
    "autoridade",
    "defesa",
    "consequencia",
    "CTA",
    "ponte",
]

SwapSlotType = Literal[
    "pais",
    "empresa",
    "produto",
    "preco",
    "lei",
    "fonte",
    "relato",
]


class ReferenceChapter(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str
    start_s: float = Field(..., ge=0.0)
    end_s: float = Field(..., ge=0.0)


class ReferenceTranscriptSegment(BaseModel):
    model_config = ConfigDict(extra="forbid")

    start_s: float = Field(..., ge=0.0)
    end_s: float = Field(..., ge=0.0)
    text: str


class ClassifiedScene(BaseModel):
    """Cena detectada (TransNetV2 / PySceneDetect) com frame-chave, OCR local (RapidOCR) e classificação."""

    model_config = ConfigDict(extra="forbid")

    scene_index: int = Field(..., ge=0)
    start_s: float = Field(..., ge=0.0)
    end_s: float = Field(..., ge=0.0)
    duration_s: float = Field(..., ge=0.0)
    keyframe_path: str = ""
    ocr_text: str = ""
    transcript_excerpt: str = ""
    visual_type: SceneVisualType
    narrative_function: SceneNarrativeFunction
    visual_summary: str = ""
    classification_source: Literal["rapidocr_local", "gemini_vision"] = "rapidocr_local"


class FingerprintChapter(BaseModel):
    model_config = ConfigDict(extra="forbid")

    chapter_id: str
    title: str
    function: str
    start_s: float = Field(..., ge=0.0)
    end_s: float = Field(..., ge=0.0)
    target_duration_s: int = Field(..., ge=1)


class FingerprintBeat(BaseModel):
    model_config = ConfigDict(extra="forbid")

    order: int = Field(..., ge=1)
    beat_id: str
    chapter_id: str
    narrative_function: SceneNarrativeFunction
    visual_type: SceneVisualType
    start_s: float = Field(..., ge=0.0)
    end_s: float = Field(..., ge=0.0)
    duration_s: float = Field(..., ge=0.0)
    is_central_question: bool = False
    is_open_loop: bool = False
    is_cta: bool = False
    structural_role: str = ""


class RhythmMetrics(BaseModel):
    model_config = ConfigDict(extra="forbid")

    shot_detector_engine: str = "pyscenedetect"
    total_scenes_detected: int = Field(default=0, ge=0)
    scenes_classified: int = Field(default=0, ge=0)
    avg_visual_change_s: float = Field(default=0.0, ge=0.0)
    pct_footage: float = Field(default=0.0, ge=0.0, le=100.0)
    pct_grafico_documento: float = Field(default=0.0, ge=0.0, le=100.0)
    visual_type_distribution: dict[str, float] = Field(default_factory=dict)
    central_questions_position_s: Optional[float] = None
    cta_position_pct: Optional[float] = None
    open_loop_positions_s: list[float] = Field(default_factory=list)
    semantic_chapter_boundaries_s: list[float] = Field(default_factory=list)


class SwapSlot(BaseModel):
    """Slot do vídeo de referência a trocar pelo equivalente real no país-alvo."""

    model_config = ConfigDict(extra="forbid")

    slot_id: str
    slot_type: SwapSlotType
    original_reference_value: str
    target_country_question: str
    beat_ids: list[str] = Field(default_factory=list)


class StructuralFingerprint(BaseModel):
    """Etapa 2: Impressão digital estrutural extraída do vídeo de referência."""

    model_config = ConfigDict(extra="forbid")

    topic_domain: str
    core_mechanism_reference: str
    chapters: list[FingerprintChapter] = Field(default_factory=list)
    beats: list[FingerprintBeat] = Field(default_factory=list)
    rhythm: RhythmMetrics = Field(default_factory=RhythmMetrics)
    slots_to_swap: list[SwapSlot] = Field(default_factory=list)


class ReferenceVideo(BaseModel):
    """Artefato das Etapas 1 e 2 (`referencia.json`). Transcrição serve SÓ para extrair estrutura."""

    model_config = ConfigDict(extra="forbid")

    url: str
    video_id: str
    title: str
    channel: str = ""
    duration_s: float = Field(default=0.0, ge=0.0)
    view_count: Optional[int] = None
    thumbnail_url: str = ""
    thumbnail_local_path: str = ""
    upload_date: str = ""
    language_detected: str = ""
    chapters: list[ReferenceChapter] = Field(default_factory=list)
    transcript_segments: list[ReferenceTranscriptSegment] = Field(default_factory=list)
    transcript_text: str = ""
    proxy_video_path: str = ""
    contact_sheet_paths: list[str] = Field(default_factory=list)
    scenes: list[ClassifiedScene] = Field(default_factory=list)
    structural_fingerprint: Optional[StructuralFingerprint] = None
    ingested_at: str = ""
    transcription_engine: str = "faster-whisper"


class PackagingOption(BaseModel):
    model_config = ConfigDict(extra="forbid")

    option_id: int = Field(..., ge=1, le=3)
    title: str = Field(..., min_length=5)
    thumbnail_text: str = Field(..., min_length=1, description="1–2 palavras de impacto para a thumbnail")
    promise: str = Field(..., min_length=10)
    angle: str = ""


class PackagingReport(BaseModel):
    """Artefato da Etapa 2 (`packaging.md` + `packaging.json`) — PORTÃO 1."""

    model_config = ConfigDict(extra="forbid")

    perfil: PerfilCanal
    idioma: str
    reference_title: str
    reference_thumbnail_url: str = ""
    options: list[PackagingOption] = Field(..., min_length=3, max_length=3)
    selected_option_id: Optional[int] = Field(default=None, ge=1, le=3)


class ClaimToVerify(BaseModel):
    model_config = ConfigDict(extra="forbid")

    claim_id: str = Field(..., min_length=1)
    afirmacao_alvo: str = Field(..., min_length=5)
    tipo_fonte_primaria: str = Field(
        ...,
        description="Ex.: órgão regulador (FTC/EC/SEC), loja americana oficial, relatório anual, estudo revisado (NUNCA Wikipedia)",
    )
    suggested_url_or_query: str = ""
    requires_screenshot: bool = False
    beat_ids: list[str] = Field(default_factory=list)


class SlotAdaptation(BaseModel):
    """Registro de espelhamento de um slot da referência para o país-alvo (Método Malandro)."""

    model_config = ConfigDict(extra="forbid")

    slot_id: str
    slot_type: SwapSlotType
    original_reference_value: str
    target_country_value: str = ""
    status: Literal["swapped", "adapted", "cut"] = "swapped"
    claim_id: Optional[str] = None
    notes: str = ""


class SkeletonBeatPlan(BaseModel):
    model_config = ConfigDict(extra="forbid")

    beat_id: str = Field(..., min_length=1)
    funcao: str = Field(..., min_length=3)
    narrative_function: Optional[SceneNarrativeFunction] = None
    camada_narrativa: CamadaNarrativa
    visual_pretendido: VisualType
    target_duration_s: int = Field(default=15, ge=3)
    claim_ids: list[str] = Field(default_factory=list)
    slot_ids: list[str] = Field(default_factory=list)
    is_open_loop: bool = False
    is_central_question: bool = False
    black_beat_after: bool = False


class SkeletonChapterPlan(BaseModel):
    model_config = ConfigDict(extra="forbid")

    chapter_id: str
    kind: Literal["hook", "conteudo", "cta_ponte", "fechamento"]
    title: str
    target_duration_s: int = Field(default=60, ge=15)
    beats: list[SkeletonBeatPlan] = Field(..., min_length=1)


class SkeletonReport(BaseModel):
    """Artefato da Etapa 3 (`esqueleto.md` + `esqueleto.json`) — PORTÃO 2."""

    model_config = ConfigDict(extra="forbid")

    perfil: PerfilCanal
    idioma: str
    selected_title: str
    topic_domain: str = ""
    mechanism_one_sentence: str = Field(..., min_length=15)
    mechanism_exists_in_target_country: bool = True
    country_applicability_notes: str = ""
    cta_position_pct: float = Field(default=42.0, ge=0.0, le=100.0)
    target_total_minutes: float = Field(default=13.0, ge=1.0, le=30.0)
    mirror_rhythm_summary: str = ""
    chapters: list[SkeletonChapterPlan] = Field(default_factory=list)
    slot_adaptations: list[SlotAdaptation] = Field(default_factory=list)
    claims_to_verify: list[ClaimToVerify] = Field(default_factory=list)


class CutClaimEntry(BaseModel):
    model_config = ConfigDict(extra="forbid")

    claim_id: str
    afirmacao_alvo: str
    reason: str
    cut_beat_ids: list[str] = Field(default_factory=list)


class LeanDossierReport(BaseModel):
    """Artefato da Etapa 4 (`dossier.json`): verifica SOMENTE as claims do esqueleto."""

    model_config = ConfigDict(extra="forbid")

    perfil: PerfilCanal
    idioma: str
    verified_claims: list[Claim] = Field(default_factory=list)
    cut_claims: list[CutClaimEntry] = Field(default_factory=list)
    screenshots_captured: dict[str, str] = Field(default_factory=dict)


class PipelineRunResult(BaseModel):
    """Retorno estruturado da execução do comando `tiplabs novo`."""

    model_config = ConfigDict(extra="forbid")

    project_dir: str
    stopped_at: Literal[
        "PORTAO_1_PACKAGING",
        "PORTAO_2_ESQUELETO",
        "MECANISMO_INEXISTENTE_NO_PAIS",
        "PORTAO_3_BEAT_TABLE",
        "ENTREGUE",
    ]
    message: str
    artifacts: dict[str, str] = Field(default_factory=dict)
