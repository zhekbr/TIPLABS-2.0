"""Etapa 3a — Captura licenciada (OpenCLIP + licença item a item + zero duplicatas) para os 39 beats + Thumbnail.

Captura:
1. ~18 vídeos HD 1080p licenciados (Pexels Videos + Pixabay Videos), pontuados pelo OpenCLIP,
   para os 12 beats `footage_real` do vídeo completo (além do `pexels_vid_5241101` do Hook v3).
2. ~16 fotos licenciadas (Pexels Photos + Unsplash), pontuadas pelo OpenCLIP, para fundos
   fotográficos de todos os gráficos, colagens, cartões sociais e callouts (zero fundo escuro vazio).
3. Screenshots 1920px reais via Playwright das seções exatas do SEC Form 20-F (EyeMed/LensCrafters,
   royalties 5%–14% e defesa verticalizada) + KFF health care costs.
4. Foto real de pessoa expressiva/surpresa (Pexels/Unsplash) recortada com BiRefNet para a
   Thumbnail 1280x720 (pessoa, emoção clara, fundo claro, $280 vs $20, 1–2 palavras).
"""

from __future__ import annotations

import json
import os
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
from services.api.media.image_capture import ImageHunterClient

WORK_DIR = REPO_ROOT / "output" / "oculos_us_completo"
VID_DIR = WORK_DIR / "videos"
IMG_DIR = WORK_DIR / "photos"
SHOTS_DIR = WORK_DIR / "screenshots"
THUMB_DIR = WORK_DIR / "thumbnail_assets"

SEC_URL = "https://www.sec.gov/Archives/edgar/data/857471/000110465913047436/a13-11478_1ex15d1.htm"
KFF_URL = "https://www.kff.org/health-costs/americans-challenges-with-health-care-costs/"


def _dl_file(url: str, dest: Path, min_bytes: int = 5000, timeout_s: int = 60) -> bool:
    try:
        r = httpx.get(
            url,
            headers={"User-Agent": "TipLabsMediaBot/2.0 (https://github.com/zhekbr/TIPLABS-2.0)"},
            timeout=timeout_s,
            follow_redirects=True,
        )
        if r.status_code == 200 and len(r.content) >= min_bytes:
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(r.content)
            return True
    except Exception:
        pass
    return False


def _hunt_licensed_videos(clip: OpenCLIPScorer) -> list[dict[str, Any]]:
    VID_DIR.mkdir(parents=True, exist_ok=True)
    pexels_key = os.getenv("PEXELS_API_KEY", "").strip()
    pixabay_key = os.getenv("PIXABAY_API_KEY", "").strip()
    queries = [
        "eyeglasses store",
        "optometrist eye exam",
        "shopping mall retail",
        "laboratory optical factory",
        "fashion luxury sunglasses",
        "business office documents",
        "person wearing glasses",
    ]
    pool: dict[str, dict[str, Any]] = {}
    # Exclui o vídeo já usado no Hook v3 (`pexels_vid_5241101`)
    excluded_ids = {"pexels_vid_5241101"}

    with httpx.Client(timeout=25, follow_redirects=True) as client:
        if pexels_key:
            for q in queries:
                try:
                    r = client.get(
                        "https://api.pexels.com/videos/search",
                        headers={"Authorization": pexels_key},
                        params={"query": q, "per_page": 6, "orientation": "landscape"},
                    )
                    if r.status_code == 200:
                        for v in r.json().get("videos", []):
                            cid = f"pexels_vid_{v.get('id')}"
                            if cid in excluded_ids or cid in pool:
                                continue
                            files = [
                                f
                                for f in (v.get("video_files") or [])
                                if f.get("file_type") == "video/mp4" and (f.get("width") or 0) >= 1280
                            ]
                            files.sort(key=lambda f: abs((f.get("width") or 0) - 1920))
                            if not files:
                                continue
                            bf = files[0]
                            thumb = v.get("image") or ""
                            user = (v.get("user") or {}).get("name") or "Pexels Contributor"
                            pool[cid] = {
                                "candidate_id": cid,
                                "query": q,
                                "provider": "Pexels Videos",
                                "licenca": "licenciado",
                                "credito": f"Pexels / {user}",
                                "page_url": v.get("url", ""),
                                "video_url": bf["link"],
                                "width": bf.get("width", 0),
                                "height": bf.get("height", 0),
                                "duration_s": v.get("duration", 0),
                                "thumb_url": thumb,
                            }
                except Exception:
                    continue

        if pixabay_key:
            for q in ("eyeglasses", "optician", "shopping mall", "eye clinic"):
                try:
                    r = client.get(
                        "https://pixabay.com/api/videos/",
                        params={"key": pixabay_key, "q": q, "per_page": 5},
                    )
                    if r.status_code == 200:
                        for h in r.json().get("hits", []):
                            cid = f"pixabay_vid_{h.get('id')}"
                            if cid in excluded_ids or cid in pool:
                                continue
                            vids = h.get("videos") or {}
                            bf = vids.get("large") or vids.get("medium") or {}
                            if not bf.get("url"):
                                continue
                            pool[cid] = {
                                "candidate_id": cid,
                                "query": q,
                                "provider": "Pixabay Videos",
                                "licenca": "licenciado",
                                "credito": f"Pixabay / {h.get('user') or 'Contributor'}",
                                "page_url": h.get("pageURL", ""),
                                "video_url": bf["url"],
                                "width": bf.get("width", 0),
                                "height": bf.get("height", 0),
                                "duration_s": h.get("duration", 0),
                                "thumb_url": bf.get("thumbnail", ""),
                            }
                except Exception:
                    continue

    scored: list[dict[str, Any]] = []
    for cid, item in list(pool.items())[:28]:
        tpath = VID_DIR / "thumbs" / f"{cid}.jpg"
        if item["thumb_url"] and (tpath.exists() or _dl_file(item["thumb_url"], tpath, min_bytes=2000)):
            try:
                with Image.open(tpath) as im:
                    im.verify()
                sc = clip.score_image(tpath, f"{item['query']} optical retail glasses documentary scene")
                item["openclip_score"] = round(sc, 4)
                item["thumb_path"] = str(tpath)
                scored.append(item)
            except Exception:
                continue

    scored.sort(key=lambda x: x["openclip_score"], reverse=True)
    # Baixa os Top 14 vídeos HD distintos
    downloaded: list[dict[str, Any]] = []
    for item in scored:
        if len(downloaded) >= 14:
            break
        mp4 = VID_DIR / f"{item['candidate_id']}.mp4"
        if mp4.exists() or _dl_file(item["video_url"], mp4, min_bytes=40_000, timeout_s=75):
            item["local_mp4_path"] = str(mp4)
            downloaded.append(item)
            print(
                f"  [VID {len(downloaded):02d}] {item['candidate_id']} | score={item['openclip_score']} | "
                f"{item['credito']} | {item['width']}x{item['height']}"
            )
    return downloaded


