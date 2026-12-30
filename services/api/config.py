"""Carregador automático de variáveis locais (`.env` e `.env.json` em formato dotenv ou JSON)."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Optional

_ENV_ALIASES: dict[str, str] = {
    "OpenRouter_key": "OPENROUTER_API_KEY",
    "openrouter_key": "OPENROUTER_API_KEY",
    "openverse_api": "OPENVERSE_API_KEY",
    "Unsplash_api": "UNSPLASH_API_KEY",
}


def _parse_env_file(path: Path) -> dict[str, str]:
    raw = path.read_text(encoding="utf-8").strip()
    if not raw:
        return {}

    # 1. Tenta JSON caso comece com '{'
    if raw.startswith("{"):
        try:
            obj = json.loads(raw)
            if isinstance(obj, dict):
                return {
                    str(k).strip(): str(v).strip()
                    for k, v in obj.items()
                    if v is not None and str(v).strip()
                }
        except json.JSONDecodeError:
            pass

    # 2. Formato dotenv (KEY=VALUE)
    parsed: dict[str, str] = {}
    for line in raw.splitlines():
        s = line.strip()
        if not s or s.startswith("#") or "=" not in s:
            continue
        k, _, v = s.partition("=")
        key = k.strip()
        val = v.strip().strip('"').strip("'")
        if key and val:
            parsed[key] = val
    return parsed


def load_local_env(repo_root: Optional[Path] = None) -> list[str]:
    """Carrega `.env` e `.env.json` da raiz do projeto sem sobrescrever variáveis já definidas."""
    root = repo_root or Path(__file__).resolve().parents[2]
    loaded_keys: list[str] = []

    for filename in (".env", ".env.json"):
        env_file = root / filename
        if not env_file.exists():
            continue
        pairs = _parse_env_file(env_file)
        for key, val in pairs.items():
            if not os.environ.get(key):
                os.environ[key] = val
                loaded_keys.append(key)
            alias = _ENV_ALIASES.get(key)
            if alias and not os.environ.get(alias):
                os.environ[alias] = val
                loaded_keys.append(alias)

    return loaded_keys
