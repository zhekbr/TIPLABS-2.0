"""Captura real de screenshots de páginas web via Playwright (1920px) com URL e data."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from pydantic import BaseModel, ConfigDict


class PageCaptureError(RuntimeError):
    """Erro ao capturar screenshot real de página web."""


class PageScreenshotResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    url: str
    captured_at: str
    image_path: str
    width: int = 1920
    height: int = 1080
    claim_id: Optional[str] = None


class PageCaptureService:
    """Captura screenshot real em 1920px via Playwright (Apache-2.0).
    Recusa páginas locais ou mockadas."""

    def capture_page(
        self,
        *,
        url: str,
        output_png: Path,
        claim_id: Optional[str] = None,
        viewport_width: int = 1920,
        viewport_height: int = 1080,
        full_page: bool = False,
    ) -> PageScreenshotResult:
        cleaned = url.strip()
        if not cleaned.startswith(("http://", "https://")):
            raise PageCaptureError(
                f"URL inválida para screenshot real: '{url}'. Páginas locais/mockadas são proibidas."
            )

        try:
            from playwright.sync_api import sync_playwright  # type: ignore[import-not-found]
        except ImportError as exc:
            raise PageCaptureError(
                "Playwright não instalado. Instale o extra `pip install -e .[capture]` e `playwright install chromium`."
            ) from exc

        output_png.parent.mkdir(parents=True, exist_ok=True)
        captured_at = datetime.now(timezone.utc).isoformat()

        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            try:
                page = browser.new_page(viewport={"width": viewport_width, "height": viewport_height})
                resp = page.goto(cleaned, wait_until="networkidle", timeout=30000)
                if resp is None or resp.status >= 400:
                    code = resp.status if resp is not None else "no-response"
                    raise PageCaptureError(f"Falha ao abrir '{cleaned}' no Playwright (HTTP {code}).")
                page.screenshot(path=str(output_png), full_page=full_page)
            finally:
                browser.close()

        return PageScreenshotResult(
            url=cleaned,
            captured_at=captured_at,
            image_path=str(output_png),
            width=viewport_width,
            height=viewport_height,
            claim_id=claim_id,
        )
