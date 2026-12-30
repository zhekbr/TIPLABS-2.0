"""Schemas Pydantic v2 para o DNA Elementar (PRD v2.1 — Seção 6)."""

from __future__ import annotations

from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict, Field

CamadaNarrativa = Literal[
    "dado",
    "relato",
    "autoridade",
    "comentario",
    "mecanismo",
    "transicao",
]

VoiceDirection = Literal[
    "curious",
    "ironic_emphasis",
    "tense",
    "calm_explanatory",
]

VisualType = Literal[
    "footage_real",
    "broll_stock",
    "pdf_academico",
    "colagem_2_5d",
    "source_callout",
    "social_card",
    "animated_chart",
    "map_flyto_3d",
    "documento_destaque",
    "investigation_corkboard",
    "quote_card",
    "chapter_title",
]

LicencaMidia = Literal[
    "licenciado",
    "dominio_publico",
    "cc",
    "proprio",
]

PerfilCanal = Literal["US", "BR"]
MoedaCanal = Literal["USD", "BRL"]
ConcretudeTema = Literal["fisico", "abstrato"]
ChapterKind = Literal["hook", "conteudo", "fechamento"]
ClaimVerificationStatus = Literal[
    "pending",
    "verified",
    "failed_fetch",
    "quote_not_found",
    "doi_mismatch",
]
AssetOriginKind = Literal[
    "real_footage",
    "real_photo",
    "real_document",
    "page_screenshot",
    "illustration",
]


class Fonte(BaseModel):
    model_config = ConfigDict(extra="forbid")

    nome: str = ""
    data: str = ""
    url_ou_doi: str = ""

    def is_complete(self) -> bool:
        return bool(
            self.nome.strip() and self.data.strip() and self.url_ou_doi.strip()
        )


class Relato(BaseModel):
    model_config = ConfigDict(extra="forbid")

    url: str = ""
    capturado_em: str = ""
    citacao_literal: str = ""

    def is_complete(self) -> bool:
        return bool(
            self.url.strip()
            and self.capturado_em.strip()
            and self.citacao_literal.strip()
        )


class Autoridade(BaseModel):
    model_config = ConfigDict(extra="forbid")

    nome: str = ""
    cargo_ou_instituicao: str = ""

    def is_complete(self) -> bool:
        return bool(self.nome.strip() and self.cargo_ou_instituicao.strip())


class HighlightBox(BaseModel):
    model_config = ConfigDict(extra="forbid")

    x0: float = Field(default=0.0, ge=0.0)
    y0: float = Field(default=0.0, ge=0.0)
    x1: float = Field(default=0.0, ge=0.0)
    y1: float = Field(default=0.0, ge=0.0)
    # Coordenadas normalizadas [0.0..1.0] (x, y, w, h) extraídas pelo PyMuPDF
    x: Optional[float] = Field(default=None, ge=0.0, le=1.0)
    y: Optional[float] = Field(default=None, ge=0.0, le=1.0)
    w: Optional[float] = Field(default=None, ge=0.0, le=1.0)
    h: Optional[float] = Field(default=None, ge=0.0, le=1.0)
    page: int = Field(default=1, ge=1)
    text: str = ""
    anchor_word: Optional[str] = None


class Claim(BaseModel):
    """Claim verificável do dossiê (Fase 1 — anti-fonte-falsa)."""

    model_config = ConfigDict(extra="forbid")

    claim_id: str = Field(..., min_length=1)
    afirmacao: str = Field(..., min_length=1)
    valor: Optional[float] = None
    unidade_moeda: str = ""
    fonte: Fonte
    trecho_literal: str = Field(..., min_length=1)
    capturado_em: str = ""
    status_verificacao: ClaimVerificationStatus = "pending"
    metodo_verificacao: str = ""
    erro_verificacao: Optional[str] = None
    http_status: Optional[int] = None


class MediaCandidate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    candidate_id: str = Field(..., min_length=1)
    rank: int = Field(default=1, ge=1)
    url: str = ""
    local_path: str = ""
    credito: str = ""
    licenca: LicencaMidia = "licenciado"
    start_s: Optional[float] = Field(default=None, ge=0.0)
    end_s: Optional[float] = Field(default=None, ge=0.0)
    width: Optional[int] = Field(default=None, ge=0)
    height: Optional[int] = Field(default=None, ge=0)
    score: float = Field(default=0.0, ge=0.0, le=1.0)
    openclip_score: Optional[float] = Field(default=None, ge=0.0, le=1.0)
    claim_id: Optional[str] = None
    reason: str = ""
    thumbnail_path: str = ""


class WordTimestamp(BaseModel):
    model_config = ConfigDict(extra="forbid")

    word: str
    start_ms: int = Field(..., ge=0)
    end_ms: int = Field(..., ge=0)


class SfxEvent(BaseModel):
    model_config = ConfigDict(extra="forbid")

    file: str = ""
    trigger_ms: int = Field(default=0, ge=0)
    volume: float = Field(default=0.8, ge=0.0, le=1.0)
    anchor_word: Optional[str] = None


class ChartBarDatum(BaseModel):
    model_config = ConfigDict(extra="forbid")

    label: str = Field(..., min_length=1)
    value: float
    accent: bool = False


