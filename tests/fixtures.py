"""Fixtures centralizadas exclusivamente para a suíte de testes (`tests/`).

REGRA-MÃE: nenhum módulo fora de `tests/` pode importar este arquivo nem conter
strings da blocklist (abc123, Elena Vance, Produto A, OPEN LOOP, B-ROLL,
EXECUTIVE SUMMARY, example.com, Acme).
"""

from __future__ import annotations

FIXTURE_REDDIT_URL = "https://www.reddit.com/r/KitchenConfidential/comments/abc123/fish_labels/"
FIXTURE_AUTHORITY_NAME = "Dra. Elena Vance"
FIXTURE_COMPANY_NAME = "Acme Seafood"
FIXTURE_EXAMPLE_DOMAIN = "https://assets.example.com"
FIXTURE_PLACEHOLDER_LABEL = "Produto A"
FIXTURE_PLACEHOLDER_TECH = "OPEN LOOP"
FIXTURE_PLACEHOLDER_BROLL = "B-ROLL"
FIXTURE_PLACEHOLDER_DOC = "EXECUTIVE SUMMARY"
