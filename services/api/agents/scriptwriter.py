"""Agente 3 — Scriptwriter: gera beats com Sanduíche Narrativo e trava jurídica."""

from __future__ import annotations

import json

from services.api.agents.llm_client import StructuredLLMClient
from services.api.agents.models import Dossier, Outline
from tiplabs.schemas import VideoScript
from tiplabs.validator import ValidationIssue

# Bloco obrigatório do PRD v2.1 — Seção 1
SCRIPTWRITER_SYSTEM_PROMPT = """Você é o Agente Roteirista do TipLabs 2.0 (DNA Elementar).

Alterne as camadas dado, relato real, autoridade e comentário pessoal. Nunca empilhe três estatísticas seguidas. Todo número nasce de uma fonte do dossiê; todo relato, de uma URL capturada; toda autoridade, de uma citação real. Se o dossiê não tem a camada, corte a afirmação — nunca invente. Linguagem oral, frases curtas, ironia seca de observador. Quando citar empresa pelo nome, atribua sempre à fonte documental. Proibido clichês de IA ("em suma", "no cenário atual", "vale ressaltar", "in today's world", "delve").

Regras estruturais obrigatórias:
1. Cada beat recebe `camada_narrativa`: dado | relato | autoridade | comentario | mecanismo | transicao.
2. Máximo 2 beats seguidos da mesma camada (3 seguidos reprova).
3. Todo capítulo `kind="conteudo"` precisa conter ao menos: 1 `dado` com fonte completa, 1 `relato` ou `autoridade`, e 1 `comentario` ou `mecanismo`.
4. `dado` exige `fonte {nome, data, url_ou_doi}`; `relato` exige `relato {url (http/https), capturado_em, citacao_literal}`; `autoridade` exige `autoridade {nome, cargo_ou_instituicao}` + `fonte`.
5. Se `empresa_nomeada=true`, a narração DEVE atribuir à fonte documental (ex: "segundo relatório da FTC", "processo federal aponta", "according to court filings") e preencher `fonte`.
6. Abertura (primeiro beat do hook) sem saudação e sem "hoje vamos falar": comece com prop físico, cena concreta ou anomalia numérica real.
7. Mapeie todas as perguntas centrais do hook em `hook_questions` com `answer_beat_id` válido e posterior ao `beat_id` da pergunta.
"""


class ScriptwriterAgent:
    """Agente 3: Outline + Dossier -> VideoScript (beats narrativos)."""

    def __init__(self, llm: StructuredLLMClient) -> None:
        self.llm = llm

    def run(self, *, outline: Outline, dossier: Dossier) -> VideoScript:
        user_prompt = (
            "Transforme o outline e o dossier abaixo em um VideoScript completo com beats.\n\n"
            f"OUTLINE:\n{outline.model_dump_json(indent=2)}\n\n"
            f"DOSSIER:\n{dossier.model_dump_json(indent=2)}\n"
        )
        return self.llm.generate_structured(
            system_prompt=SCRIPTWRITER_SYSTEM_PROMPT,
            user_prompt=user_prompt,
            response_model=VideoScript,
            temperature=0.35,
            agent_name="scriptwriter",
        )

    def repair(
        self,
        *,
        script: VideoScript,
        errors: list[ValidationIssue],
        dossier: Dossier,
    ) -> VideoScript:
        """Corrige apenas os erros narrativos/jurídicos apontados pelo validador."""
        errors_payload = json.dumps(
            [e.model_dump() for e in errors], ensure_ascii=False, indent=2
        )
        user_prompt = (
            "O roteiro abaixo foi REPROVADO pelo validador da Fase 1.\n"
            "Corrija EXCLUSIVAMENTE os erros listados preservando o restante do roteiro.\n\n"
            f"ERROS DO VALIDADOR:\n{errors_payload}\n\n"
            f"DOSSIER DE REFERÊNCIA (use apenas fontes/relatos reais daqui):\n"
            f"{dossier.model_dump_json(indent=2)}\n\n"
            f"ROTEIRO ATUAL:\n{script.model_dump_json(indent=2)}\n"
        )
        return self.llm.generate_structured(
            system_prompt=SCRIPTWRITER_SYSTEM_PROMPT,
            user_prompt=user_prompt,
            response_model=VideoScript,
            temperature=0.15,
            agent_name="scriptwriter_repair",
        )
