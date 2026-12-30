"""Captura de artigos acadêmicos e PDFs (OpenAlex / Unpaywall + PyMuPDF 300 DPI + fallback)."""

from __future__ import annotations

import os
import re
import textwrap
from pathlib import Path
from typing import Optional

import httpx
from PIL import Image, ImageDraw, ImageFont
from pydantic import BaseModel, ConfigDict, Field

from tiplabs.schemas import Beat, HighlightBox, LicencaMidia, VisualType

try:
    import pymupdf as fitz  # type: ignore[import-not-found]
except ImportError:
    import fitz  # type: ignore[import-not-found]

_DOI_RE = re.compile(r"(10\.\d{4,9}/[-._;()/:A-Z0-9]+)", re.IGNORECASE)


class ArticleCaptureResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    visual_type: VisualType
    image_path: str
    highlight_boxes: list[HighlightBox] = Field(default_factory=list)
    source_url: str = ""
    credito: str = ""
    licenca: LicencaMidia = "dominio_publico"
    fallback_used: bool = False
    dpi: int = 300


def extract_doi(url_ou_doi: str) -> Optional[str]:
    match = _DOI_RE.search(url_ou_doi.strip())
    return match.group(1).rstrip(".") if match else None


class ArticleCaptureService:
    """Resolve PDFs abertos via OpenAlex/Unpaywall, renderiza página em 300 DPI via PyMuPDF
    e extrai `highlight_boxes[]` normalizados (`x, y, w, h`) por linha via `page.search_for()`."""

    def __init__(
        self,
        *,
        unpaywall_email: Optional[str] = None,
        timeout_s: float = 30.0,
        http_client: Optional[httpx.Client] = None,
    ) -> None:
        self.unpaywall_email = unpaywall_email or os.getenv(
            "UNPAYWALL_EMAIL", "research@tiplabs.local"
        )
        self.timeout_s = timeout_s
        self._http_client = http_client

    def _get(self, url: str) -> httpx.Response:
        if self._http_client is not None:
            return self._http_client.get(url)
        with httpx.Client(timeout=self.timeout_s, follow_redirects=True) as client:
            return client.get(url)

    def resolve_open_pdf_url(self, url_ou_doi: str) -> Optional[str]:
        """Consulta OpenAlex e Unpaywall para localizar URL direta de PDF aberto."""
        raw = url_ou_doi.strip()
        if raw.lower().endswith(".pdf") and raw.startswith(("http://", "https://")):
            return raw

        doi = extract_doi(raw)
        if not doi:
            return None

        # 1. OpenAlex
        try:
            oa_resp = self._get(f"https://api.openalex.org/works/https://doi.org/{doi}")
            if oa_resp.status_code == 200:
                oa_data = oa_resp.json()
                best_oa = oa_data.get("best_oa_location") or {}
                pdf_url = best_oa.get("pdf_url")
                if pdf_url:
                    return str(pdf_url)
                primary = oa_data.get("primary_location") or {}
                if primary.get("pdf_url"):
                    return str(primary["pdf_url"])
        except Exception:
            pass

        # 2. Unpaywall
        try:
            up_resp = self._get(
                f"https://api.unpaywall.org/v2/{doi}?email={self.unpaywall_email}"
            )
            if up_resp.status_code == 200:
                up_data = up_resp.json()
                best_loc = up_data.get("best_oa_location") or {}
                pdf_url = best_loc.get("url_for_pdf")
                if pdf_url:
                    return str(pdf_url)
        except Exception:
            pass

        return None

    def render_and_highlight_pdf(
        self,
        *,
        pdf_source: bytes | Path,
        search_text: str,
        output_png: Path,
        dpi: int = 300,
    ) -> tuple[Path, list[HighlightBox]]:
        """Renderiza a página alvo em PNG 300 DPI e extrai highlight_boxes normalizados por linha."""
        if isinstance(pdf_source, Path):
            doc = fitz.open(str(pdf_source))
        else:
            doc = fitz.open(stream=pdf_source, filetype="pdf")

        try:
            if len(doc) == 0:
                return output_png, []

            target_page_idx = 0
            matched_rects = []
            query = search_text.strip()

            # Procura em todas as páginas pelo trecho alvo
            if query:
                for page_idx in range(len(doc)):
                    page = doc[page_idx]
                    rects = page.search_for(query)
                    if rects:
                        target_page_idx = page_idx
                        matched_rects = rects
                        break

            page = doc[target_page_idx]
            page_w = float(page.rect.width) or 1.0
            page_h = float(page.rect.height) or 1.0

            # Renderiza página em 300 DPI
            pix = page.get_pixmap(dpi=dpi)
            output_png.parent.mkdir(parents=True, exist_ok=True)
            pix.save(str(output_png))

            # Converte cada Rect encontrado em HighlightBox normalizado [0..1]
            # Ordena de cima para baixo, esquerda para direita
            matched_rects.sort(key=lambda r: (round(r.y0, 2), round(r.x0, 2)))
            boxes: list[HighlightBox] = []
            for rect in matched_rects:
                nx = max(0.0, min(1.0, float(rect.x0) / page_w))
                ny = max(0.0, min(1.0, float(rect.y0) / page_h))
                nx1 = max(0.0, min(1.0, float(rect.x1) / page_w))
                ny1 = max(0.0, min(1.0, float(rect.y1) / page_h))
                nw = max(0.0, min(1.0, nx1 - nx))
                nh = max(0.0, min(1.0, ny1 - ny))
                boxes.append(
                    HighlightBox(
                        x0=round(nx, 5),
                        y0=round(ny, 5),
                        x1=round(nx1, 5),
                        y1=round(ny1, 5),
                        x=round(nx, 5),
                        y=round(ny, 5),
                        w=round(nw, 5),
                        h=round(nh, 5),
                        page=target_page_idx + 1,
                        text=query,
                    )
                )

            return output_png, boxes
        finally:
            doc.close()

    def render_fallback_card(
        self,
        *,
        title: str,
        doi_or_url: str,
        quote: str,
        output_png: Path,
    ) -> Path:
        """Gera card limpo `documento_destaque` (capa + citação + DOI) quando não há PDF aberto/texto."""
        img = Image.new("RGB", (1280, 720), color=(20, 22, 28))
        draw = ImageDraw.Draw(img)
        font = ImageFont.load_default()

        # Cartão central
        draw.rectangle([80, 70, 1200, 650], fill=(248, 246, 240), outline=(210, 205, 195), width=3)
        # Faixa de destaque superior
        draw.rectangle([80, 70, 1200, 118], fill=(18, 18, 22))
        draw.text((110, 88), "DOCUMENTO DE REFERENCIA", fill=(255, 255, 255), font=font)

        y = 155
        for line in textwrap.wrap(title or "Artigo / Relatório", width=72)[:3]:
            draw.text((120, y), line, fill=(20, 20, 24), font=font)
            y += 28

        # Destaque amarelo sobre a citação
        y += 24
        for line in textwrap.wrap(f'"{quote}"', width=76)[:6]:
            draw.rectangle([114, y - 4, 1140, y + 20], fill=(255, 238, 130))
            draw.text((120, y), line, fill=(25, 25, 25), font=font)
            y += 30

        # Rodapé com DOI / URL
        draw.line([(120, 580), (1160, 580)], fill=(190, 185, 175), width=2)
        draw.text((120, 598), f"DOI / FONTE: {doi_or_url}", fill=(95, 95, 105), font=font)

        output_png.parent.mkdir(parents=True, exist_ok=True)
        img.save(output_png, format="PNG")
        return output_png

    def capture_for_beat(
        self,
        beat: Beat,
        output_dir: Path,
        *,
        search_text: Optional[str] = None,
        dpi: int = 300,
    ) -> ArticleCaptureResult:
        """Executa captura completa para um beat `pdf_academico` com fallback para `documento_destaque`."""
        output_dir.mkdir(parents=True, exist_ok=True)
        url_ou_doi = (
            beat.fonte.url_ou_doi
            if beat.fonte and beat.fonte.url_ou_doi.strip()
            else beat.media.origem_url
        )
        credito = (beat.fonte.nome if beat.fonte and beat.fonte.nome.strip() else beat.media.credito) or "Fonte Documental"
        query = (search_text or beat.narration_text).strip()
        png_path = output_dir / f"{beat.beat_id}_article.png"

        # Tenta localizar PDF aberto (local ou OpenAlex/Unpaywall)
        pdf_bytes: Optional[bytes] = None
        pdf_source_url = url_ou_doi

        local_candidate = Path(url_ou_doi) if url_ou_doi else None
        if local_candidate and local_candidate.exists() and local_candidate.suffix.lower() == ".pdf":
            pdf_bytes = local_candidate.read_bytes()
        elif url_ou_doi:
            resolved_pdf = self.resolve_open_pdf_url(url_ou_doi)
            if resolved_pdf:
                pdf_source_url = resolved_pdf
                try:
                    resp = self._get(resolved_pdf)
                    if resp.status_code == 200 and resp.content.startswith(b"%PDF"):
                        pdf_bytes = resp.content
                except Exception:
                    pdf_bytes = None

        if pdf_bytes is not None:
            rendered_png, boxes = self.render_and_highlight_pdf(
                pdf_source=pdf_bytes,
                search_text=query,
                output_png=png_path,
                dpi=dpi,
            )
            if boxes:
                beat.media.visual_type = "pdf_academico"
                beat.media.origem_url = str(rendered_png)
                beat.media.credito = credito
                beat.media.highlight_boxes = boxes
                return ArticleCaptureResult(
                    visual_type="pdf_academico",
                    image_path=str(rendered_png),
                    highlight_boxes=boxes,
                    source_url=pdf_source_url,
                    credito=credito,
                    fallback_used=False,
                    dpi=dpi,
                )

        # Fallback: documento_destaque (quando não há PDF aberto ou camada de texto)
        fallback_png = output_dir / f"{beat.beat_id}_documento_destaque.png"
        self.render_fallback_card(
            title=credito,
            doi_or_url=url_ou_doi or "N/A",
            quote=query,
            output_png=fallback_png,
        )
        beat.media.visual_type = "documento_destaque"
        beat.media.origem_url = str(fallback_png)
        beat.media.credito = credito
        beat.media.highlight_boxes = []
        return ArticleCaptureResult(
            visual_type="documento_destaque",
            image_path=str(fallback_png),
            highlight_boxes=[],
            source_url=url_ou_doi,
            credito=credito,
            fallback_used=True,
            dpi=dpi,
        )
