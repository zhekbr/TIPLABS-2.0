"""Verificador real de fontes e claims (Fase 1 — anti-fonte-falsa).

- Páginas web / notícias / fóruns: busca HTTP 200 e extrai texto real via `trafilatura`.
- PDFs abertos: resolve via OpenAlex/Unpaywall e extrai texto real via `pymupdf`.
- DOIs: resolve via `https://api.crossref.org/works/{doi}` e confere título/autores.
- Exige que `claim.trecho_literal` exista no texto extraído (normalizado).
"""

from __future__ import annotations

import re
import unicodedata
from datetime import datetime, timezone
from typing import Optional

import httpx
import trafilatura

from services.api.media.article_capture import ArticleCaptureService, extract_doi
from tiplabs.schemas import Claim

try:
    import pymupdf as fitz  # type: ignore[import-not-found]
except ImportError:
    import fitz  # type: ignore[import-not-found]

_WS_RE = re.compile(r"\s+")
_PUNCT_RE = re.compile(r"[^\w\s]", re.UNICODE)

# Enciclopédias secundárias não contam como fonte primária no modo estrito
_NON_PRIMARY_DOMAINS: tuple[str, ...] = (
    "wikipedia.org",
    "fandom.com",
    "britannica.com",
)


def _fetch_html_with_playwright(url: str, timeout_ms: int = 30000) -> tuple[int, str]:
    """Fallback real via Chromium (Playwright) para fontes oficiais que bloqueiam bots HTTP (ex: ftc.gov 403)."""
    from playwright.sync_api import sync_playwright  # type: ignore[import-not-found]

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        try:
            page = browser.new_page(viewport={"width": 1920, "height": 1080})
            resp = page.goto(url, wait_until="domcontentloaded", timeout=timeout_ms)
            status = resp.status if resp is not None else 0
            html = page.content()
            return status, html
        finally:
            browser.close()


def normalize_for_quote_match(text: str) -> str:
    """Normaliza acentos, caixa, pontuação e espaços para conferir presença literal."""
    nfkd = unicodedata.normalize("NFKD", text.lower())
    no_accents = "".join(ch for ch in nfkd if not unicodedata.combining(ch))
    no_punct = _PUNCT_RE.sub(" ", no_accents)
    return _WS_RE.sub(" ", no_punct).strip()


def quote_exists_in_text(quote: str, full_text: str) -> bool:
    norm_quote = normalize_for_quote_match(quote)
    norm_text = normalize_for_quote_match(full_text)
    if not norm_quote or not norm_text:
        return False
    return norm_quote in norm_text


def _extract_text_from_pdf_bytes(pdf_bytes: bytes) -> str:
    doc = fitz.open(stream=pdf_bytes, filetype="pdf")
    try:
        return "\n".join(page.get_text("text") for page in doc)
    finally:
        doc.close()


