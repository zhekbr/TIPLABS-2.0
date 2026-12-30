"""Captura de artigos acadêmicos e PDFs (OpenAlex / Unpaywall + pdfplumber MIT + 300 DPI + fallback)."""

from __future__ import annotations

import io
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
    import pdfplumber  # type: ignore[import-not-found]
except ImportError:
    pdfplumber = None  # type: ignore[assignment]

try:
    import pymupdf as fitz  # type: ignore[import-not-found]
except ImportError:
    try:
        import fitz  # type: ignore[import-not-found]
    except ImportError:
        fitz = None  # type: ignore[assignment]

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

    def extract_highlight_boxes_pdfplumber(
        self,
        *,
        pdf_source: bytes | Path,
        search_text: str,
    ) -> tuple[int, list[HighlightBox]]:
        """Extrai coordenadas exatas linha a linha via pdfplumber (MIT, sem risco AGPL)
        usando bounding boxes reais por palavra/caractere. Retorna `(page_idx, highlight_boxes)`."""
        if pdfplumber is None or not search_text.strip():
            return 0, []

        norm_tokens = re.findall(r"[a-z0-9à-ÿ]+", search_text.lower())
        if not norm_tokens:
            return 0, []

        src_obj = str(pdf_source) if isinstance(pdf_source, Path) else io.BytesIO(pdf_source)
        with pdfplumber.open(src_obj) as pdf:
            for page_idx, page in enumerate(pdf.pages):
                words = page.extract_words(keep_blank_chars=False, use_text_flow=True) or []
                if not words:
                    continue
                page_w = float(page.width) or 1.0
                page_h = float(page.height) or 1.0

                word_norms = [
                    "".join(re.findall(r"[a-z0-9à-ÿ]+", str(w.get("text", "")).lower()))
                    for w in words
                ]
                n_q = len(norm_tokens)
                match_slice: list[dict] = []
                for i in range(0, len(word_norms) - n_q + 1):
                    if word_norms[i : i + n_q] == norm_tokens:
                        match_slice = words[i : i + n_q]
                        break

                if not match_slice:
                    continue

                # Agrupa palavras em linhas visuais (diferença de `top` <= 4pt)
                lines: list[list[dict]] = []
                for w in match_slice:
                    top = float(w["top"])
                    if not lines or abs(top - float(lines[-1][0]["top"])) > 4.0:
                        lines.append([w])
                    else:
                        lines[-1].append(w)

                boxes: list[HighlightBox] = []
                for line_words in lines:
                    x0 = min(float(w["x0"]) for w in line_words)
                    x1 = max(float(w["x1"]) for w in line_words)
                    y0 = min(float(w["top"]) for w in line_words)
                    y1 = max(float(w["bottom"]) for w in line_words)
                    nx0 = max(0.0, min(1.0, x0 / page_w))
                    ny0 = max(0.0, min(1.0, y0 / page_h))
                    nx1 = max(0.0, min(1.0, x1 / page_w))
                    ny1 = max(0.0, min(1.0, y1 / page_h))
                    boxes.append(
                        HighlightBox(
                            x0=round(nx0, 5),
                            y0=round(ny0, 5),
                            x1=round(nx1, 5),
                            y1=round(ny1, 5),
                            x=round(nx0, 5),
                            y=round(ny0, 5),
                            w=round(max(0.0, nx1 - nx0), 5),
                            h=round(max(0.0, ny1 - ny0), 5),
                            page=page_idx + 1,
                            text=" ".join(str(w.get("text", "")) for w in line_words),
                        )
                    )
                return page_idx, boxes
        return 0, []

    def crop_paragraph_from_png(
        self,
        *,
        full_page_png: Path,
        highlight_boxes: list[HighlightBox],
        output_crop_png: Path,
        pad_x: float = 0.08,
        pad_y: float = 0.08,
    ) -> tuple[Path, list[HighlightBox]]:
        """Recorta a região exata do parágrafo falado com margem legível e recalcula
        os `highlight_boxes` no sistema de coordenadas do recorte (evita documento ilegível)."""
        if not highlight_boxes or not full_page_png.exists():
            return full_page_png, highlight_boxes

        with Image.open(full_page_png) as img:
            w, h = img.size
            min_x0 = max(0.0, min(b.x0 for b in highlight_boxes) - pad_x)
            min_y0 = max(0.0, min(b.y0 for b in highlight_boxes) - pad_y)
            max_x1 = min(1.0, max(b.x1 for b in highlight_boxes) + pad_x)
            max_y1 = min(1.0, max(b.y1 for b in highlight_boxes) + pad_y)

            px0, py0 = int(min_x0 * w), int(min_y0 * h)
            px1, py1 = max(px0 + 10, int(max_x1 * w)), max(py0 + 10, int(max_y1 * h))
            cropped = img.crop((px0, py0, px1, py1))
            output_crop_png.parent.mkdir(parents=True, exist_ok=True)
            cropped.save(output_crop_png, format="PNG")

            cw_norm = max(1e-6, max_x1 - min_x0)
            ch_norm = max(1e-6, max_y1 - min_y0)
            rebased: list[HighlightBox] = []
            for b in highlight_boxes:
                rx0 = max(0.0, min(1.0, (b.x0 - min_x0) / cw_norm))
                ry0 = max(0.0, min(1.0, (b.y0 - min_y0) / ch_norm))
                rx1 = max(0.0, min(1.0, (b.x1 - min_x0) / cw_norm))
                ry1 = max(0.0, min(1.0, (b.y1 - min_y0) / ch_norm))
                rebased.append(
                    HighlightBox(
                        x0=round(rx0, 5),
                        y0=round(ry0, 5),
                        x1=round(rx1, 5),
                        y1=round(ry1, 5),
                        x=round(rx0, 5),
                        y=round(ry0, 5),
                        w=round(max(0.0, rx1 - rx0), 5),
                        h=round(max(0.0, ry1 - ry0), 5),
                        page=b.page,
                        text=b.text,
                    )
                )
            return output_crop_png, rebased

    def render_and_highlight_pdf(
        self,
        *,
        pdf_source: bytes | Path,
        search_text: str,
        output_png: Path,
        dpi: int = 300,
        crop_paragraph: bool = False,
    ) -> tuple[Path, list[HighlightBox]]:
        """Renderiza a página alvo em PNG 300 DPI e extrai highlight_boxes normalizados por linha
        priorizando pdfplumber (MIT, coordenadas exatas por caractere/palavra) com fallback PyMuPDF."""
        query = search_text.strip()
        target_page_idx = 0
        boxes: list[HighlightBox] = []

        if pdfplumber is not None and query:
            target_page_idx, boxes = self.extract_highlight_boxes_pdfplumber(
                pdf_source=pdf_source,
                search_text=query,
            )

        # Renderiza página em 300 DPI (pypdfium2 via pdfplumber -> MIT/Apache; fallback PyMuPDF)
        rendered = False
        if pdfplumber is not None:
            try:
                src_obj = str(pdf_source) if isinstance(pdf_source, Path) else io.BytesIO(pdf_source)
                with pdfplumber.open(src_obj) as pdf:
                    if len(pdf.pages) > target_page_idx:
                        page_img = pdf.pages[target_page_idx].to_image(resolution=dpi)
                        output_png.parent.mkdir(parents=True, exist_ok=True)
                        page_img.save(str(output_png), format="PNG")
                        rendered = True
            except Exception:
                rendered = False

        if (not rendered or (query and not boxes)) and fitz is not None:
            if isinstance(pdf_source, Path):
                doc = fitz.open(str(pdf_source))
            else:
                doc = fitz.open(stream=pdf_source, filetype="pdf")
            try:
                if len(doc) == 0:
                    return output_png, []
                if query and not boxes:
                    for page_idx in range(len(doc)):
                        page = doc[page_idx]
                        rects = page.search_for(query)
                        if rects:
                            target_page_idx = page_idx
                            page_w = float(page.rect.width) or 1.0
                            page_h = float(page.rect.height) or 1.0
                            rects.sort(key=lambda r: (round(r.y0, 2), round(r.x0, 2)))
                            for rect in rects:
                                nx = max(0.0, min(1.0, float(rect.x0) / page_w))
                                ny = max(0.0, min(1.0, float(rect.y0) / page_h))
                                nx1 = max(0.0, min(1.0, float(rect.x1) / page_w))
                                ny1 = max(0.0, min(1.0, float(rect.y1) / page_h))
                                boxes.append(
                                    HighlightBox(
                                        x0=round(nx, 5),
                                        y0=round(ny, 5),
                                        x1=round(nx1, 5),
                                        y1=round(ny1, 5),
                                        x=round(nx, 5),
                                        y=round(ny, 5),
                                        w=round(max(0.0, nx1 - nx), 5),
                                        h=round(max(0.0, ny1 - ny), 5),
                                        page=target_page_idx + 1,
                                        text=query,
                                    )
                                )
                            break
                if not rendered:
                    page = doc[target_page_idx]
                    pix = page.get_pixmap(dpi=dpi)
                    output_png.parent.mkdir(parents=True, exist_ok=True)
                    pix.save(str(output_png))
            finally:
                doc.close()

        if crop_paragraph and boxes and output_png.exists():
            crop_path = output_png.with_name(f"{output_png.stem}_crop.png")
            return self.crop_paragraph_from_png(
                full_page_png=output_png,
                highlight_boxes=boxes,
                output_crop_png=crop_path,
            )
        return output_png, boxes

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
