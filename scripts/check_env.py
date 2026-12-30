"""Verifica dependências locais obrigatórias do TipLabs 2.0 (ffmpeg, ffprobe, yt-dlp, node, npx)."""

from __future__ import annotations

import shutil
import subprocess
import sys

REQUIRED_BINARIES: tuple[tuple[str, list[str]], ...] = (
    ("ffmpeg", ["ffmpeg", "-version"]),
    ("ffprobe", ["ffprobe", "-version"]),
    ("yt-dlp", ["yt-dlp", "--version"]),
    ("node", ["node", "--version"]),
    ("npx", ["npx", "--version"]),
)


def check_binary(name: str, version_cmd: list[str]) -> tuple[bool, str]:
    path = shutil.which(name)
    if path is None:
        return False, "NÃO ENCONTRADO NO PATH"
    try:
        proc = subprocess.run(
            [path, *version_cmd[1:]], capture_output=True, text=True, timeout=10, check=False
        )
        first_line = (proc.stdout or proc.stderr).splitlines()[0].strip() if (proc.stdout or proc.stderr) else "OK"
        return proc.returncode == 0, f"{first_line} ({path})"
    except Exception as exc:
        return False, f"ERRO: {exc}"


def main() -> int:
    print("TipLabs 2.0 — Verificação de Ambiente Local")
    print("=" * 48)
    all_ok = True
    for name, cmd in REQUIRED_BINARIES:
        ok, detail = check_binary(name, cmd)
        status = "OK  " if ok else "FAIL"
        print(f"[{status}] {name:<10} -> {detail}")
        if not ok:
            all_ok = False

    print("=" * 48)
    if all_ok:
        print("Ambiente pronto para rodar o pipeline completo.")
        return 0

    print("Dependências ausentes detectadas. Instale os binários marcados como [FAIL].", file=sys.stderr)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
