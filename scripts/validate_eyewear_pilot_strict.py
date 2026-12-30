"""Valida em modo strict_render=True o dossiê e os 5 beats do piloto US (Óculos).

Garante que o roteiro apresentado em `pilots/eyewear_us/tabela_beats.md` e as claims em
`pilots/eyewear_us/dossier_verified.json` passam 100% nas travas do `validate_script(..., strict_render=True)`
ANTES de pedir aprovação humana para voz/render.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "src"))

from tiplabs.schemas import (
    Beat,
    BeatAudio,
    BeatMedia,
    Chapter,
    ChartBarDatum,
    ChartProps,
    Claim,
    CollageProps,
    DocumentIdentity,
    Fonte,
    VideoScript,
    BeatVisualProps,
)
from tiplabs.validator import validate_script


def build_pilot_hook_script() -> VideoScript:
    dossier = json.loads(
        (REPO_ROOT / "pilots" / "eyewear_us" / "dossier_verified.json").read_text(encoding="utf-8")
    )
    claims = [
        Claim(
            claim_id=c["claim_id"],
            afirmacao=c["afirmacao"],
            valor=c.get("valor"),
            unidade_moeda=c.get("unidade_moeda", ""),
            fonte=Fonte(**c["fonte"]),
            trecho_literal=c["trecho_literal"],
            capturado_em=c["capturado_em"],
            status_verificacao=c["status_verificacao"],
            metodo_verificacao=c.get("metodo_verificacao", ""),
            http_status=c.get("http_status"),
        )
        for c in dossier["claims"]
    ]
    claims_by_id = {c.claim_id: c for c in claims}

    prop_path = str(REPO_ROOT / dossier["prop_cutout"]["output_path"])
    ec_shot = str(REPO_ROOT / dossier["claims"][2]["screenshot_path"])
    footage_mp4 = str(REPO_ROOT / dossier["footage_licensed_winner"]["local_mp4_path"])

    beats = [
        Beat(
            beat_id="b_001",
            camada_narrativa="comentario",
            narration_text=(
                "Open Eyeglasses dot com for a Ray-Ban Clubmaster RX5154 with lenses, "
                "and the tag hits $280 — while a base frame listing on Zenni Optical starts at $19.95."
            ),
            voice_direction="curious",
            claim_id="claim_price_luxury_us",
            fonte=claims_by_id["claim_price_luxury_us"].fonte,
            media=BeatMedia(
                visual_type="colagem_2_5d",
                origem_url=prop_path,
                credito=dossier["prop_cutout"]["credito"],
                licenca="licenciado",
                claim_id="claim_price_luxury_us",
                openclip_score=dossier["prop_cutout"]["openclip_score"],
                visual_events_ms=[0, 2800, 5600, 8400],
                visual_props=BeatVisualProps(
                    collage=CollageProps(
                        left_label="Ray-Ban RX5154 (incl. lenses)",
                        left_price=280.0,
                        right_label="Zenni Base Frame",
                        right_price=19.95,
                    )
                ),
            ),
            audio=BeatAudio(duration_ms=11000),
        ),
        Beat(
            beat_id="b_002",
            camada_narrativa="dado",
            narration_text=(
                "According to European Commission filing IP 18 1442, on March first, twenty eighteen, "
                "regulators unconditionally cleared the merger between lens giant Essilor and eyewear titan Luxottica."
            ),
            voice_direction="calm_explanatory",
            empresa_nomeada=True,
            claim_id="claim_ec_merger_2018",
            fonte=claims_by_id["claim_ec_merger_2018"].fonte,
            media=BeatMedia(
                visual_type="pdf_academico",
                origem_url=ec_shot,
                credito="European Commission — Press Release IP/18/1442",
                licenca="dominio_publico",
                claim_id="claim_ec_merger_2018",
                visual_events_ms=[0, 3200, 6400, 9600],
                visual_props=BeatVisualProps(
                    document=DocumentIdentity(
                        orgao="European Commission",
                        titulo="Mergers: Commission clears merger between Essilor and Luxottica (IP/18/1442)",
                        data="2018-03-01",
                        doi_ou_url=claims_by_id["claim_ec_merger_2018"].fonte.url_ou_doi,
                    )
                ),
            ),
            audio=BeatAudio(duration_ms=12000),
        ),
        Beat(
            beat_id="b_003",
            camada_narrativa="mecanismo",
            narration_text=(
                "According to that Commission filing, Luxottica controls Ray-Ban, Oakley, Persol, "
                "Sunglass Hut, and over fifteen licensed labels like Prada and Versace — while Essilor supplies Varilux lenses."
            ),
            voice_direction="ironic_emphasis",
            empresa_nomeada=True,
            claim_id="claim_ec_portfolio_brands",
            fonte=claims_by_id["claim_ec_portfolio_brands"].fonte,
            media=BeatMedia(
                visual_type="footage_real",
                origem_url=footage_mp4,
                credito=dossier["footage_licensed_winner"]["credito"],
                licenca="licenciado",
                claim_id="claim_ec_portfolio_brands",
                openclip_score=dossier["footage_licensed_winner"]["openclip_score"],
                visual_events_ms=[0, 3500, 7000, 10500],
            ),
            audio=BeatAudio(duration_ms=13000),
        ),
        Beat(
            beat_id="b_004",
            camada_narrativa="dado",
            narration_text=(
                "Put the two U.S. listings side by side: $280 for that Ray-Ban Clubmaster with lenses "
                "on Eyeglasses dot com versus $19.95 for a base online frame on Zenni — a fourteen-to-one price gap."
            ),
            voice_direction="tense",
            claim_id="claim_price_zenni_us",
            fonte=claims_by_id["claim_price_zenni_us"].fonte,
            black_beat_after=True,
            media=BeatMedia(
                visual_type="animated_chart",
                origem_url=str(REPO_ROOT / dossier["claims"][0]["screenshot_path"]),
                credito="Eyeglasses.com & Zenni Optical (captured 2026-12-30)",
                licenca="proprio",
                claim_id="claim_price_zenni_us",
                visual_events_ms=[0, 3500, 7000, 10500],
                visual_props=BeatVisualProps(
                    chart=ChartProps(
                        title="U.S. Listed Price Comparison (USD)",
                        unit_prefix="$",
                        data=[
                            ChartBarDatum(label="Zenni Base Frame", value=19.95),
                            ChartBarDatum(label="Ray-Ban RX5154 (incl. lenses)", value=280.0),
                        ],
                    )
                ),
            ),
            audio=BeatAudio(duration_ms=12500),
        ),
        Beat(
            beat_id="b_005",
            camada_narrativa="transicao",
            narration_text=(
                "How did one merger unite frames, lenses, and retail chains — "
                "and why does a pair of Ray-Ban Clubmasters still cost $280 in America?"
            ),
            voice_direction="tense",
            is_open_loop=True,
            is_central_question=True,
            claim_id="claim_ec_merger_2018",
            fonte=claims_by_id["claim_ec_merger_2018"].fonte,
            media=BeatMedia(
                visual_type="source_callout",
                origem_url="",
                credito="European Commission IP/18/1442",
                licenca="dominio_publico",
                claim_id="claim_ec_merger_2018",
                visual_events_ms=[0, 3500, 7000],
            ),
            audio=BeatAudio(duration_ms=10000),
        ),
    ]

    return VideoScript(
        script_id="pilot_eyewear_us_hook_v2",
        title="Why Ray-Ban Clubmasters Cost $280 — The U.S. Eyewear Vertical Monopoly",
        perfil="US",
        concretude="fisico",
        claims=claims,
        chapters=[
            Chapter(
                chapter_id="hook",
                kind="hook",
                title="Hook — The $280 vs $19.95 Eyewear Gap",
                music_mood="investigative_minimal",
                beats=beats,
            )
        ],
    )


def main() -> int:
    script = build_pilot_hook_script()
    res = validate_script(script, strict_render=True)
    print(f"strict_render valid: {res.valid}")
    print(f"errors ({len(res.errors)}):")
    for e in res.errors:
        print(f"  [ERROR] {e.code} ({e.beat_id}): {e.message}")
    print(f"warnings ({len(res.warnings)}):")
    for w in res.warnings:
        print(f"  [WARN]  {w.code} ({w.beat_id}): {w.message}")
    return 0 if res.valid else 1


if __name__ == "__main__":
    raise SystemExit(main())
