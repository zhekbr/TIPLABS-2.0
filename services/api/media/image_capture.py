"""Captura real de imagens (Fase 2A): Wikimedia Commons, Openverse, Pexels, Pixabay e gallery-dl CLI."""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Callable, Optional
from urllib.parse import quote_plus

import httpx

from tiplabs.schemas import LicencaMidia, MediaCandidate

# Licenças comerciais permitidas para vídeo monetizado (descarta NC/ND ou sem licença)
_ALLOWED_OPEN_LICENSE_KEYWORDS: tuple[str, ...] = (
    "cc0",
    "public domain",
    "pd",
    "pdm",
    "cc-by",
    "cc by",
    "cc-by-sa",
    "cc by-sa",
    "mit",
    "apache",
)
_FORBIDDEN_LICENSE_KEYWORDS: tuple[str, ...] = (
    "nc",
    "non-commercial",
    "noncommercial",
    "all rights reserved",
)


class ImageCaptureError(RuntimeError):
    """Erro na captura de imagens reais ou ausência de chaves de API."""


def classify_image_license(raw_license: str) -> Optional[LicencaMidia]:
    """Retorna LicencaMidia se a licença permitir uso comercial monetizado; caso contrário None."""
    low = (raw_license or "").strip().lower()
    if not low:
        return None
    if any(bad in low for bad in _FORBIDDEN_LICENSE_KEYWORDS):
        return None
    if "public domain" in low or "cc0" in low or low in ("pd", "pdm"):
        return "dominio_publico"
    if any(ok in low for ok in _ALLOWED_OPEN_LICENSE_KEYWORDS):
        return "cc"
    return None


def run_gallery_dl(
    gallery_url: str,
    output_dir: Path,
    *,
    max_items: int = 8,
    cmd_runner: Optional[Callable[[list[str]], subprocess.CompletedProcess[str]]] = None,
) -> list[Path]:
    """Executa `gallery-dl` EXCLUSIVAMENTE como subprocesso (isolamento GPL-2.0)."""
    if not gallery_url.startswith(("http://", "https://")):
        raise ImageCaptureError(f"URL inválida para gallery-dl: '{gallery_url}'.")

    output_dir.mkdir(parents=True, exist_ok=True)
    gdl_bin = shutil.which("gallery-dl")
    base_cmd = [gdl_bin] if gdl_bin else [sys.executable, "-m", "gallery_dl"]
    cmd = [
        *base_cmd,
        "--range",
        f"1-{max_items}",
        "-d",
        str(output_dir),
        gallery_url,
    ]
    runner = cmd_runner or (lambda c: subprocess.run(c, capture_output=True, text=True, check=False))
    proc = runner(cmd)
    if proc.returncode != 0:
        raise ImageCaptureError(f"gallery-dl falhou para '{gallery_url}': {proc.stderr.strip()}")
    return sorted(
        p for p in output_dir.rglob("*") if p.is_file() and p.suffix.lower() in (".jpg", ".jpeg", ".png", ".webp")
    )


