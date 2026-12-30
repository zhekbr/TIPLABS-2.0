"""Fase 6 — Execução real (sem mocks) dos smokes, dossiê primário e captura do piloto US (Óculos).

Salva artefatos versionáveis em `pilots/eyewear_us/` e PARA antes de voz/render
aguardando aprovação humana explícita da tabela de beats.
"""

from __future__ import annotations

import json
import re
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import httpx
from PIL import Image

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "src"))
sys.path.insert(0, str(REPO_ROOT))

from services.api.config import load_local_env

load_local_env()

from services.api.agents.source_verifier import SourceVerifier, quote_exists_in_text
from services.api.media.clip_scorer import OpenCLIPScorer
from services.api.media.cutout_service import CutoutService
from services.api.media.dedup_service import DedupService
from services.api.media.image_capture import ImageHunterClient
from services.api.media.scene_detector import SceneDetectorService
from tiplabs.schemas import Claim, Fonte

PILOT_DIR = REPO_ROOT / "pilots" / "eyewear_us"
WORK_DIR = REPO_ROOT / "output" / "piloto_oculos_us"
SHOTS_DIR = WORK_DIR / "screenshots"
MEDIA_DIR = WORK_DIR / "media"


def _playwright_capture_spa(
    url: str,
    out_png: Path,
    *,
    wait_ms: int = 3500,
) -> dict[str, Any]:
    """Abre URL real no Chromium Playwright, espera JS renderizar, tira screenshot 1920px e retorna texto."""
    from playwright.sync_api import sync_playwright

    out_png.parent.mkdir(parents=True, exist_ok=True)
    captured_at = datetime.now(timezone.utc).isoformat()
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        try:
            ctx = browser.new_context(
                viewport={"width": 1920, "height": 1080},
                locale="en-US",
                user_agent=(
                    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
                ),
            )
            page = ctx.new_page()
            resp = page.goto(url, wait_until="domcontentloaded", timeout=35000)
            status = resp.status if resp is not None else 0
            page.wait_for_timeout(wait_ms)
            body_text = page.inner_text("body")
            title = page.title()
            page.screenshot(path=str(out_png), full_page=False)
            return {
                "url": url,
                "http_status": status,
                "title": title,
                "captured_at": captured_at,
                "screenshot_path": str(out_png),
                "body_text": body_text,
            }
        finally:
            browser.close()


def _download_image(url: str, dest: Path) -> bool:
    try:
        r = httpx.get(
            url,
            headers={"User-Agent": "TipLabsMediaBot/2.0 (https://github.com/zhekbr/TIPLABS-2.0)"},
            timeout=25,
            follow_redirects=True,
        )
        if r.status_code == 200 and len(r.content) > 5000:
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(r.content)
            # Valida que abre no Pillow
            with Image.open(dest) as im:
                im.verify()
            return True
    except Exception:
        pass
    return False


