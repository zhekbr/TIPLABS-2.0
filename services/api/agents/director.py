"""Agente 4 — Director: direção visual por concretude, queries EN, black beats e economia de SFX."""

from __future__ import annotations

import json

from services.api.agents.llm_client import StructuredLLMClient
from tiplabs.schemas import VideoScript
from tiplabs.validator import SFX_MIN_INTERVAL_MS, ValidationIssue

DIRECTOR_SYSTEM_PROMPT = f"""Você é o Agente Diretor Visual e de Sound Design do TipLabs 2.0 (DNA Elementar).
Sua função é enriquecer o VideoScript com direção visual (`media`) e marcações sonoras (`black_beat_after`, `is_open_loop`, `audio.sfx`) SEM alterar a estrutura narrativa nem quebrar fontes/relatos.

Regras obrigatórias do PRD v2.1:
1. Proporção visual conforme `concretude`:
   - `fisico`: ~65% `footage_real`, ~20% `colagem_2_5d` / `animated_chart`, ~15% `pdf_academico` / `source_callout`.
   - `abstrato`: ~55–60% `animated_chart` / `colagem_2_5d`, ~20% `pdf_academico` / `source_callout`, ~20% `footage_real` / `quote_card`.
2. Para todo beat com `visual_type="footage_real"`, preencha `media.search_query_en` com uma query descritiva em inglês para busca de B-roll limpo (sem âncoras/talking heads).
3. Nunca repita o mesmo `media.origem_url` ou `media.asset_id` em beats vizinhos.
4. Marque `black_beat_after=true` no beat imediatamente anterior às perguntas centrais (`is_central_question=true`) e antes de viradas fortes.
5. Marque `is_open_loop=true` nos ganchos de fim de capítulo (para acoplamento automático de tension riser).
6. Economia de SFX: limite rigoroso de no máximo 1 SFX a cada 4–6 segundos (intervalo mínimo absoluto de {SFX_MIN_INTERVAL_MS}ms entre quaisquer dois SFX na linha do tempo global). Use SFX apenas em entrada de cartão, marca-texto, etiqueta de preço ou virada.
7. Estime `audio.duration_ms` coerente com o tamanho do texto falado se estiver zerado (~150 palavras/min), respeitando a janela de perguntas centrais (45–65s US / 60–110s BR).
"""


class DirectorAgent:
    """Agente 4: VideoScript -> VideoScript com media, queries EN, black_beat e SFX."""

    def __init__(self, llm: StructuredLLMClient) -> None:
        self.llm = llm

    def run(self, script: VideoScript) -> VideoScript:
        user_prompt = (
            f"Concretude do tema: {script.concretude} | Perfil: {script.perfil}\n"
            "Preencha os blocos `media` (incluindo `search_query_en` em inglês para `footage_real`), "
            "`black_beat_after`, `is_open_loop` e `audio.sfx` respeitando o limite de 1 SFX a cada 4–6s.\n\n"
            f"ROTEIRO:\n{script.model_dump_json(indent=2)}\n"
        )
        return self.llm.generate_structured(
            system_prompt=DIRECTOR_SYSTEM_PROMPT,
            user_prompt=user_prompt,
            response_model=VideoScript,
            temperature=0.2,
            agent_name="director",
        )

    def repair(
        self,
        *,
        script: VideoScript,
        errors: list[ValidationIssue],
    ) -> VideoScript:
        """Corrige apenas os erros de direção visual / SFX apontados pelo validador."""
        errors_payload = json.dumps(
            [e.model_dump() for e in errors], ensure_ascii=False, indent=2
        )
        user_prompt = (
            "O roteiro dirigido foi REPROVADO pelo validador da Fase 1 em regras de direção/SFX/mídia.\n"
            "Corrija EXCLUSIVAMENTE os erros listados abaixo mantendo intactos os textos, fontes e relatos.\n\n"
            f"ERROS DO VALIDADOR:\n{errors_payload}\n\n"
            f"ROTEIRO ATUAL:\n{script.model_dump_json(indent=2)}\n"
        )
        return self.llm.generate_structured(
            system_prompt=DIRECTOR_SYSTEM_PROMPT,
            user_prompt=user_prompt,
            response_model=VideoScript,
            temperature=0.1,
            agent_name="director_repair",
        )
