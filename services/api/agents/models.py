"""Modelos Pydantic dos artefatos intermediários do pipeline multi-agente (Fase 2)."""

from __future__ import annotations

from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict, Field

from tiplabs.schemas import (
    Autoridade,
    ConcretudeTema,
    Fonte,
    PerfilCanal,
    Relato,
    VideoScript,
)
from tiplabs.validator import ValidationResult

Idioma = Literal["pt-BR", "en-US"]


def idioma_to_perfil(idioma: Idioma) -> PerfilCanal:
    return "BR" if idioma == "pt-BR" else "US"


# --- Agente 1: Researcher (dossier.json) ---


class DossierFact(BaseModel):
    model_config = ConfigDict(extra="forbid")

    fact_id: str = Field(..., min_length=1)
    resumo: str = Field(..., min_length=1)
    numero_chave: str = ""
    empresa_envolvida: Optional[str] = None
    atribuicao_sugerida: str = ""
    fonte: Fonte


class DossierRelato(BaseModel):
    model_config = ConfigDict(extra="forbid")

    relato_id: str = Field(..., min_length=1)
    comunidade: str = ""
    autor: str = ""
    relato: Relato


class DossierAutoridade(BaseModel):
    model_config = ConfigDict(extra="forbid")

    autoridade_id: str = Field(..., min_length=1)
    autoridade: Autoridade
    citacao_ou_tese: str = Field(..., min_length=1)
    fonte: Fonte


class Dossier(BaseModel):
    """Saída estruturada do Agente 1 (Researcher) — dossier.json."""

    model_config = ConfigDict(extra="forbid")

    tema: str = Field(..., min_length=1)
    idioma: Idioma
    perfil: PerfilCanal
    concretude: ConcretudeTema
    fatos: list[DossierFact] = Field(default_factory=list)
    relatos: list[DossierRelato] = Field(default_factory=list)
    autoridades: list[DossierAutoridade] = Field(default_factory=list)
    empresas_citadas: list[str] = Field(default_factory=list)
    notas_pesquisa: str = ""


# --- Agente 2: Architect (outline.json) ---


class HookLadder(BaseModel):
    """Escada do Hook (PRD Seção 1): prop/cena -> prova -> autoridade/escala -> paradoxo -> 2 perguntas centrais."""

    model_config = ConfigDict(extra="forbid")

    prop_ou_cena: str = Field(..., min_length=1)
    documento_prova: str = Field(..., min_length=1)
    autoridade_escala: str = ""
    paradoxo: str = Field(..., min_length=1)
    perguntas_centrais: list[str] = Field(..., min_length=2, max_length=2)
    central_questions_target_s: float = Field(..., ge=30.0, le=120.0)


class OutlineChapter(BaseModel):
    model_config = ConfigDict(extra="forbid")

    chapter_id: str = Field(..., min_length=1)
    title: str = Field(..., min_length=1)
    foco: str = Field(..., min_length=1)
    music_mood: str = "investigative_minimal"
    has_reversal: bool = False
    has_open_loop_end: bool = True
    planned_layers: list[str] = Field(default_factory=list)


class OutlineCtaSlot(BaseModel):
    model_config = ConfigDict(extra="forbid")

    target_pct: float = Field(default=42.0, ge=40.0, le=45.0)
    after_chapter_id: str = Field(..., min_length=1)
    open_loop_hook: str = Field(..., min_length=1)
    bridge_topic: str = Field(..., min_length=1)


class OutlineClosing(BaseModel):
    model_config = ConfigDict(extra="forbid")

    contraste_final: str = Field(..., min_length=1)
    pergunta_comentarios: str = Field(..., min_length=1)
    ponte_proximo_video: str = Field(..., min_length=1)


class Outline(BaseModel):
    """Saída estruturada do Agente 2 (Architect) — outline.json."""

    model_config = ConfigDict(extra="forbid")

    tema: str = Field(..., min_length=1)
    idioma: Idioma
    perfil: PerfilCanal
    concretude: ConcretudeTema
    title: str = Field(..., min_length=1)
    hook: HookLadder
    chapters: list[OutlineChapter] = Field(..., min_length=3, max_length=3)
    cta_slot: OutlineCtaSlot
    fechamento: OutlineClosing


# --- Orquestrador & API ---


class GenerateScriptRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    tema: str = Field(..., min_length=3)
    idioma: Idioma = "pt-BR"
    concretude: ConcretudeTema = "fisico"
    max_repair_attempts: int = Field(default=3, ge=1, le=5)


class RepairAttemptLog(BaseModel):
    model_config = ConfigDict(extra="forbid")

    attempt: int
    routed_to: list[str]
    error_codes: list[str]
    errors_count: int


class PipelineResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    dossier: Dossier
    outline: Outline
    script: VideoScript
    validation: ValidationResult
    attempts_used: int
    repair_history: list[RepairAttemptLog] = Field(default_factory=list)
