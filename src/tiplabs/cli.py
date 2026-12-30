"""CLI oficial da TipLabs 2.0: `tiplabs novo <url_youtube> --perfil <canal> [--idioma en]`."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Optional

from tiplabs.pipeline.link_to_video import LinkToVideoPipeline


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="tiplabs",
        description="TipLabs 2.0 — Pipeline documental verificado (link -> vídeo com 3 portões humanos)",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    novo = sub.add_parser(
        "novo",
        help="Cria ou retoma um projeto a partir de um link do YouTube parando nos portões humanos.",
    )
    novo.add_argument("url", help="URL do vídeo de referência no YouTube")
    novo.add_argument(
        "--perfil",
        required=True,
        help="Perfil do canal alvo (ex.: US, BR)",
    )
    novo.add_argument(
        "--idioma",
        default=None,
        help="Idioma alvo (ex.: en, en-US, pt, pt-BR). Padrão derivado do --perfil.",
    )
    novo.add_argument(
        "--projeto",
        default=None,
        help="Slug opcional da pasta em projects/<slug>/",
    )
    novo.add_argument(
        "--opcao",
        type=int,
        choices=(1, 2, 3),
        default=None,
        help="Opção de packaging escolhida no PORTÃO 1 (1, 2 ou 3)",
    )
    novo.add_argument(
        "--aprovado-portao",
        type=int,
        choices=(0, 1, 2, 3),
        default=0,
        help="Último portão humano aprovado (0=para no Portão 1, 1=para no Portão 2, 2=para no Portão 3, 3=produção)",
    )
    novo.add_argument(
        "--projects-dir",
        default="projects",
        help="Diretório raiz dos artefatos versionados (padrão: projects/)",
    )
    return parser


def main(argv: Optional[list[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.command == "novo":
        pipeline = LinkToVideoPipeline(projects_root=Path(args.projects_dir))
        result = pipeline.run(
            args.url,
            perfil_raw=args.perfil,
            idioma_arg=args.idioma,
            project_slug=args.projeto,
            selected_option=args.opcao,
            approved_gate=args.aprovado_portao,
        )
        print(json.dumps(result.model_dump(mode="json"), indent=2, ensure_ascii=False))
        return 0

    return 1


if __name__ == "__main__":
    raise SystemExit(main())