class CollageProps(BaseModel):
    model_config = ConfigDict(extra="forbid")

    left_label: str = Field(..., min_length=1)
    left_price: float = Field(..., gt=0.0)
    right_label: Optional[str] = None
    right_price: Optional[float] = Field(default=None, gt=0.0)
    right_prop_url: Optional[str] = None
    background_image_url: Optional[str] = None
    empty_right_slot: bool = False
    paper_theme: Literal["dark_grid", "dotted_paper"] = "dark_grid"
    unit_suffix: str = ""


class ChartProps(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str = Field(..., min_length=1)
    data: list[ChartBarDatum] = Field(..., min_length=2)
    unit_prefix: str = ""
    unit_suffix: str = ""


class DocumentIdentity(BaseModel):
    model_config = ConfigDict(extra="forbid")

    orgao: str = ""
    titulo: str = ""
    data: str = ""
    doi_ou_url: str = ""

    def is_complete(self) -> bool:
        return bool(
            self.orgao.strip()
            and self.titulo.strip()
            and self.data.strip()
            and self.doi_ou_url.strip()
        )


class BeatVisualProps(BaseModel):
    model_config = ConfigDict(extra="forbid")

    collage: Optional[CollageProps] = None
    chart: Optional[ChartProps] = None
    document: Optional[DocumentIdentity] = None
    background_image_url: Optional[str] = None
    portrait_image_url: Optional[str] = None
    brand_tags: list[str] = Field(default_factory=list)
    map_route_labels: list[str] = Field(default_factory=list)
    source_override: Optional[str] = None
    literal_quote: Optional[str] = None


class BeatMedia(BaseModel):
    model_config = ConfigDict(extra="forbid")

    visual_type: VisualType = "footage_real"
    origem_url: str = ""
    credito: str = ""
    licenca: LicencaMidia = "proprio"
    highlight_boxes: list[HighlightBox] = Field(default_factory=list)
    mute_narration: bool = False
    asset_id: Optional[str] = None
    search_query_en: str = ""
    candidates: list[MediaCandidate] = Field(default_factory=list)
    selected_candidate_id: Optional[str] = None
    visual_props: Optional[BeatVisualProps] = None
    visual_events_ms: list[int] = Field(default_factory=list)
    claim_id: Optional[str] = None
    openclip_score: Optional[float] = Field(default=None, ge=0.0, le=1.0)
    perceptual_hash: Optional[str] = None
    asset_origin_kind: Optional[AssetOriginKind] = None
    is_illustration: bool = False
    screenshot_url: str = ""
    screenshot_captured_at: str = ""


class BeatAudio(BaseModel):
    model_config = ConfigDict(extra="forbid")

    audio_url: str = ""
    duration_ms: int = Field(default=0, ge=0)
    word_timestamps: list[WordTimestamp] = Field(default_factory=list)
    sfx: list[SfxEvent] = Field(default_factory=list)


class Beat(BaseModel):
    """Schema consolidado por beat (PRD v2.1 — Seção 6)."""

    model_config = ConfigDict(extra="forbid")

    beat_id: str = Field(..., min_length=1)
    camada_narrativa: CamadaNarrativa
    narration_text: str = ""
    voice_direction: VoiceDirection = "calm_explanatory"
    empresa_nomeada: bool = False
    is_open_loop: bool = False
    black_beat_after: bool = False
    fonte: Optional[Fonte] = None
    relato: Optional[Relato] = None
    autoridade: Optional[Autoridade] = None
    media: BeatMedia = Field(default_factory=BeatMedia)
    audio: BeatAudio = Field(default_factory=BeatAudio)

    # Metadados narrativos auxiliares para validação estrutural
    claim_id: Optional[str] = None
    is_central_question: bool = False
    is_reversal: bool = False
    is_cta_bridge: bool = False


class HookQuestion(BaseModel):
    model_config = ConfigDict(extra="forbid")

    question: str = Field(..., min_length=1)
    beat_id: str = Field(..., min_length=1)
    answer_beat_id: Optional[str] = None


class Chapter(BaseModel):
    model_config = ConfigDict(extra="forbid")

    chapter_id: str = Field(..., min_length=1)
    kind: ChapterKind
    title: str = ""
    music_mood: str = ""
    beats: list[Beat] = Field(default_factory=list)


class VideoScript(BaseModel):
    model_config = ConfigDict(extra="forbid")

    script_id: str = Field(..., min_length=1)
    title: str = ""
    perfil: PerfilCanal = "US"
    moeda: Optional[MoedaCanal] = None
    concretude: ConcretudeTema = "fisico"
    hook_questions: list[HookQuestion] = Field(default_factory=list)
    claims: list[Claim] = Field(default_factory=list)
    central_questions_timestamp_s: Optional[float] = Field(default=None, ge=0.0)
    chapters: list[Chapter] = Field(default_factory=list)

    @property
    def resolved_moeda(self) -> MoedaCanal:
        return self.moeda or ("BRL" if self.perfil == "BR" else "USD")

    @property
    def currency_symbol(self) -> str:
        return "R$" if self.resolved_moeda == "BRL" else "$"
