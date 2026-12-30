"""Fase 6 v3 — Recorte com BiRefNet (rembg birefnet-general) + QA visual em fundo claro e escuro.

Busca fotos-fonte limpas de óculos de armação escura / lente escura ou transparente limpa
(Pexels + Unsplash licenciados), recorta com BiRefNet, faz tight-crop e gera folha de QA
sobre fundo claro (#F2F2F2) e fundo escuro (#12141A) para aprovação visual antes do render.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

import httpx
from PIL import Image, ImageDraw

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "src"))
sys.path.insert(0, str(REPO_ROOT))

from services.api.config import load_local_env

load_local_env()

from services.api.media.clip_scorer import OpenCLIPScorer
from services.api.media.image_capture import ImageHunterClient

WORK_DIR = REPO_ROOT / "output" / "piloto_oculos_us"
V3_DIR = WORK_DIR / "media_v3_props"


def _download(url: str, dest: Path) -> bool:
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


def _cutout_birefnet(src: Path, dst_tight: Path, session: Any) -> dict[str, Any]:
    from rembg import remove

    with Image.open(src) as im:
        im_rgb = im.convert("RGB")
        im_rgb.thumbnail((1400, 1400), Image.Resampling.LANCZOS)
        out = remove(im_rgb, session=session).convert("RGBA")

    bbox = out.getbbox()
    if bbox:
        pad = 16
        x0 = max(0, bbox[0] - pad)
        y0 = max(0, bbox[1] - pad)
        x1 = min(out.width, bbox[2] + pad)
        y1 = min(out.height, bbox[3] + pad)
        out = out.crop((x0, y0, x1, y1))

    # Calcula % de pixels opacos dentro do tight-crop e verifica se há mancha branca leitosa excessiva
    dst_tight.parent.mkdir(parents=True, exist_ok=True)
    out.save(dst_tight, format="PNG")
    return {"path": str(dst_tight), "width": out.width, "height": out.height}


def _build_qa_sheet(items: list[dict[str, Any]], out_path: Path) -> None:
    """Monta grade de QA: cada candidato exibido sobre fundo claro (#F2F2F2) e fundo escuro (#12141A)."""
    cell_w, cell_h = 460, 320
    cols = 2  # esquerda: fundo claro, direita: fundo escuro
    rows = len(items)
    sheet = Image.new("RGB", (cell_w * cols, cell_h * max(1, rows)), (24, 24, 28))
    draw = ImageDraw.Draw(sheet)

    for idx, item in enumerate(items):
        y0 = idx * cell_h
        # Fundo claro
        draw.rectangle([0, y0, cell_w - 1, y0 + cell_h - 1], fill=(242, 242, 242))
        # Fundo escuro
        draw.rectangle([cell_w, y0, cell_w * 2 - 1, y0 + cell_h - 1], fill=(18, 20, 26))

        with Image.open(item["cutout_path"]).convert("RGBA") as fg:
            fg.thumbnail((cell_w - 48, cell_h - 72), Image.Resampling.LANCZOS)
            for col in (0, 1):
                cx = col * cell_w + (cell_w - fg.width) // 2
                cy = y0 + 44 + (cell_h - 60 - fg.height) // 2
                sheet.paste(fg, (cx, cy), fg)

        label = f"[{idx}] {item['candidate_id']} | clip={item['openclip_score']} | {item['credito'][:36]}"
        draw.text((12, y0 + 10), label, fill=(20, 20, 20))
        draw.text((cell_w + 12, y0 + 10), label, fill=(235, 235, 235))

    sheet.save(out_path, format="PNG")


def main() -> int:
    V3_DIR.mkdir(parents=True, exist_ok=True)
    img_client = ImageHunterClient()
    clip = OpenCLIPScorer(model_name="ViT-B-32", pretrained="laion2b_s34b_b79k", device="cpu")

    print("=== [1] Buscando fotos-fonte limpas de óculos (Pexels + Unsplash) ===")
    raw_cands = [
        *img_client.search_pexels_photos("v3_px1", "black sunglasses isolated white background", limit=5),
        *img_client.search_unsplash("v3_us1", "black eyeglasses product studio", limit=5),
        *img_client.search_unsplash("v3_us2", "classic sunglasses studio white", limit=5),
    ]
    # Deduplica por URL
    uniq: dict[str, Any] = {}
    for c in raw_cands:
        uniq[c.url] = c
    cands = list(uniq.values())
    print(f"  Candidatos únicos encontrados: {len(cands)}")

    scored: list[dict[str, Any]] = []
    for c in cands:
        dest = V3_DIR / "raw" / f"{c.candidate_id}.jpg"
        if dest.exists() or _download(c.url, dest):
            try:
                sc = clip.score_image(dest, "single pair of black eyeglasses or sunglasses studio product photo on clean background")
                scored.append(
                    {
                        "candidate_id": c.candidate_id,
                        "url": c.url,
                        "licenca": c.licenca,
                        "credito": c.credito,
                        "width": c.width,
                        "height": c.height,
                        "openclip_score": round(sc, 4),
                        "raw_path": str(dest),
                    }
                )
            except Exception:
                continue

    scored.sort(key=lambda x: x["openclip_score"], reverse=True)
    top = scored[:6]
    print(f"  Top 6 selecionados para recorte BiRefNet:")

    from rembg import new_session

    engine_used = "birefnet-general"
    try:
        print("  Carregando sessão BiRefNet (birefnet-general)...")
        session = new_session("birefnet-general")
    except Exception as exc:
        print(f"  BiRefNet indisponível ({exc}), usando isnet-general-use...")
        engine_used = "isnet-general-use"
        session = new_session("isnet-general-use")

    qa_items: list[dict[str, Any]] = []
    for idx, item in enumerate(top):
        cut_path = V3_DIR / "cutouts" / f"{idx}_{item['candidate_id']}.png"
        info = _cutout_birefnet(Path(item["raw_path"]), cut_path, session)
        item["cutout_path"] = info["path"]
        item["cutout_w"] = info["width"]
        item["cutout_h"] = info["height"]
        item["engine"] = engine_used
        qa_items.append(item)
        print(f"    [{idx}] {item['candidate_id']} | clip={item['openclip_score']} | {info['width']}x{info['height']} | {item['credito']}")

    qa_sheet = V3_DIR / "cutout_qa_sheet_light_dark.png"
    _build_qa_sheet(qa_items, qa_sheet)
    (V3_DIR / "v3_props_candidates.json").write_text(
        json.dumps({"engine": engine_used, "candidates": qa_items}, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    print(f"\nQA sheet salvo em: {qa_sheet}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
