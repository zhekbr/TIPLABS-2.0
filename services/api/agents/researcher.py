"""Agente 1 — Researcher: gera dossier.json com fatos, relatos e autoridades verificáveis."""

from __future__ import annotations

from services.api.agents.llm_client import StructuredLLMClient
from services.api.agents.models import Dossier, Idioma, idioma_to_perfil
from tiplabs.schemas import ConcretudeTema

RESEARCHER_SYSTEM_PROMPT = """Você é o Agente Pesquisador Investigativo do TipLabs 2.0 (DNA Elementar).
Sua função é montar um dossier.json rigoroso e verificável sobre o tema solicitado.

Regras obrigatórias:
1. Todo fato numérico/estatístico precisa ter `fonte` completa: `nome`, `data` (ISO YYYY-MM-DD ou mês/ano) e `url_ou_doi` real.
2. Todo relato humano precisa ter `relato` completo: `url` http(s) válida (ex: Reddit, fórum, reclamação pública), `capturado_em` e `citacao_literal` curta.
3. Toda autoridade precisa ter `nome`, `cargo_ou_instituicao` e `fonte` completa.
4. Sempre que citar uma empresa específica, registre o nome em `empresas_citadas` e forneça `atribuicao_sugerida` (ex: "segundo relatório da FTC", "processo federal do DOJ aponta").
5. Nunca invente URLs ou números sem fonte; prefira menos fatos 100% rastreáveis do que volume sem lastro.
6. Garanta diversidade suficiente para sustentar 3 capítulos de conteúdo (fatos + relatos + autoridades).
"""


class ResearcherAgent:
    """Agente 1: pesquisa estruturada -> Dossier (dossier.json)."""

    def __init__(self, llm: StructuredLLMClient) -> None:
        self.llm = llm

    def run(
        self,
        *,
        tema: str,
        idioma: Idioma = "pt-BR",
        concretude: ConcretudeTema = "fisico",
    ) -> Dossier:
        perfil = idioma_to_perfil(idioma)
        user_prompt = (
            f"Tema: {tema}\n"
            f"Idioma: {idioma} (perfil de canal: {perfil})\n"
            f"Concretude do tema: {concretude}\n\n"
            "Monte o Dossier JSON completo contendo:\n"
            "- Pelo menos 6 fatos com fonte completa (nome, data, url_ou_doi)\n"
            "- Pelo menos 3 relatos reais com URL http(s), capturado_em e citacao_literal\n"
            "- Pelo menos 2 autoridades com nome, cargo_ou_instituicao e fonte\n"
            "- Lista de empresas citadas e sugestões de atribuição documental.\n"
        )
        return self.llm.generate_structured(
            system_prompt=RESEARCHER_SYSTEM_PROMPT,
            user_prompt=user_prompt,
            response_model=Dossier,
            temperature=0.2,
            agent_name="researcher",
        )
