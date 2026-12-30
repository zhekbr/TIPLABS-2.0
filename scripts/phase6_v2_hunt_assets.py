"""Fase 6 v2 — Captura real e pontuação OpenCLIP das imagens em camadas para o Hook US (Óculos).

Captura com licença e crédito registrados item a item (ZERO placeholders/mocks):
1. Fundo de ótica real (Pexels/Unsplash) para b_001.
2. Fundo de loja/caixa/ótica real (Pexels/Unsplash) para b_006 (gráfico).
3. Recorte tight-crop (getbbox) do prop 1 (smoke_us_us_2) e recorte rembg + tight-crop
   de um SEGUNDO óculos real (smoke_us_us_1 / smoke_px_px_1) para o lado Zenni.
4. Prédio Berlaymont da Comissão Europeia em Bruxelas (Wikimedia Commons CC/PD).
5. Retrato real da Comissária Margrethe Vestager (Wikimedia Commons CC/PD).
6. Prédio da Federal Trade Commission (FTC) em Washington, D.C. (Wikimedia Commons PD/CC).
"""

from __future__ import annotations

import json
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
from services.api.media.cutout_service import CutoutService
from services.api.media.image_capture import ImageHunterClient

WORK_DIR = REPO_ROOT / "output" / "piloto_oculos_us"
V2_MEDIA_DIR = WORK_DIR / "media_v2"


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
            with Image.open(dest) as im:
                im.verify()
            return True
    except Exception:
        pass
    return False


def _tight_crop_rgba(src: Path, dst: Path, pad: int = 24) -> dict[str, Any]:
    """Remove bordas transparentes em excesso para o prop ocupar 100% do quadro."""
    with Image.open(src).convert("RGBA") as im:
        bbox = im.getbbox()
        if bbox:
            x0 = max(0, bbox[0] - pad)
            y0 = max(0, bbox[1] - pad)
            x1 = min(im.width, bbox[2] + pad)
            y1 = min(im.height, bbox[3] + pad)
            cropped = im.crop((x0, y0, x1, y1))
        else:
            cropped = im
        dst.parent.mkdir(parents=True, exist_ok=True)
        cropped.save(dst, format="PNG")
        return {"path": str(dst), "width": cropped.width, "height": cropped.height}


def _rank_and_pick(
    name: str,
    candidates: list[Any],
    clip_query: str,
    clip_scorer: OpenCLIPScorer,
    out_dir: Path,
    *,
    exclude_urls: set[str] | None = None,
) -> dict[str, Any]:
    out_dir.mkdir(parents=True, exist_ok=True)
    scored: list[dict[str, Any]] = []
    exclude = exclude_urls or set()
    for cand in candidates[:8]:
        if cand.url in exclude:
            continue
        ext = ".png" if cand.url.lower().split("?")[0].endswith(".png") else ".jpg"
        dest = out_dir / f"{name}_{cand.candidate_id}{ext}"
        if dest.exists() or _download_image(cand.url, dest):
            try:
                score = clip_scorer.score_image(dest, clip_query)
                scored.append(
                    {
                        "candidate_id": cand.candidate_id,
                        "url": cand.url,
                        "licenca": cand.licenca,
                        "credito": cand.credito,
                        "width": cand.width,
                        "height": cand.height,
                        "openclip_score": round(score, 4),
                        "local_path": str(dest),
                    }
                )
            except Exception:
                continue
    scored.sort(key=lambda x: x["openclip_score"], reverse=True)
    winner = scored[0] if scored else {}
    print(
        f"  [{name}] {len(scored)} pontuados | vencedor={winner.get('candidate_id')} "
        f"score={winner.get('openclip_score')} | {winner.get('credito')} ({winner.get('licenca')})"
    )
    return {"winner": winner, "top3": scored[:3]}