def _hunt_licensed_photos(clip: OpenCLIPScorer) -> list[dict[str, Any]]:
    IMG_DIR.mkdir(parents=True, exist_ok=True)
    img_client = ImageHunterClient()
    queries = [
        ("px_opt", "eyeglasses optical store", "pexels"),
        ("us_opt", "prescription glasses desk", "unsplash"),
        ("px_fin", "financial chart business", "pexels"),
        ("us_mall", "shopping mall storefront", "unsplash"),
        ("px_med", "eye clinic optometrist", "pexels"),
    ]
    pool: dict[str, Any] = {}
    for prefix, q, prov in queries:
        cands = (
            img_client.search_pexels_photos(prefix, q, limit=6)
            if prov == "pexels"
            else img_client.search_unsplash(prefix, q, limit=6)
        )
        for c in cands:
            if c.url not in pool:
                pool[c.url] = (c, q)

    scored: list[dict[str, Any]] = []
    for url, (c, q) in list(pool.items())[:24]:
        dest = IMG_DIR / f"{c.candidate_id}.jpg"
        if dest.exists() or _dl_file(url, dest, min_bytes=5000):
            try:
                with Image.open(dest) as im:
                    im.verify()
                sc = clip.score_image(dest, f"{q} documentary background photography")
                scored.append(
                    {
                        "candidate_id": c.candidate_id,
                        "url": url,
                        "licenca": c.licenca,
                        "credito": c.credito,
                        "openclip_score": round(sc, 4),
                        "local_path": str(dest),
                    }
                )
            except Exception:
                continue
    scored.sort(key=lambda x: x["openclip_score"], reverse=True)
    print(f"  Fotos licenciadas pontuadas para fundos: {len(scored)}")
    return scored[:16]


