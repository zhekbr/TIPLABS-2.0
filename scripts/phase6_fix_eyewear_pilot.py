"""Correções obrigatórias do piloto US (Óculos) antes da aprovação humana.

Executa capturas reais ao vivo (sem mocks):
1. Preço caro americano sem 403 via Playwright: tenta LensCrafters e FramesDirect (RB5169).
2. Confere embalagem exata na Zenni Optical (frame-only vs par online).
3. Captura EssilorLuxottica /en/brands/ dispensando banner de cookies e rolando SPA;
   também verifica texto da EC IP/18/1442 como fonte primária alternativa.
4. Busca footage licenciado (Pexels Videos + Pixabay Videos), pontua com OpenCLIP real
   e baixa o clipe HD vencedor com licença, autor e URL registrados.
"""

from __future__ import annotations

import json
import os
import re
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

from services.api.media.clip_scorer import OpenCLIPScorer

WORK_DIR = REPO_ROOT / "output" / "piloto_oculos_us"
SHOTS_DIR = WORK_DIR / "screenshots"
MEDIA_DIR = WORK_DIR / "media"
STOCK_VID_DIR = MEDIA_DIR / "stock_video_candidates"


def _dismiss_cookies(page: Any) -> list[str]:
    """Tenta dispensar banners comuns de cookies (OneTrust, Cookiebot, botões Accept/Reject)."""
    clicked: list[str] = []
    selectors = [
        "#onetrust-accept-btn-handler",
        "#onetrust-reject-all-handler",
        "button:has-text('Accept All')",
        "button:has-text('Accept all')",
        "button:has-text('Accept Cookies')",
        "button:has-text('Allow all')",
        "button:has-text('I Agree')",
        "button:has-text('Reject All')",
        "button:has-text('Continue without accepting')",
        "[aria-label='Close']",
    ]
    for sel in selectors:
        try:
            loc = page.locator(sel).first
            if loc.is_visible(timeout=800):
                loc.click(timeout=2000)
                clicked.append(sel)
                page.wait_for_timeout(800)
                break
        except Exception:
            continue
    return clicked


def capture_page_playwright(
    url: str,
    out_png: Path,
    *,
    wait_ms: int = 4000,
    scroll_steps: int = 4,
) -> dict[str, Any]:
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
            try:
                resp = page.goto(url, wait_until="domcontentloaded", timeout=35000)
                status = resp.status if resp is not None else 0
            except Exception as exc:
                return {
                    "url": url,
                    "http_status": 0,
                    "error": str(exc)[:200],
                    "captured_at": captured_at,
                }

            page.wait_for_timeout(wait_ms)
            cookies_clicked = _dismiss_cookies(page)

            # Rola a página para acionar renderização SPA / lazy-load
            for step in range(scroll_steps):
                try:
                    page.evaluate(f"window.scrollTo(0, document.body.scrollHeight * {(step + 1) / (scroll_steps + 1):.2f})")
                    page.wait_for_timeout(700)
                except Exception:
                    break
            try:
                page.evaluate("window.scrollTo(0, 0)")
                page.wait_for_timeout(700)
            except Exception:
                pass

            body_text = ""
            try:
                body_text = page.inner_text("body")
            except Exception:
                pass
            title = ""
            try:
                title = page.title()
            except Exception:
                pass

            page.screenshot(path=str(out_png), full_page=False)
            prices = re.findall(r"\$\d{1,4}(?:,\d{3})*(?:\.\d{2})?", body_text)
            return {
                "url": page.url,
                "requested_url": url,
                "http_status": status,
                "title": title,
                "captured_at": captured_at,
                "screenshot_path": str(out_png),
                "cookies_clicked": cookies_clicked,
                "body_len": len(body_text),
                "prices_found": list(dict.fromkeys(prices))[:25],
                "body_text": body_text,
            }
        finally:
            browser.close()