def _openverse_and_wm_score(
    name: str,
    query: str,
    clip_query: str,
    clip_scorer: OpenCLIPScorer,
    out_dir: Path,
) -> dict[str, Any]:
    """Busca fotos comerciais reais via Openverse (Wikimedia/Flickr CC/PD) + Wikimedia list=search e pontua com OpenCLIP."""
    import re
    import time

    out_dir.mkdir(parents=True, exist_ok=True)
    hdr = {"User-Agent": "TipLabsMediaBot/2.0 (https://github.com/zhekbr/TIPLABS-2.0; research@tiplabs.local)"}
    raw_items: list[dict[str, Any]] = []

    # 1. Openverse commercial API (inclui Wikimedia Commons, Flickr CC-BY/CC-BY-SA/CC0/PDM)
    try:
        r = httpx.get(
            "https://api.openverse.org/v1/images/",
            params={"q": query, "license_type": "commercial", "page_size": 10},
            headers=hdr,
            timeout=25,
        )
        if r.status_code == 200:
            for item in r.json().get("results", []):
                lic = str(item.get("license") or "").lower()
                if "nc" in lic or "nd" in lic:
                    continue
                url = item.get("url") or ""
                if not url or "hotel" in url.lower() or "silken" in url.lower():
                    continue
                creator = str(item.get("creator") or item.get("source") or "Openverse Contributor").strip()[:80]
                src = str(item.get("source") or "Openverse").strip()
                raw_items.append(
                    {
                        "candidate_id": f"ov_{item.get('id', '')[:12]}",
                        "url": url,
                        "dl_url": url,
                        "licenca": "dominio_publico" if lic in ("cc0", "pdm") else "cc",
                        "license_detail": f"{lic.upper()} {item.get('license_version', '')}".strip(),
                        "credito": f"{src} ({lic.upper()}) — {creator}",
                        "width": item.get("width") or 0,
                        "height": item.get("height") or 0,
                    }
                )
    except Exception as exc:
        print(f"  [{name} openverse err] {exc}")

    # 2. Wikimedia Commons API (list=search em namespace 6 -> prop=imageinfo)
    try:
        sr = httpx.get(
            "https://commons.wikimedia.org/w/api.php",
            params={
                "action": "query",
                "list": "search",
                "srnamespace": 6,
                "srsearch": query,
                "srlimit": 8,
                "format": "json",
            },
            headers=hdr,
            timeout=25,
        )
        titles = [s["title"] for s in (sr.json().get("query") or {}).get("search", []) if s.get("title")]
        if titles:
            ir = httpx.get(
                "https://commons.wikimedia.org/w/api.php",
                params={
                    "action": "query",
                    "titles": "|".join(titles[:8]),
                    "prop": "imageinfo",
                    "iiprop": "url|size|extmetadata",
                    "iiurlwidth": 1600,
                    "format": "json",
                },
                headers=hdr,
                timeout=25,
            )
            for pid, page in ((ir.json().get("query") or {}).get("pages") or {}).items():
                ii = (page.get("imageinfo") or [{}])[0]
                orig_url = ii.get("url") or ""
                dl_url = ii.get("thumburl") or orig_url
                if not any(orig_url.lower().endswith(ext) for ext in (".jpg", ".jpeg", ".png")):
                    continue
                meta = ii.get("extmetadata") or {}
                lic = (meta.get("LicenseShortName") or {}).get("value", "")
                low_lic = lic.lower()
                if not any(k in low_lic for k in ("cc by", "cc-by", "cc0", "public domain", "pd")):
                    continue
                if "nc" in low_lic or "nd" in low_lic:
                    continue
                artist = re.sub(
                    r"<[^>]+>", "", (meta.get("Artist") or {}).get("value", "Wikimedia Contributor")
                ).strip()[:80]
                raw_items.append(
                    {
                        "candidate_id": f"wm_{pid}",
                        "url": orig_url,
                        "dl_url": dl_url,
                        "licenca": "dominio_publico"
                        if ("pd" in low_lic or "public domain" in low_lic or "cc0" in low_lic)
                        else "cc",
                        "license_detail": lic,
                        "credito": f"Wikimedia Commons ({lic}) — {artist}",
                        "width": ii.get("width", 0),
                        "height": ii.get("height", 0),
                    }
                )
    except Exception as exc:
        print(f"  [{name} wm err] {exc}")

    scored: list[dict[str, Any]] = []
    seen_urls: set[str] = set()
    for item in raw_items:
        if item["url"] in seen_urls:
            continue
        seen_urls.add(item["url"])
        dest = out_dir / f"{name}_{item['candidate_id']}.jpg"
        try:
            if not dest.exists():
                time.sleep(0.35)
                resp = httpx.get(item["dl_url"], headers=hdr, timeout=25, follow_redirects=True)
                if resp.status_code != 200 or len(resp.content) < 5000:
                    continue
                dest.write_bytes(resp.content)
            with Image.open(dest) as im:
                im.verify()
            sc = clip_scorer.score_image(dest, clip_query)
            scored.append(
                {
                    "candidate_id": item["candidate_id"],
                    "url": item["url"],
                    "licenca": item["licenca"],
                    "license_detail": item["license_detail"],
                    "credito": item["credito"],
                    "width": item["width"],
                    "height": item["height"],
                    "openclip_score": round(sc, 4),
                    "local_path": str(dest),
                }
            )
            if len(scored) >= 8:
                break
        except Exception:
            continue

    scored.sort(key=lambda x: x["openclip_score"], reverse=True)
    winner = scored[0] if scored else {}
    print(
        f"  [{name}] {len(scored)} pontuados | vencedor={winner.get('candidate_id')} "
        f"score={winner.get('openclip_score')} | {winner.get('credito')} ({winner.get('licenca')})"
    )
    return {"winner": winner, "top3": scored[:3]}