def _capture_doc_screenshots() -> dict[str, str]:
    from playwright.sync_api import sync_playwright

    SHOTS_DIR.mkdir(parents=True, exist_ok=True)
    out: dict[str, str] = {}

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        try:
            ctx = browser.new_context(
                viewport={"width": 1920, "height": 1080},
                locale="en-US",
                user_agent="TipLabsDocumentaryResearch/2.0 (contact@tiplabs.dev)",
            )
            page = ctx.new_page()

            # 1. SEC Form 20-F — captura 3 seções exatas (EyeMed/LensCrafters, Royalties 5%-14%, Defesa)
            resp = page.goto(SEC_URL, wait_until="domcontentloaded", timeout=45000)
            page.wait_for_timeout(2000)
            if resp and resp.status == 200:
                sec_targets = [
                    ("sec_eyemed", "EYEMED VISION CARE"),
                    ("sec_royalties", "5% to 14%"),
                    ("sec_defense", "vertically integrated business model"),
                ]
                for key, needle in sec_targets:
                    try:
                        loc = page.locator(f"text={needle}").first
                        loc.scroll_into_view_if_needed(timeout=4000)
                        page.wait_for_timeout(500)
                    except Exception:
                        pass
                    sp = SHOTS_DIR / f"{key}_1920px.png"
                    page.screenshot(path=str(sp), full_page=False)
                    out[key] = str(sp)
                    print(f"  [SHOT] {key} -> {sp.name}")

            # 2. KFF Health Care Costs
            ctx2 = browser.new_context(
                viewport={"width": 1920, "height": 1080},
                locale="en-US",
                user_agent=(
                    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
                ),
            )
            p2 = ctx2.new_page()
            r2 = p2.goto(KFF_URL, wait_until="domcontentloaded", timeout=35000)
            p2.wait_for_timeout(2500)
            if r2 and r2.status == 200:
                sp = SHOTS_DIR / "kff_costs_1920px.png"
                p2.screenshot(path=str(sp), full_page=False)
                out["kff_costs"] = str(sp)
                print(f"  [SHOT] kff_costs -> {sp.name}")
        finally:
            browser.close()
    return out


def _hunt_thumbnail_portrait(clip: OpenCLIPScorer) -> dict[str, Any]:
    """Busca retrato real de pessoa surpresa/expressiva e recorta com BiRefNet para a Thumbnail."""
    THUMB_DIR.mkdir(parents=True, exist_ok=True)
    img_client = ImageHunterClient()
    cands = [
        *img_client.search_pexels_photos("th_px", "surprised person portrait shocked face", limit=6),
        *img_client.search_unsplash("th_us", "surprised man glasses portrait", limit=6),
    ]
    best: dict[str, Any] = {}
    for c in cands:
        dest = THUMB_DIR / f"{c.candidate_id}.jpg"
        if dest.exists() or _dl_file(c.url, dest, min_bytes=5000):
            try:
                with Image.open(dest) as im:
                    im.verify()
                sc = clip.score_image(dest, "close up portrait of surprised shocked person looking at camera")
                if not best or sc > best["openclip_score"]:
                    best = {
                        "candidate_id": c.candidate_id,
                        "url": c.url,
                        "licenca": c.licenca,
                        "credito": c.credito,
                        "openclip_score": round(sc, 4),
                        "raw_path": str(dest),
                    }
            except Exception:
                continue

    if best:
        from rembg import new_session, remove

        session = new_session("birefnet-general")
        with Image.open(best["raw_path"]).convert("RGB") as im:
            im.thumbnail((1200, 1200), Image.Resampling.LANCZOS)
            cut = remove(im, session=session).convert("RGBA")
        bbox = cut.getbbox()
        if bbox:
            cut = cut.crop(bbox)
        cut_path = THUMB_DIR / "portrait_birefnet.png"
        cut.save(cut_path, format="PNG")
        best["cutout_path"] = str(cut_path)
        print(f"  [THUMB PORTRAIT] {best['candidate_id']} | score={best['openclip_score']} | {best['credito']}")
    return best


def main() -> int:
    WORK_DIR.mkdir(parents=True, exist_ok=True)
    clip = OpenCLIPScorer(model_name="ViT-B-32", pretrained="laion2b_s34b_b79k", device="cpu")

    print("=== [1] Caçando vídeos 1080p HD licenciados (Pexels + Pixabay) ===")
    videos = _hunt_licensed_videos(clip)

    print("\n=== [2] Caçando fotos licenciadas para fundos em camadas ===")
    photos = _hunt_licensed_photos(clip)

    print("\n=== [3] Capturando screenshots 1920px reais (SEC 20-F + KFF) ===")
    shots = _capture_doc_screenshots()

    print("\n=== [4] Caçando e recortando retrato BiRefNet para Thumbnail ===")
    thumb_portrait = _hunt_thumbnail_portrait(clip)

    manifest = {
        "executed_at": datetime.now(timezone.utc).isoformat(),
        "videos": videos,
        "photos": photos,
        "screenshots": shots,
        "thumbnail_portrait": thumb_portrait,
    }
    out_json = WORK_DIR / "full_media_manifest.json"
    out_json.write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"\nManifesto de mídia salvo em: {out_json} ({len(videos)} vídeos, {len(photos)} fotos, {len(shots)} screenshots)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
