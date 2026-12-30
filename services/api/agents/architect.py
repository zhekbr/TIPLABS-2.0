"""Agente 2 — Architect: transforma dossier.json em outline.json no DNA Elementar."""

from __future__ import annotations

from services.api.agents.llm_client import StructuredLLMClient
from services.api.agents.models import Dossier, Outline
from tiplabs.validator import CENTRAL_QUESTIONS_WINDOW_S

ARCHITECT_SYSTEM_PROMPT = """Você é o Agente Arquiteto Narrativo do TipLabs 2.0 (DNA Elementar).
Sua função é transformar um dossier.json em um outline.json estruturado com retenção máxima.

Regras obrigatórias do PRD v2.1:
1. Escada do Hook: prop/cena concreta -> documento/prova -> autoridade/escala -> paradoxo -> exatamente 2 perguntas centrais -> vinheta.
   - Proibido começar com saudação ou "hoje vamos falar".
   - Tempo-alvo das perguntas centrais: 45s–65s (perfil US) ou 60s–110s (perfil BR).
2. Exatamente 3 capítulos de conteúdo, com títulos que sejam frases curtas de paradoxo:
   - Capítulo 1: escala / mecanismo.
   - Capítulo 2: catálogo de casos / consequências (com loop par/caso -> diferença de preço -> estudo/prova -> dano/ressalva e ao menos 1 reversão "isso NÃO é fraude").
   - Capítulo 3: defesa / contraste / o que realmente muda.
3. Slot de CTA / Ponte posicionado entre 40% e 45% do vídeo, encostado em fronteira de capítulo logo após um open_loop.
4. Fechamento com contraste final + pergunta provocativa para comentários + ponte temática para o próximo vídeo.
"""


class ArchitectAgent:
    """Agente 2: Dossier -> Outline (outline.json)."""

    def __init__(self, llm: StructuredLLMClient) -> None:
        self.llm = llm

    def run(self, dossier: Dossier) -> Outline:
        min_s, max_s = CENTRAL_QUESTIONS_WINDOW_S[dossier.perfil]
        user_prompt = (
            f"Perfil do canal: {dossier.perfil} (faixa das perguntas centrais: {min_s:.0f}s–{max_s:.0f}s)\n"
            f"Concretude: {dossier.concretude}\n"
            f"Idioma: {dossier.idioma}\n\n"
            "Dossier de pesquisa (JSON):\n"
            f"{dossier.model_dump_json(indent=2)}\n\n"
            "Gere o Outline JSON completo respeitando a escada do hook, 3 capítulos de paradoxo curto, "
            "slot de CTA/ponte entre 40% e 45% e fechamento provocativo."
        )
        return self.llm.generate_structured(
            system_prompt=ARCHITECT_SYSTEM_PROMPT,
            user_prompt=user_prompt,
            response_model=Outline,
            temperature=0.3,
            agent_name="architect",
        )