class ImageHunterClient:
    """Busca fotos reais em resolução original (>= 8 candidatos) com licença registrada."""

    def __init__(
        self,
        *,
        pexels_api_key: Optional[str] = None,
        pixabay_api_key: Optional[str] = None,
        unsplash_api_key: Optional[str] = None,
        min_width: int = 600,
        timeout_s: float = 20.0,
        http_client: Optional[httpx.Client] = None,
    ) -> None:
        self.pexels_api_key = pexels_api_key if pexels_api_key is not None else os.getenv("PEXELS_API_KEY", "")
        self.pixabay_api_key = pixabay_api_key if pixabay_api_key is not None else os.getenv("PIXABAY_API_KEY", "")
        self.unsplash_api_key = (
            unsplash_api_key
            if unsplash_api_key is not None
            else (os.getenv("UNSPLASH_API_KEY", "") or os.getenv("Unsplash_api", ""))
        )
        self.min_width = min_width
        self.timeout_s = timeout_s
        self._http_client = http_client

    def _get(self, url: str, headers: Optional[dict[str, str]] = None) -> httpx.Response:
        req_headers = {
            "User-Agent": "TipLabsMediaBot/2.0 (https://github.com/zhekbr/TIPLABS-2.0)",
            **(headers or {}),
        }
        if self._http_client is not None:
            return self._http_client.get(url, headers=req_headers)
        with httpx.Client(timeout=self.timeout_s, follow_redirects=True) as client:
            return client.get(url, headers=req_headers)

    def search_wikimedia(self, beat_id: str, query_en: str, *, limit: int = 8, claim_id: Optional[str] = None) -> list[MediaCandidate]:
        q = quote_plus(query_en.strip())
        fetch_limit = max(limit * 2, 16)
        url = (
            "https://commons.wikimedia.org/w/api.php?action=query&generator=search"
            f"&gsrsearch={q}&gsrnamespace=6&gsrlimit={fetch_limit}"
            "&prop=imageinfo&iiprop=url|size|extmetadata&format=json"
        )
        resp = self._get(url)
        if resp.status_code != 200:
            return []

        pages = ((resp.json() or {}).get("query") or {}).get("pages") or {}
        out: list[MediaCandidate] = []
        for idx, page in enumerate(pages.values(), start=1):
            infos = page.get("imageinfo") or []
            if not infos:
                continue
            info = infos[0]
            img_url = str(info.get("url") or "")
            if not img_url.lower().split("?")[0].endswith((".jpg", ".jpeg", ".png", ".webp")):
                continue
            w = int(info.get("width") or 0)
            h = int(info.get("height") or 0)
            if w < self.min_width:
                continue
            meta = info.get("extmetadata") or {}
            raw_lic = str((meta.get("LicenseShortName") or {}).get("value") or "")
            lic = classify_image_license(raw_lic)
            if lic is None:
                continue  # Descarta candidato sem licença comercial clara
            artist = str((meta.get("Artist") or {}).get("value") or "Wikimedia Commons")
            artist_clean = " ".join(re.sub(r"<[^>]+>", " ", artist).split())[:120] or "Wikimedia Commons"
            out.append(
                MediaCandidate(
                    candidate_id=f"{beat_id}_wm_{len(out) + 1}",
                    rank=len(out) + 1,
                    url=img_url,
                    local_path="",
                    credito=f"Wikimedia Commons ({raw_lic}) — {artist_clean}",
                    licenca=lic,
                    width=w,
                    height=h,
                    claim_id=claim_id,
                    reason=f"Wikimedia Commons {w}x{h} ({raw_lic})",
                )
            )
            if len(out) >= limit:
                break
        return out

    def search_openverse(self, beat_id: str, query_en: str, *, limit: int = 8, claim_id: Optional[str] = None) -> list[MediaCandidate]:
        q = quote_plus(query_en.strip())
        url = f"https://api.openverse.org/v1/images/?q={q}&license_type=commercial&page_size={limit}"
        resp = self._get(url)
        if resp.status_code != 200:
            return []

        results = (resp.json() or {}).get("results") or []
        out: list[MediaCandidate] = []
        for idx, item in enumerate(results, start=1):
            w = int(item.get("width") or 0)
            h = int(item.get("height") or 0)
            if w < self.min_width:
                continue
            raw_lic = str(item.get("license") or "")
            lic = classify_image_license(f"cc-{raw_lic}" if raw_lic in ("by", "by-sa") else raw_lic)
            if lic is None:
                continue
            creator = str(item.get("creator") or "Openverse")
            out.append(
                MediaCandidate(
                    candidate_id=f"{beat_id}_ov_{idx}",
                    rank=idx,
                    url=str(item.get("url") or ""),
                    local_path="",
                    credito=f"Openverse ({raw_lic.upper()}) — {creator}",
                    licenca=lic,
                    width=w,
                    height=h,
                    claim_id=claim_id,
                    reason=f"Openverse {w}x{h} ({raw_lic})",
                )
            )
        return out

    def search_pexels_photos(self, beat_id: str, query_en: str, *, limit: int = 8, claim_id: Optional[str] = None) -> list[MediaCandidate]:
        if not self.pexels_api_key:
            raise ImageCaptureError(
                "PEXELS_API_KEY ausente: configure a chave para buscar fotos no Pexels (sem fallback silencioso)."
            )
        q = quote_plus(query_en.strip())
        resp = self._get(
            f"https://api.pexels.com/v1/search?query={q}&per_page={limit}",
            headers={"Authorization": self.pexels_api_key},
        )
        if resp.status_code != 200:
            return []

        photos = (resp.json() or {}).get("photos") or []
        out: list[MediaCandidate] = []
        for idx, p in enumerate(photos, start=1):
            w = int(p.get("width") or 0)
            h = int(p.get("height") or 0)
            if w < self.min_width:
                continue
            src = (p.get("src") or {}).get("original") or (p.get("src") or {}).get("large2x") or ""
            photographer = str(p.get("photographer") or "Pexels")
            out.append(
                MediaCandidate(
                    candidate_id=f"{beat_id}_px_{idx}",
                    rank=idx,
                    url=str(src),
                    local_path="",
                    credito=f"Pexels / {photographer}",
                    licenca="licenciado",
                    width=w,
                    height=h,
                    claim_id=claim_id,
                    reason=f"Pexels Photo {w}x{h}",
                )
            )
        return out

    def search_pixabay_images(self, beat_id: str, query_en: str, *, limit: int = 8, claim_id: Optional[str] = None) -> list[MediaCandidate]:
        if not self.pixabay_api_key:
            raise ImageCaptureError(
                "PIXABAY_API_KEY ausente: configure a chave para buscar fotos no Pixabay (sem fallback silencioso)."
            )
        q = quote_plus(query_en.strip())
        resp = self._get(
            f"https://pixabay.com/api/?key={self.pixabay_api_key}&q={q}&image_type=photo&per_page={limit}"
        )
        if resp.status_code != 200:
            return []

        hits = (resp.json() or {}).get("hits") or []
        out: list[MediaCandidate] = []
        for idx, h_item in enumerate(hits, start=1):
            w = int(h_item.get("imageWidth") or 0)
            h = int(h_item.get("imageHeight") or 0)
            if w < self.min_width:
                continue
            out.append(
                MediaCandidate(
                    candidate_id=f"{beat_id}_pb_{idx}",
                    rank=idx,
                    url=str(h_item.get("largeImageURL") or ""),
                    local_path="",
                    credito=f"Pixabay / {h_item.get('user', 'Pixabay')}",
                    licenca="cc",
                    width=w,
                    height=h,
                    claim_id=claim_id,
                    reason=f"Pixabay Photo {w}x{h}",
                )
            )
        return out

    def search_unsplash(self, beat_id: str, query_en: str, *, limit: int = 8, claim_id: Optional[str] = None) -> list[MediaCandidate]:
        if not self.unsplash_api_key:
            raise ImageCaptureError(
                "UNSPLASH_API_KEY ausente: configure a chave para buscar fotos no Unsplash."
            )
        q = quote_plus(query_en.strip())
        resp = self._get(
            f"https://api.unsplash.com/search/photos?query={q}&per_page={limit}",
            headers={"Authorization": f"Client-ID {self.unsplash_api_key}"},
        )
        if resp.status_code != 200:
            return []

        results = (resp.json() or {}).get("results") or []
        out: list[MediaCandidate] = []
        for idx, item in enumerate(results, start=1):
            w = int(item.get("width") or 0)
            h = int(item.get("height") or 0)
            if w < self.min_width:
                continue
            urls = item.get("urls") or {}
            img_url = str(urls.get("full") or urls.get("regular") or "")
            author = str((item.get("user") or {}).get("name") or "Unsplash")
            out.append(
                MediaCandidate(
                    candidate_id=f"{beat_id}_us_{idx}",
                    rank=idx,
                    url=img_url,
                    local_path="",
                    credito=f"Unsplash (Unsplash License) — {author}",
                    licenca="licenciado",
                    width=w,
                    height=h,
                    claim_id=claim_id,
                    reason=f"Unsplash Photo {w}x{h}",
                )
            )
        return out

    def search_real_images(
        self,
        *,
        beat_id: str,
        query_en: str,
        min_candidates: int = 8,
        claim_id: Optional[str] = None,
    ) -> tuple[list[MediaCandidate], list[str]]:
        """Combina Wikimedia, Openverse, Pexels, Unsplash e Pixabay retornando >= min_candidates com licença registrada."""
        candidates: list[MediaCandidate] = []
        errors: list[str] = []

        for source_fn in (self.search_wikimedia, self.search_openverse):
            try:
                candidates.extend(source_fn(beat_id, query_en, limit=min_candidates, claim_id=claim_id))
            except Exception as exc:
                errors.append(str(exc))

        if self.pexels_api_key:
            try:
                candidates.extend(self.search_pexels_photos(beat_id, query_en, limit=min_candidates, claim_id=claim_id))
            except Exception as exc:
                errors.append(str(exc))
        else:
            errors.append("PEXELS_API_KEY ausente (Pexels Photos não consultado).")

        if self.unsplash_api_key:
            try:
                candidates.extend(self.search_unsplash(beat_id, query_en, limit=min_candidates, claim_id=claim_id))
            except Exception as exc:
                errors.append(str(exc))
        else:
            errors.append("UNSPLASH_API_KEY ausente (Unsplash não consultado).")

        if self.pixabay_api_key:
            try:
                candidates.extend(self.search_pixabay_images(beat_id, query_en, limit=min_candidates, claim_id=claim_id))
            except Exception as exc:
                errors.append(str(exc))
        else:
            errors.append("PIXABAY_API_KEY ausente (Pixabay Images não consultado).")

        # Deduplica por URL e renumera ranks
        seen_urls: set[str] = set()
        unique: list[MediaCandidate] = []
        for cand in candidates:
            if cand.url and cand.url not in seen_urls:
                seen_urls.add(cand.url)
                cand.rank = len(unique) + 1
                unique.append(cand)

        return unique, errors