class SourceVerifier:
    """Verifica claims, relatos sociais e documentos-fonte contra a fonte real."""

    def __init__(
        self,
        *,
        timeout_s: float = 25.0,
        http_client: Optional[httpx.Client] = None,
    ) -> None:
        self.timeout_s = timeout_s
        self._http_client = http_client
        self._article_service = ArticleCaptureService(http_client=http_client)

    def _get(self, url: str) -> httpx.Response:
        headers = {
            "User-Agent": "TipLabsResearchBot/2.0 (https://github.com/zhekbr/TIPLABS-2.0)"
        }
        if self._http_client is not None:
            return self._http_client.get(url, headers=headers)
        with httpx.Client(timeout=self.timeout_s, follow_redirects=True) as client:
            return client.get(url, headers=headers)

    def verify_doi_crossref(self, doi: str, expected_title_hint: str = "") -> tuple[bool, str]:
        """Resolve DOI via api.crossref.org e valida existência e título."""
        url = f"https://api.crossref.org/works/{doi}"
        try:
            resp = self._get(url)
        except Exception as exc:
            return False, f"Falha ao consultar Crossref para DOI '{doi}': {exc}"

        if resp.status_code != 200:
            return False, f"Crossref retornou HTTP {resp.status_code} para DOI '{doi}'."

        msg = (resp.json() or {}).get("message") or {}
        titles = msg.get("title") or []
        title_str = " ".join(str(t) for t in titles).strip()
        if not title_str:
            return False, f"Crossref não retornou título para DOI '{doi}'."

        if expected_title_hint.strip():
            hint_norm = normalize_for_quote_match(expected_title_hint)
            title_norm = normalize_for_quote_match(title_str)
            hint_words = [w for w in hint_norm.split() if len(w) >= 4]
            if hint_words and not any(w in title_norm for w in hint_words):
                return (
                    False,
                    f"Título do DOI '{doi}' ('{title_str}') diverge da fonte informada ('{expected_title_hint}').",
                )
        return True, title_str

    def verify_claim(
        self,
        claim: Claim,
        *,
        require_primary_source: bool = False,
        use_playwright_fallback: bool = True,
    ) -> Claim:
        """Verifica uma Claim real contra sua URL ou DOI e atualiza status_verificacao."""
        now_iso = datetime.now(timezone.utc).isoformat()
        claim.capturado_em = claim.capturado_em or now_iso
        url_ou_doi = claim.fonte.url_ou_doi.strip()

        if not url_ou_doi:
            claim.status_verificacao = "failed_fetch"
            claim.erro_verificacao = "URL ou DOI ausente na fonte da claim."
            return claim

        if require_primary_source and any(dom in url_ou_doi.lower() for dom in _NON_PRIMARY_DOMAINS):
            claim.status_verificacao = "failed_fetch"
            claim.erro_verificacao = (
                f"Fonte secundária/enciclopédia ('{url_ou_doi}') rejeitada: "
                "exige fonte primária (FTC, EC, SEC, tribunal, relatório oficial ou artigo)."
            )
            return claim

        # 1. Caso seja DOI (ou contenha DOI): valida metadados no Crossref + tenta PDF aberto
        doi = extract_doi(url_ou_doi)
        if doi and not url_ou_doi.startswith(("http://", "https://")):
            ok_cr, info = self.verify_doi_crossref(doi, expected_title_hint=claim.fonte.nome)
            if not ok_cr:
                claim.status_verificacao = "doi_mismatch"
                claim.metodo_verificacao = "crossref"
                claim.erro_verificacao = info
                return claim

            pdf_url = self._article_service.resolve_open_pdf_url(doi)
            if not pdf_url:
                claim.status_verificacao = "failed_fetch"
                claim.metodo_verificacao = "crossref+openalex"
                claim.erro_verificacao = f"DOI '{doi}' válido no Crossref, mas sem PDF aberto para conferir trecho literal."
                return claim
            url_ou_doi = pdf_url

        # 2. Busca HTTP real da URL (página web ou PDF)
        if not url_ou_doi.startswith(("http://", "https://")):
            claim.status_verificacao = "failed_fetch"
            claim.erro_verificacao = f"Fonte '{url_ou_doi}' não é URL HTTP(S) nem DOI válido."
            return claim

        try:
            resp = self._get(url_ou_doi)
            claim.http_status = resp.status_code
        except Exception as exc:
            claim.status_verificacao = "failed_fetch"
            claim.erro_verificacao = f"Erro de rede ao buscar '{url_ou_doi}': {exc}"
            return claim

        if resp.status_code != 200:
            # Fallback via Chromium real (Playwright) apenas para sites oficiais que bloqueiam bot HTTP (403)
            if resp.status_code == 403 and use_playwright_fallback and self._http_client is None:
                try:
                    pw_status, pw_html = _fetch_html_with_playwright(url_ou_doi)
                    claim.http_status = pw_status
                    if pw_status == 200 and pw_html:
                        extracted = trafilatura.extract(pw_html, include_comments=False, include_tables=True)
                        extracted_text = extracted if extracted and len(extracted.strip()) > 20 else pw_html
                        claim.metodo_verificacao = "playwright+trafilatura"
                        if quote_exists_in_text(claim.trecho_literal, extracted_text):
                            claim.status_verificacao = "verified"
                            claim.erro_verificacao = None
                            return claim
                        claim.status_verificacao = "quote_not_found"
                        claim.erro_verificacao = f"Trecho literal não encontrado na fonte '{url_ou_doi}' (Playwright)."
                        return claim
                except Exception as exc:
                    claim.status_verificacao = "failed_fetch"
                    claim.erro_verificacao = f"HTTP 403 e fallback Playwright falhou: {exc}"
                    return claim

            claim.status_verificacao = "failed_fetch"
            claim.erro_verificacao = f"Fonte '{url_ou_doi}' retornou HTTP {resp.status_code} (esperado 200)."
            return claim

        # 3. Extrai texto (PDF via PyMuPDF ou HTML via trafilatura)
        content_type = resp.headers.get("content-type", "").lower()
        is_pdf = "pdf" in content_type or resp.content.startswith(b"%PDF")

        if is_pdf:
            extracted_text = _extract_text_from_pdf_bytes(resp.content)
            claim.metodo_verificacao = "pymupdf_pdf"
        else:
            html_text = resp.text
            extracted = trafilatura.extract(html_text, include_comments=False, include_tables=True)
            # Fallback para texto limpo caso trafilatura filtre página curta/JSON (ex: API/Reddit/FTC)
            extracted_text = extracted if extracted and len(extracted.strip()) > 20 else html_text
            claim.metodo_verificacao = "trafilatura"

        # 4. Exige presença do trecho literal no texto extraído
        if not quote_exists_in_text(claim.trecho_literal, extracted_text):
            claim.status_verificacao = "quote_not_found"
            claim.erro_verificacao = (
                f"Trecho literal não encontrado na fonte '{url_ou_doi}'."
            )
            return claim

        claim.status_verificacao = "verified"
        claim.erro_verificacao = None
        return claim

    def verify_all(
        self,
        claims: list[Claim],
        *,
        require_primary_source: bool = False,
        use_playwright_fallback: bool = True,
    ) -> list[Claim]:
        return [
            self.verify_claim(
                c,
                require_primary_source=require_primary_source,
                use_playwright_fallback=use_playwright_fallback,
            )
            for c in claims
        ]
