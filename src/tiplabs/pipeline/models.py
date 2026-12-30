"""Modelos Pydantic do pipeline 'link -> vídeo' (TipLabs 2.0)."""

from __future__ import annotations

from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict, Field

from tiplabs.schemas import CamadaNarrativa, Claim, PerfilCanal, VisualType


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


class ReferenceVideo(BaseModel):
    """Artefato da Etapa 1 (`referencia.json`). Transcrição serve SÓ para extrair estrutura."""

    model_config = ConfigDict(extra="forbid")

    url: str
    video_id: str
    title: str
    channel: str = ""
    duration_s: float = Field(default=0.0, ge=0.0)
    view_count: Optional[int] = None
    thumbnail_url: str = ""
    upload_date: str = ""
    language_detected: str = ""
    chapters: list[ReferenceChapter] = Field(default_factory=list)
    transcript_segments: list[ReferenceTranscriptSegment] = Field(default_factory=list)
    transcript_text: str = ""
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


class SkeletonBeatPlan(BaseModel):
    model_config = ConfigDict(extra="forbid")

    beat_id: str = Field(..., min_length=1)
    funcao: str = Field(..., min_length=3)
    camada_narrativa: CamadaNarrativa
    visual_pretendido: VisualType
    claim_ids: list[str] = Field(default_factory=list)
    is_open_loop: bool = False
    is_central_question: bool = False
    black_beat_after: bool = False


class SkeletonChapterPlan(BaseModel):
    model_config = ConfigDict(extra="forbid")

    chapter_id: str
    kind: Literal["hook", "conteudo", "cta_ponte", "fechamento"]
    title: str
    target_duration_s: int = Field(default=60, ge=15)
    beats: list[SkeletonBeatPlan] = Field(default_factory=list)


class SkeletonReport(BaseModel):
    """Artefato da Etapa 3 (`esqueleto.md` + `esqueleto.json`) — PORTÃO 2."""

    model_config = ConfigDict(extra="forbid")

    perfil: PerfilCanal
    idioma: str
    selected_title: str
    mechanism_one_sentence: str = Field(..., min_length=15)
    mechanism_exists_in_target_country: bool = True
    country_applicability_notes: str = ""
    cta_position_pct: float = Field(default=42.0, ge=0.0, le=100.0)
    target_total_minutes: float = Field(default=13.0, ge=1.0, le=30.0)
    chapters: list[SkeletonChapterPlan] = Field(default_factory=list)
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
