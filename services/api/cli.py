"""CLI simples para rodar o pipeline multi-agente sem subir o servidor FastAPI.

Exemplos:
  py -3.12 -m services.api.cli --tema "Fraude de peixe nos EUA" --idioma pt-BR --concretude fisico --out ./output
  py -3.12 -m services.api.cli --tema "Fraude de peixe nos EUA" --provider gemini --model gemini-2.5-flash
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Optional

from services.api.config import load_local_env

load_local_env()

from services.api.agents.llm_client import LLMClientError, UnifiedLLMClient
from services.api.agents.orchestrator import ScriptOrchestrator


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="tiplabs-script-cli",
        description="TipLabs 2.0 — Gera dossier, outline e roteiro validado (Fase 2).",
    )
    parser.add_argument("--tema", required=True, help="Tema central do vídeo.")
    parser.add_argument(
        "--idioma",
        choices=["pt-BR", "en-US"],
        default="pt-BR",
        help="Idioma do roteiro (pt-BR -> perfil BR, en-US -> perfil US).",
    )
    parser.add_argument(
        "--concretude",
        choices=["fisico", "abstrato"],
        default="fisico",
        help="Concretude do tema para proporção visual.",
    )
    parser.add_argument(
        "--provider",
        choices=["openrouter", "gemini"],
        default=None,
        help="Provedor LLM (default: detecta via env OPENROUTER_API_KEY / GEMINI_API_KEY).",
    )
    parser.add_argument("--model", default=None, help="Nome do modelo no provedor escolhido.")
    parser.add_argument(
        "--max-repairs",
        type=int,
        default=3,
        help="Máximo de tentativas de auto-correção no validador (default: 3).",
    )
    parser.add_argument(
        "--out",
        type=Path,
        default=None,
        help="Diretório opcional para salvar dossier.json, outline.json e script.json.",
    )
    return parser


def main(argv: Optional[list[str]] = None) -> int:
    args = build_parser().parse_args(argv)
    llm = UnifiedLLMClient(provider=args.provider, model=args.model)
    orchestrator = ScriptOrchestrator(llm)

    try:
        result = orchestrator.run(
            tema=args.tema,
            idioma=args.idioma,
            concretude=args.concretude,
            max_repair_attempts=args.max_repairs,
            output_dir=args.out,
        )
    except LLMClientError as exc:
        print(f"[ERRO LLM] {exc}", file=sys.stderr)
        return 2

    print(f"Script ID: {result.script.script_id} | Título: {result.script.title}")
    print(
        f"Validação: {'APROVADO' if result.validation.valid else 'REPROVADO'} "
        f"(tentativas: {result.attempts_used}, erros: {len(result.validation.errors)}, "
        f"avisos: {len(result.validation.warnings)})"
    )
    if args.out is not None:
        print(f"Artefatos salvos em: {args.out.resolve()}")

    if not result.validation.valid:
        for err in result.validation.errors:
            print(f"  - [{err.code}] {err.message}", file=sys.stderr)
        return 1

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