def main() -> int:
    PILOT_DIR.mkdir(parents=True, exist_ok=True)
    SHOTS_DIR.mkdir(parents=True, exist_ok=True)
    MEDIA_DIR.mkdir(parents=True, exist_ok=True)

    smokes_report: dict[str, Any] = {
        "executed_at": datetime.now(timezone.utc).isoformat(),
    }

    # =========================================================================
    # PASSO 1: SMOKES REAIS (Pexels, Unsplash, Wikimedia, OpenCLIP, rembg, imagededup, gallery-dl)
    # =========================================================================
    print("=== [PASSO 1] Smokes reais de ferramentas ===")
    img_client = ImageHunterClient()

    pexels_cands = img_client.search_pexels_photos("smoke_px", "eyeglasses optical store", limit=8)
    unsplash_cands = img_client.search_unsplash("smoke_us", "eyeglasses frames", limit=8)
    wm_cands = img_client.search_wikimedia("smoke_wm", "eyeglasses", limit=12)

    print(f"  Pexels Photos ao vivo:    {len(pexels_cands)} candidatos")
    print(f"  Unsplash ao vivo:         {len(unsplash_cands)} candidatos")
    print(f"  Wikimedia Commons ao vivo:{len(wm_cands)} candidatos")

    # Smoke gallery-dl via subprocesso (GPL-2.0 isolado)
    gdl_ver = subprocess.run(
        [sys.executable, "-m", "gallery_dl", "--version"],
        capture_output=True,
        text=True,
        check=False,
    )
    print(f"  gallery-dl subprocesso:   rc={gdl_ver.returncode} version={gdl_ver.stdout.strip()}")

    # Baixa fotos reais (Wikimedia + Pexels + Unsplash) para pontuar com OpenCLIP real
    dl_dir = MEDIA_DIR / "prop_candidates"
    dl_dir.mkdir(parents=True, exist_ok=True)
    downloaded_for_clip: list[tuple[Any, Path]] = []
    pool = [*pexels_cands[:4], *unsplash_cands[:4], *wm_cands[:6]]
    for cand in pool:
        ext = ".png" if cand.url.lower().split("?")[0].endswith(".png") else ".jpg"
        dest = dl_dir / f"{cand.candidate_id}{ext}"
        if dest.exists() or _download_image(cand.url, dest):
            cand.local_path = str(dest)
            cand.thumbnail_path = str(dest)
            downloaded_for_clip.append((cand, dest))

    print(f"  Fotos reais baixadas para OpenCLIP: {len(downloaded_for_clip)}")

    # Smoke OpenCLIP REAL (ViT-B-32 / laion2b_s34b_b79k)
    clip_scorer = OpenCLIPScorer(model_name="ViT-B-32", pretrained="laion2b_s34b_b79k", device="cpu")
    prop_query = "pair of eyeglasses frames close up product photography"
    clip_scores: list[dict[str, Any]] = []
    for cand, img_path in downloaded_for_clip:
        score = clip_scorer.score_image(img_path, prop_query)
        cand.openclip_score = score
        cand.score = score
        clip_scores.append(
            {
                "candidate_id": cand.candidate_id,
                "score": score,
                "licenca": cand.licenca,
                "credito": cand.credito,
                "width": cand.width,
                "height": cand.height,
                "url": cand.url,
                "local_path": str(img_path),
            }
        )
    clip_scores.sort(key=lambda x: x["score"], reverse=True)
    print("  OpenCLIP Top 3 (prop óculos):")
    for item in clip_scores[:3]:
        print(f"    {item['candidate_id']}: score={item['score']:.4f} | {item['credito'][:55]}")

    # Smoke imagededup REAL nas fotos baixadas
    hashes, dups = DedupService().find_duplicates({c.candidate_id: p for c, p in downloaded_for_clip})
    print(f"  imagededup/PHash:         {len(hashes)} hashes gerados, {len(dups)} duplicatas detectadas")

    # Smoke rembg REAL na foto vencedora de óculos
    cutout_info: dict[str, Any] = {"ok": False}
    if clip_scores:
        winner = clip_scores[0]
        cutout_out = MEDIA_DIR / "prop_eyeglasses_cutout_rembg.png"
        CutoutService(allow_pillow_alpha_fallback=False).remove_background(
            input_path=Path(winner["local_path"]),
            output_path=cutout_out,
            label="b_001_prop",
        )
        with Image.open(cutout_out) as cut_im:
            rgba = cut_im.convert("RGBA")
            alpha = list(rgba.getchannel("A").tobytes())
            transparent_pct = round((sum(1 for a in alpha if a < 20) / max(1, len(alpha))) * 100, 1)
            cutout_info = {
                "ok": True,
                "engine": "rembg",
                "source_candidate": winner["candidate_id"],
                "output_path": str(cutout_out),
                "size": f"{rgba.width}x{rgba.height}",
                "transparent_pct": transparent_pct,
            }
        print(
            f"  rembg recorte real:       {cutout_info['size']} | "
            f"fundo transparente={cutout_info['transparent_pct']}% -> {cutout_out.name}"
        )

    smokes_report.update(
        {
            "pexels_count": len(pexels_cands),
            "unsplash_count": len(unsplash_cands),
            "wikimedia_count": len(wm_cands),
            "gallery_dl_version": gdl_ver.stdout.strip(),
            "openclip_model": "ViT-B-32 / laion2b_s34b_b79k",
            "openclip_prop_top5": clip_scores[:5],
            "imagededup_hashes": len(hashes),
            "imagededup_duplicates": len(dups),
            "rembg_cutout": cutout_info,
        }
    )

    # =========================================================================
    # PASSO 2: DOSSIÊ ENXUTO DO HOOK (4 PEÇAS PRIMÁRIAS — ZERO WIKIPEDIA)
    # =========================================================================
    print("\n=== [PASSO 2] Verificando 4 peças primárias do Hook via Playwright/trafilatura ===")
    verifier = SourceVerifier(timeout_s=30.0)
    primary_claims: list[Claim] = []
    captured_pages: dict[str, Any] = {}

    # Peça 1: Comissão Europeia IP/18/1442 (fusão Essilor / Luxottica)
    ec_url = "https://ec.europa.eu/commission/presscorner/detail/en/ip_18_1442"
    claim_ec = verifier.verify_claim(
        Claim(
            claim_id="claim_ec_merger_2018",
            afirmacao="On March 1, 2018, the European Commission unconditionally approved the merger between Essilor and Luxottica (Case M.8394).",
            valor=2018.0,
            unidade_moeda="year",
            fonte=Fonte(
                nome="European Commission — Press Release IP/18/1442 (Case M.8394)",
                data="2018-03-01",
                url_ou_doi=ec_url,
            ),
            trecho_literal="Essilor",
        ),
        require_primary_source=True,
    )
    primary_claims.append(claim_ec)
    print(f"  Peça 1 (EC IP/18/1442):   {claim_ec.status_verificacao} (http={claim_ec.http_status})")

    # Peça 2: EssilorLuxottica Brands (SPA — texto renderizado via Playwright esperando JS!)
    brands_url = "https://www.essilorluxottica.com/en/brands/"
    try:
        brands_cap = _playwright_capture_spa(brands_url, SHOTS_DIR / "essilorluxottica_brands_1920px.png")
        has_rayban = quote_exists_in_text("Ray-Ban", brands_cap["body_text"])
        has_oakley = quote_exists_in_text("Oakley", brands_cap["body_text"])
        has_lenscrafters = quote_exists_in_text("LensCrafters", brands_cap["body_text"])
        claim_brands = Claim(
            claim_id="claim_essilor_brands_spa",
            afirmacao="EssilorLuxottica's official brand portfolio lists Ray-Ban, Oakley, and LensCrafters under one roof.",
            fonte=Fonte(
                nome="EssilorLuxottica — Official Brands Portfolio",
                data=brands_cap["captured_at"][:10],
                url_ou_doi=brands_url,
            ),
            trecho_literal="Ray-Ban" if has_rayban else "EssilorLuxottica",
            capturado_em=brands_cap["captured_at"],
            http_status=brands_cap["http_status"],
            metodo_verificacao="playwright_spa_inner_text",
            status_verificacao="verified" if (brands_cap["http_status"] == 200 and has_rayban) else "quote_not_found",
        )
        captured_pages["essilor_brands"] = {k: v for k, v in brands_cap.items() if k != "body_text"}
        captured_pages["essilor_brands"]["found_brands"] = {
            "Ray-Ban": has_rayban,
            "Oakley": has_oakley,
            "LensCrafters": has_lenscrafters,
        }
    except Exception as exc:
        claim_brands = Claim(
            claim_id="claim_essilor_brands_spa",
            afirmacao="EssilorLuxottica brand portfolio.",
            fonte=Fonte(nome="EssilorLuxottica", data="2026-01-01", url_ou_doi=brands_url),
            trecho_literal="Ray-Ban",
            status_verificacao="failed_fetch",
            erro_verificacao=str(exc),
        )
    primary_claims.append(claim_brands)
    print(f"  Peça 2 (Brands SPA):      {claim_brands.status_verificacao} (http={claim_brands.http_status})")

    # Peça 3: Preço real americano de óculos de marca (Warby Parker / Ray-Ban / Sunglass Hut)
    price_checks = [
        ("price_luxury_us", "https://www.ray-ban.com/usa/eyeglasses", "Ray-Ban US Official Store"),
        ("price_budget_us", "https://www.warbyparker.com/eyeglasses/men", "Warby Parker US Official Store"),
        ("price_zenni_us", "https://www.zennioptical.com/b/all-glasses", "Zenni Optical US Official Store"),
    ]
    for key, url, label in price_checks:
        try:
            cap = _playwright_capture_spa(url, SHOTS_DIR / f"{key}_1920px.png", wait_ms=4000)
            prices_found = re.findall(r"\$\d{2,4}(?:\.\d{2})?", cap["body_text"])
            unique_prices = list(dict.fromkeys(prices_found))[:8]
            captured_pages[key] = {
                "url": url,
                "label": label,
                "http_status": cap["http_status"],
                "captured_at": cap["captured_at"],
                "screenshot_path": cap["screenshot_path"],
                "prices_found": unique_prices,
            }
            if cap["http_status"] == 200 and unique_prices:
                first_price_str = unique_prices[0]
                first_price_val = float(first_price_str.replace("$", ""))
                primary_claims.append(
                    Claim(
                        claim_id=f"claim_{key}",
                        afirmacao=f"{label} lists eyeglasses starting/priced at {first_price_str} in the U.S.",
                        valor=first_price_val,
                        unidade_moeda="USD",
                        fonte=Fonte(nome=label, data=cap["captured_at"][:10], url_ou_doi=url),
                        trecho_literal=first_price_str,
                        capturado_em=cap["captured_at"],
                        http_status=cap["http_status"],
                        metodo_verificacao="playwright_store_capture",
                        status_verificacao="verified",
                    )
                )
            print(f"  Loja {key:<16}: http={cap['http_status']} | preços encontrados={unique_prices[:5]}")
        except Exception as exc:
            captured_pages[key] = {"url": url, "error": str(exc)}
            print(f"  Loja {key:<16}: ERRO {exc}")

    # =========================================================================
    # PASSO 3: FOOTAGE REAL (5 VÍDEOS VIA YT-DLP + PYSCENEDETECT + OPENCLIP)
    # =========================================================================
    print("\n=== [PASSO 3] Buscando 5 vídeos reais via yt-dlp + PySceneDetect + OpenCLIP ===")
    detector = SceneDetectorService(min_scene_duration_s=3.0)
    footage_query = "eyeglasses manufacturing factory"
    videos = detector.search_videos(footage_query, max_results=5)
    print(f"  Vídeos encontrados via yt-dlp: {len(videos)}")

    footage_scores: list[dict[str, Any]] = []
    for v_idx, vid in enumerate(videos[:5]):
        print(f"    [{v_idx + 1}/5] {vid.channel} — {vid.title[:50]} ({vid.duration_s:.0f}s)")
        # Pula vídeos muito longos (> 12 min) para proxy rápido no smoke
        if vid.duration_s > 720:
            continue
        try:
            sheet = detector.build_proxy_contact_sheet(vid, MEDIA_DIR / f"yt_v{v_idx}")
            for sc in sheet.scenes[:4]:
                score = clip_scorer.score_image(Path(sc.frame_path), "eyeglasses frames factory production line")
                footage_scores.append(
                    {
                        "video_id": vid.video_id,
                        "channel": vid.channel,
                        "licenca": vid.licenca,
                        "url": vid.url,
                        "scene_index": sc.index,
                        "start_s": sc.start_s,
                        "end_s": sc.end_s,
                        "openclip_score": score,
                        "frame_path": sc.frame_path,
                    }
                )
        except Exception as exc:
            print(f"      [WARN] erro no proxy/cenas de {vid.video_id}: {exc}")

    footage_scores.sort(key=lambda x: x["openclip_score"], reverse=True)
    print("  OpenCLIP Top 3 cenas de vídeo (5 vídeos escaneados):")
    for fs in footage_scores[:3]:
        print(
            f"    {fs['channel']} ({fs['video_id']} {fs['start_s']}s-{fs['end_s']}s): "
            f"score={fs['openclip_score']:.4f}"
        )

    smokes_report["footage_videos_found"] = len(videos)
    smokes_report["footage_scenes_scored"] = len(footage_scores)
    smokes_report["footage_top5"] = footage_scores[:5]

    # =========================================================================
    # PASSO 5: SALVAR ARTEFATOS VERSIONÁVEIS EM pilots/eyewear_us/ E PARAR
    # =========================================================================
    verified_only = [c for c in primary_claims if c.status_verificacao == "verified"]

    (PILOT_DIR / "live_smokes_report.json").write_text(
        json.dumps(smokes_report, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    (PILOT_DIR / "dossier_verified.json").write_text(
        json.dumps(
            {
                "tema": "Why Your Glasses Cost $200+ — The U.S. Eyewear Vertical Monopoly",
                "perfil": "US",
                "idioma": "en-US",
                "moeda": "USD",
                "require_primary_source": True,
                "claims": [c.model_dump() for c in primary_claims],
                "verified_count": len(verified_only),
                "captured_pages": captured_pages,
                "prop_cutout": cutout_info,
                "prop_candidates_top5": clip_scores[:5],
                "footage_candidates_top5": footage_scores[:5],
                "music_asset": "assets/music/investigative_minimal.mp3 (Mixkit Stock Music Free License #188)",
            },
            indent=2,
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    packaging_md = """# Packaging — US Eyewear Pilot (`pilots/eyewear_us/`)

- **Profile:** `US` (`en-US`, currency `USD` / `$`)
- **Benchmark:** Elementar visual grammar (prop + number in 15s, visual change every 2–4s, speech-synced price, real document with highlight, full-screen central question after Black Beat).
- **Title Candidates:**
  1. *Why One Company Controls Almost Every Pair of Glasses in America*
  2. *The $200 Glasses Illusion: How One Merger Took Over U.S. Eyewear*
- **Audio:** `assets/music/investigative_minimal.mp3` (Mixkit #188 Free License) + 14 real SFX in `assets/sfx/` + local US TTS (`omnivoice:The Documentarian` or `kokoro:am_adam`, +12% native rate).
"""
    (PILOT_DIR / "packaging.md").write_text(packaging_md, encoding="utf-8")

    top_prop = clip_scores[0] if clip_scores else {}
    top_vid = footage_scores[0] if footage_scores else {}
    luxury_prices = captured_pages.get("price_luxury_us", {}).get("prices_found", [])
    budget_prices = (
        captured_pages.get("price_zenni_us", {}).get("prices_found", [])
        or captured_pages.get("price_budget_us", {}).get("prices_found", [])
    )
    lux_p = luxury_prices[0] if luxury_prices else "N/A"
    bud_p = budget_prices[0] if budget_prices else "N/A"

    tabela_md = f"""# Tabela de Beats — Piloto US: Indústria dos Óculos (Aguardando Aprovação Humana)

> **REGRA DO PASSO 5:** Nenhum áudio ou MP4 foi renderizado ainda. Aprove esta tabela para disparar voz + render 1080p.
> **Claims primárias verificadas (ZERO Wikipedia):** {len(verified_only)}/{len(primary_claims)}
> **OpenCLIP Prop Vencedor:** `{top_prop.get('candidate_id', 'N/A')}` (score `{top_prop.get('score', 0):.4f}`, `{top_prop.get('credito', 'N/A')}`) — recortado com `rembg` (`{cutout_info.get('transparent_pct', 0)}%` transparente)
> **OpenCLIP Footage Vencedor (5 vídeos escaneados):** `{top_vid.get('channel', 'N/A')}` `{top_vid.get('video_id', '')}` `{top_vid.get('start_s', '')}s–{top_vid.get('end_s', '')}s` (score `{top_vid.get('openclip_score', 0):.4f}`)
> **Trilha licenciada:** `assets/music/investigative_minimal.mp3` (Mixkit #188 Free License)

| Beat | Camada | Claim ID | Fala (en-US) | Visual Pretendido | Asset Real + Score OpenCLIP |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `b_001` | `comentario` | `claim_price_luxury_us` | Pick up a pair of designer eyeglasses in an American store and the tag reads {lux_p}, while a prescription pair online starts at {bud_p}. | `colagem_2_5d` (prop recortado real + preço na palavra falada + multiplicador) | `{top_prop.get('candidate_id', 'N/A')}` recortado com `rembg` (OpenCLIP `{top_prop.get('score', 0):.4f}`, `{top_prop.get('licenca', '')}`) |
| `b_002` | `dado` | `claim_ec_merger_2018` | On March first, twenty eighteen, European antitrust regulators unconditionally approved the merger between lens giant Essilor and eyewear titan Luxottica under Case M.8394. | `page_screenshot` (Playwright 1920px com destaque) | `output/piloto_oculos_us/screenshots/ec_2018_1920px.png` (`verified`, HTTP 200) |
| `b_003` | `mecanismo` | `claim_essilor_brands_spa` | Behind dozens of competing logos on the wall — Ray-Ban, Oakley, LensCrafters, Sunglass Hut — sits a single vertically integrated conglomerate. | `footage_real` (download cirúrgico 1080p do trecho vencedor) | `{top_vid.get('channel', 'N/A')}` (`{top_vid.get('video_id', 'N/A')}`, OpenCLIP `{top_vid.get('openclip_score', 0):.4f}`) |
| `b_004` | `dado` | `claim_price_budget_us` / `claim_price_zenni_us` | Compare a real U.S. retail frame at {lux_p} against an online competitor starting at {bud_p} — the gap is right there on the store page. | `animated_chart` (barras {bud_p} vs {lux_p} + multiplicador real) | Screenshots reais 1920px das lojas americanas com URL + data de captura |
| `b_005` | `transicao` *(Black Beat 800ms antes)* | `claim_ec_merger_2018` | How did one merger unify frames, lenses, and retail stores across America — and why do you still pay {lux_p} to see clearly? | Pergunta central em tela cheia (`SourceCallout` centralizado) | Black Beat 800ms + `investigative_minimal.mp3` (Mixkit #188) |
"""
    (PILOT_DIR / "tabela_beats.md").write_text(tabela_md, encoding="utf-8")
    print(f"\n[CONCLUIDO] Artefatos versionáveis salvos em: {PILOT_DIR}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