def main() -> int:
    V2_MEDIA_DIR.mkdir(parents=True, exist_ok=True)
    img_client = ImageHunterClient()
    clip_scorer = OpenCLIPScorer(model_name="ViT-B-32", pretrained="laion2b_s34b_b79k", device="cpu")
    cutout_svc = CutoutService()

    report: dict[str, Any] = {"executed_at": datetime.now(timezone.utc).isoformat()}
    used_urls: set[str] = set()

    print("=== [1] Tight-crop do Prop 1 (Ray-Ban/Luxury) + Recorte real do Prop 2 (Zenni) ===")
    prop1_raw = WORK_DIR / "media" / "prop_eyeglasses_cutout_rembg.png"
    prop1_tight = _tight_crop_rgba(prop1_raw, V2_MEDIA_DIR / "prop1_luxury_tight.png")
    print(f"  Prop 1 tight-crop: {prop1_tight['width']}x{prop1_tight['height']}")
    report["prop1_tight"] = prop1_tight

    # Prop 2: usa segundo candidato real já baixado (smoke_us_us_1 — Unsplash Jocelyn Morales)
    prop2_src = WORK_DIR / "media" / "prop_candidates" / "smoke_us_us_1.jpg"
    prop2_cut_raw = V2_MEDIA_DIR / "prop2_zenni_cutout_raw.png"
    cutout_svc.remove_background(input_path=prop2_src, output_path=prop2_cut_raw)
    prop2_tight = _tight_crop_rgba(prop2_cut_raw, V2_MEDIA_DIR / "prop2_zenni_tight.png")
    print(f"  Prop 2 (smoke_us_us_1 — Unsplash Jocelyn Morales) tight-crop: {prop2_tight['width']}x{prop2_tight['height']}")
    report["prop2_tight"] = {
        **prop2_tight,
        "candidate_id": "smoke_us_us_1",
        "licenca": "licenciado",
        "credito": "Unsplash (Unsplash License) — Jocelyn Morales",
        "openclip_score": 0.348,
    }

    print("\n=== [2] Fundos fotográficos reais de ótica/loja (Pexels + Unsplash) ===")
    shop_cands = [
        *img_client.search_pexels_photos("shop_px", "optical store eyeglasses display shelves", limit=6),
        *img_client.search_unsplash("shop_us", "eyewear shop glasses store", limit=6),
    ]
    b001_bg = _rank_and_pick(
        "b001_shop_bg",
        shop_cands,
        "optical store eyeglasses shelves display interior retail shop",
        clip_scorer,
        V2_MEDIA_DIR / "shop_bg",
    )
    if b001_bg["winner"]:
        used_urls.add(b001_bg["winner"]["url"])
    report["b001_shop_bg"] = b001_bg

    checkout_cands = [
        *img_client.search_pexels_photos("chk_px", "retail store checkout glasses shop", limit=6),
        *img_client.search_unsplash("chk_us", "optician glasses shop counter", limit=6),
    ]
    b006_bg = _rank_and_pick(
        "b006_chart_bg",
        checkout_cands,
        "retail optical store counter shopping glasses display",
        clip_scorer,
        V2_MEDIA_DIR / "chart_bg",
        exclude_urls=used_urls,
    )
    if b006_bg["winner"]:
        used_urls.add(b006_bg["winner"]["url"])
    report["b006_chart_bg"] = b006_bg

    print("\n=== [3] Prédios institucionais e Autoridade (Openverse + Wikimedia Commons CC/PD) ===")
    report["berlaymont_bg"] = _openverse_and_wm_score(
        "berlaymont_bg",
        "European Commission Berlaymont",
        "European Commission Berlaymont headquarters building Brussels EU flags",
        clip_scorer,
        V2_MEDIA_DIR / "berlaymont",
    )
    report["vestager_photo"] = _openverse_and_wm_score(
        "vestager_photo",
        "Margrethe Vestager",
        "Margrethe Vestager European Commissioner press conference portrait",
        clip_scorer,
        V2_MEDIA_DIR / "vestager",
    )
    report["ftc_building"] = _openverse_and_wm_score(
        "ftc_building",
        "Federal Trade Commission Building",
        "Federal Trade Commission headquarters building Washington DC architecture",
        clip_scorer,
        V2_MEDIA_DIR / "ftc_building",
    )

    out_json = WORK_DIR / "phase6_v2_assets_report.json"
    out_json.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"\nRelatório v2 salvo em: {out_json}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