def hunt_licensed_stock_videos(query: str) -> list[dict[str, Any]]:
    """Busca vídeos licenciados no Pexels Videos e Pixabay Videos e pontua com OpenCLIP real."""
    STOCK_VID_DIR.mkdir(parents=True, exist_ok=True)
    candidates: list[dict[str, Any]] = []

    pexels_key = os.getenv("PEXELS_API_KEY", "").strip()
    pixabay_key = os.getenv("PIXABAY_API_KEY", "").strip()

    with httpx.Client(timeout=25, follow_redirects=True) as client:
        if pexels_key:
            for q in ("eyeglasses optical store", "glasses optician"):
                try:
                    r = client.get(
                        "https://api.pexels.com/videos/search",
                        headers={"Authorization": pexels_key},
                        params={"query": q, "per_page": 6, "orientation": "landscape"},
                    )
                    if r.status_code == 200:
                        for v in r.json().get("videos", []):
                            vid_id = str(v.get("id"))
                            files = v.get("video_files", [])
                            hd = [
                                f for f in files
                                if f.get("file_type") == "video/mp4"
                                and (f.get("width") or 0) >= 1280
                            ]
                            hd.sort(key=lambda f: abs((f.get("width") or 0) - 1920))
                            if not hd:
                                continue
                            best_file = hd[0]
                            thumb = v.get("image") or (v.get("video_pictures") or [{}])[0].get("picture")
                            user_name = (v.get("user") or {}).get("name") or "Pexels Contributor"
                            candidates.append(
                                {
                                    "candidate_id": f"pexels_vid_{vid_id}",
                                    "provider": "Pexels Videos",
                                    "licenca": "licenciado",
                                    "license_detail": "Pexels License (commercial use permitted, no attribution required)",
                                    "credito": f"Pexels / {user_name}",
                                    "page_url": v.get("url", ""),
                                    "video_url": best_file["link"],
                                    "width": best_file.get("width", 0),
                                    "height": best_file.get("height", 0),
                                    "duration_s": v.get("duration", 0),
                                    "thumb_url": thumb,
                                }
                            )
                except Exception as exc:
                    print(f"  [Pexels Videos err] {q}: {exc}")

        if pixabay_key:
            for q in ("eyeglasses", "glasses store"):
                try:
                    r = client.get(
                        "https://pixabay.com/api/videos/",
                        params={"key": pixabay_key, "q": q, "per_page": 6},
                    )
                    if r.status_code == 200:
                        for h in r.json().get("hits", []):
                            vid_id = str(h.get("id"))
                            vids = h.get("videos") or {}
                            best = vids.get("large") or vids.get("medium") or {}
                            if not best.get("url"):
                                continue
                            thumb = best.get("thumbnail") or ""
                            user_name = h.get("user") or "Pixabay Contributor"
                            candidates.append(
                                {
                                    "candidate_id": f"pixabay_vid_{vid_id}",
                                    "provider": "Pixabay Videos",
                                    "licenca": "licenciado",
                                    "license_detail": "Pixabay Content License (commercial use permitted)",
                                    "credito": f"Pixabay / {user_name}",
                                    "page_url": h.get("pageURL", ""),
                                    "video_url": best["url"],
                                    "width": best.get("width", 0),
                                    "height": best.get("height", 0),
                                    "duration_s": h.get("duration", 0),
                                    "thumb_url": thumb,
                                }
                            )
                except Exception as exc:
                    print(f"  [Pixabay Videos err] {q}: {exc}")

    # Deduplica por candidate_id
    uniq: dict[str, dict[str, Any]] = {}
    for c in candidates:
        uniq[c["candidate_id"]] = c
    candidates = list(uniq.values())
    print(f"  Vídeos licenciados encontrados (Pexels+Pixabay): {len(candidates)}")

    # Baixa thumbnails e pontua com OpenCLIP real
    clip_scorer = OpenCLIPScorer(model_name="ViT-B-32", pretrained="laion2b_s34b_b79k", device="cpu")
    scored: list[dict[str, Any]] = []
    with httpx.Client(timeout=25, follow_redirects=True) as client:
        for c in candidates:
            turl = c.get("thumb_url")
            if not turl:
                continue
            tpath = STOCK_VID_DIR / f"{c['candidate_id']}.jpg"
            try:
                if not tpath.exists():
                    resp = client.get(turl)
                    if resp.status_code != 200 or len(resp.content) < 2000:
                        continue
                    tpath.write_bytes(resp.content)
                with Image.open(tpath) as im:
                    im.verify()
                score = clip_scorer.score_image(tpath, query)
                c["openclip_score"] = round(score, 4)
                c["thumb_path"] = str(tpath)
                scored.append(c)
            except Exception as exc:
                print(f"  [thumb/clip err] {c['candidate_id']}: {exc}")

    scored.sort(key=lambda x: x["openclip_score"], reverse=True)

    # Baixa o MP4 HD vencedor
    if scored:
        winner = scored[0]
        mp4_dest = MEDIA_DIR / f"footage_licensed_{winner['candidate_id']}.mp4"
        if not mp4_dest.exists():
            with httpx.Client(timeout=60, follow_redirects=True) as client:
                r = client.get(winner["video_url"])
                if r.status_code == 200 and len(r.content) > 50_000:
                    mp4_dest.write_bytes(r.content)
        if mp4_dest.exists():
            winner["local_mp4_path"] = str(mp4_dest)
            winner["local_mp4_bytes"] = mp4_dest.stat().st_size
            print(
                f"  Vencedor Footage Licenciado: {winner['candidate_id']} | "
                f"score={winner['openclip_score']} | {winner['credito']} | "
                f"{winner['width']}x{winner['height']} ({winner['local_mp4_bytes'] // 1024} KB)"
            )
    return scored


def main() -> int:
    report: dict[str, Any] = {"executed_at": datetime.now(timezone.utc).isoformat()}

    print("=== [1] Captura de preço caro americano (LensCrafters + FramesDirect RB5169) ===")
    luxury_targets = [
        ("lenscrafters_rayban", "https://www.lenscrafters.com/lc-us/eyeglasses/ray-ban", SHOTS_DIR / "price_lenscrafters_1920px.png"),
        ("framesdirect_rb5169", "https://www.framesdirect.com/ray-ban-rb5169-eyeglasses", SHOTS_DIR / "price_framesdirect_rb5169_1920px.png"),
        ("framesdirect_rayban_list", "https://www.framesdirect.com/eyeglasses/ray-ban", SHOTS_DIR / "price_framesdirect_list_1920px.png"),
    ]
    luxury_results: dict[str, Any] = {}
    for key, url, png in luxury_targets:
        res = capture_page_playwright(url, png, wait_ms=4500, scroll_steps=3)
        body = res.pop("body_text", "")
        res["body_snippet"] = re.sub(r"\s+", " ", body)[:800]
        luxury_results[key] = res
        print(
            f"  {key}: HTTP {res.get('http_status')} | title={res.get('title', '')[:60]} | "
            f"prices={res.get('prices_found', [])[:8]}"
        )
        # Se encontrou preço na FramesDirect RB5169 ou LensCrafters, salva texto completo para auditoria
        if res.get("http_status") == 200 and res.get("prices_found"):
            (WORK_DIR / f"{key}_body.txt").write_text(body, encoding="utf-8")
    report["luxury_captures"] = luxury_results

    print("\n=== [2] Conferir embalagem/preço exato na Zenni Optical ===")
    zenni_res = capture_page_playwright(
        "https://www.zennioptical.com/b/all-glasses",
        SHOTS_DIR / "price_zenni_us_1920px.png",
        wait_ms=4000,
        scroll_steps=2,
    )
    zenni_body = zenni_res.pop("body_text", "")
    (WORK_DIR / "zenni_body.txt").write_text(zenni_body, encoding="utf-8")
    zenni_res["body_snippet"] = re.sub(r"\s+", " ", zenni_body)[:800]
    report["zenni_capture"] = zenni_res
    print(f"  zenni: HTTP {zenni_res.get('http_status')} | prices={zenni_res.get('prices_found', [])[:10]}")

    print("\n=== [3] Captura EssilorLuxottica /en/brands/ com cookie dismiss + scroll ===")
    el_res = capture_page_playwright(
        "https://www.essilorluxottica.com/en/brands/",
        SHOTS_DIR / "essilorluxottica_brands_1920px.png",
        wait_ms=5000,
        scroll_steps=6,
    )
    el_body = el_res.pop("body_text", "")
    (WORK_DIR / "essilor_brands_body.txt").write_text(el_body, encoding="utf-8")
    brand_hits = {
        b: (b.lower() in el_body.lower())
        for b in ("Ray-Ban", "Oakley", "LensCrafters", "Sunglass Hut", "Essilor", "Luxottica")
    }
    el_res["brand_hits"] = brand_hits
    el_res["body_snippet"] = re.sub(r"\s+", " ", el_body)[:800]
    report["essilor_brands_capture"] = el_res
    print(
        f"  essilor_brands: HTTP {el_res.get('http_status')} | cookies={el_res.get('cookies_clicked')} | "
        f"body_len={el_res.get('body_len')} | hits={brand_hits}"
    )

    # Também checa quais marcas aparecem na página oficial da EC IP/18/1442 (já verificada HTTP 200)
    ec_res = capture_page_playwright(
        "https://ec.europa.eu/commission/presscorner/detail/en/ip_18_1442",
        SHOTS_DIR / "ec_2018_1920px.png",
        wait_ms=3000,
        scroll_steps=2,
    )
    ec_body = ec_res.pop("body_text", "")
    (WORK_DIR / "ec_2018_body.txt").write_text(ec_body, encoding="utf-8")
    ec_brand_hits = {
        b: (b.lower() in ec_body.lower())
        for b in ("Ray-Ban", "Oakley", "LensCrafters", "Sunglass Hut", "Essilor", "Luxottica", "Varilux", "Persol")
    }
    ec_res["brand_hits"] = ec_brand_hits
    report["ec_2018_capture"] = ec_res
    print(f"  ec_2018: HTTP {ec_res.get('http_status')} | hits={ec_brand_hits}")

    print("\n=== [4] Footage licenciado (Pexels Videos + Pixabay Videos) pontuado por OpenCLIP ===")
    stock_scored = hunt_licensed_stock_videos(
        "eyeglasses frames display optical store retail shop shelves eyewear"
    )
    report["licensed_footage_top5"] = stock_scored[:5]

    out_report = WORK_DIR / "phase6_fix_capture_report.json"
    out_report.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"\nRelatório salvo em: {out_report}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
