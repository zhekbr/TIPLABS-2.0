"""Testes de aceitação obrigatórios (1 a 11) — TipLabs 2.0 Real."""

from __future__ import annotations

import subprocess
from pathlib import Path

import httpx
import pymupdf as fitz
import pytest
from PIL import Image

from services.api.agents.source_verifier import SourceVerifier
from services.api.media.clip_scorer import ClipGateError, evaluate_candidates_with_clip
from services.api.media.cutout_service import CutoutError, CutoutService
from services.api.media.dedup_service import DedupService
from services.api.media.image_capture import ImageHunterClient, classify_image_license
from services.api.media.media_hunter import MediaHunter
from services.api.media.page_capture import PageCaptureError, PageCaptureService
from services.api.media.scene_detector import (
    ContactSheetResult,
    SceneDetectorService,
    SceneSegment,
    VideoSearchResult,
)
from services.api.media.vision_ranker import VisionRanker
from tests.fixtures import FIXTURE_AUTHORITY_NAME, FIXTURE_REDDIT_URL
from tiplabs.schemas import (
    Beat,
    BeatAudio,
    BeatMedia,
    BeatVisualProps,
    Chapter,
    Claim,
    CollageProps,
    DocumentIdentity,
    Fonte,
    HighlightBox,
    MediaCandidate,
    Relato,
    VideoScript,
)
from tiplabs.validator import validate_script


def test_acceptance_1_fixture_leak_in_script_and_no_production_imports() -> None:
    """1. Fixture em script de produção -> FIXTURE_LEAK; nenhum módulo fora de tests/ importa tests.fixtures."""
    repo_root = Path(__file__).resolve().parents[1]
    for folder in ("src", "services", "scripts"):
        base = repo_root / folder
        if not base.exists():
            continue
        for py_file in base.rglob("*.py"):
            content = py_file.read_text(encoding="utf-8")
            assert "tests.fixtures" not in content, f"{py_file} importa tests.fixtures!"
            assert "from tests import" not in content, f"{py_file} importa tests!"

    leaky_script = VideoScript(
        script_id="prod_leak",
        title="Leak Test",
        perfil="US",
        chapters=[
            Chapter(
                chapter_id="ch_hook",
                kind="hook",
                title="Hook",
                beats=[
                    Beat(
                        beat_id="b_001",
                        camada_narrativa="relato",
                        narration_text=f"According to {FIXTURE_AUTHORITY_NAME}, prices jumped.",
                        relato=Relato(
                            url=FIXTURE_REDDIT_URL,
                            capturado_em="2026-12-01",
                            citacao_literal="Quoted text",
                        ),
                    )
                ],
            )
        ],
    )
    res = validate_script(leaky_script, strict_render=True)
    assert res.valid is False
    assert any(e.code == "FIXTURE_LEAK" and e.beat_id == "b_001" for e in res.errors)


def test_acceptance_2_source_verifier_rejects_404_and_missing_quote() -> None:
    """2. URL inexistente (404) ou trecho literal ausente -> claim reprovada no SourceVerifier e no validador."""
    html_page = (
        "<html><body><article><h1>FTC Statement on Eyewear</h1>"
        "<p>The Federal Trade Commission reviewed the proposed acquisition of Luxottica by Essilor "
        "and closed its investigation in March 2018.</p></article></body></html>"
    )

    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if "ftc.gov/valid" in url:
            return httpx.Response(200, text=html_page, headers={"content-type": "text/html"})
        return httpx.Response(404, text="Not Found")

    verifier = SourceVerifier(http_client=httpx.Client(transport=httpx.MockTransport(handler)))

    # Caso A: URL 404 -> failed_fetch
    claim_404 = Claim(
        claim_id="c_404",
        afirmacao="Nonexistent source",
        fonte=Fonte(nome="FTC", data="2018-03-01", url_ou_doi="https://www.ftc.gov/missing"),
        trecho_literal="proposed acquisition of Luxottica",
    )
    verifier.verify_claim(claim_404)
    assert claim_404.status_verificacao == "failed_fetch"

    # Caso B: URL 200 mas trecho literal ausente -> quote_not_found
    claim_bad_quote = Claim(
        claim_id="c_noquote",
        afirmacao="Invented statistic",
        fonte=Fonte(nome="FTC", data="2018-03-01", url_ou_doi="https://www.ftc.gov/valid"),
        trecho_literal="99 percent of glasses cost $500",
    )
    verifier.verify_claim(claim_bad_quote)
    assert claim_bad_quote.status_verificacao == "quote_not_found"

    # Caso C: URL 200 com trecho presente -> verified
    claim_ok = Claim(
        claim_id="c_ok",
        afirmacao="FTC reviewed Essilor-Luxottica merger in March 2018.",
        fonte=Fonte(nome="FTC", data="2018-03-01", url_ou_doi="https://www.ftc.gov/valid"),
        trecho_literal="proposed acquisition of Luxottica by Essilor",
    )
    verifier.verify_claim(claim_ok)
    assert claim_ok.status_verificacao == "verified"

    # Caso D: Fonte secundária/Wikipedia rejeitada quando require_primary_source=True
    claim_wiki = Claim(
        claim_id="c_wiki",
        afirmacao="Wiki claim",
        fonte=Fonte(nome="Wikipedia", data="2026-01-01", url_ou_doi="https://en.wikipedia.org/wiki/EssilorLuxottica"),
        trecho_literal="Ray-Ban",
    )
    verifier.verify_claim(claim_wiki, require_primary_source=True)
    assert claim_wiki.status_verificacao == "failed_fetch"
    assert "fonte primária" in (claim_wiki.erro_verificacao or "").lower()

    script = VideoScript(
        script_id="claim_check",
        title="Eyewear",
        perfil="US",
        claims=[claim_404, claim_bad_quote],
        chapters=[],
    )
    val = validate_script(script, strict_render=True)
    assert val.valid is False
    codes = {e.code for e in val.errors}
    assert "SOURCE_FETCH_FAILED" in codes
    assert "QUOTE_NOT_IN_SOURCE" in codes


def test_acceptance_3_locally_fabricated_pdf_triggers_fabricated_asset(tmp_path: Path) -> None:
    """3. PDF gerado localmente via PyMuPDF como documento -> FABRICATED_ASSET."""
    fake_pdf = tmp_path / "fabricated_study.pdf"
    doc = fitz.open()
    page = doc.new_page()
    page.insert_text((72, 100), "Fabricated report pretending to be real.")
    doc.save(str(fake_pdf))
    doc.close()

    fake_png = tmp_path / "page.png"
    Image.new("RGB", (600, 800), (255, 255, 255)).save(fake_png)

    script = VideoScript(
        script_id="fab_pdf",
        title="Eyewear",
        perfil="US",
        chapters=[
            Chapter(
                chapter_id="ch_hook",
                kind="hook",
                title="Hook",
                beats=[
                    Beat(
                        beat_id="b_pdf",
                        camada_narrativa="dado",
                        narration_text="According to a report, frames cost $15 to make.",
                        fonte=Fonte(nome="Report", data="2024-01-01", url_ou_doi=str(fake_pdf)),
                        media=BeatMedia(
                            visual_type="pdf_academico",
                            origem_url=str(fake_png),
                            highlight_boxes=[HighlightBox(x0=0.1, y0=0.1, x1=0.5, y1=0.2, x=0.1, y=0.1, w=0.4, h=0.1)],
                            visual_props=BeatVisualProps(
                                document=DocumentIdentity(
                                    orgao="Org", titulo="Title", data="2024-01-01", doi_ou_url=str(fake_pdf)
                                )
                            ),
                        ),
                    )
                ],
            )
        ],
    )
    res = validate_script(script, strict_render=True)
    assert res.valid is False
    assert any(e.code == "FABRICATED_ASSET" and e.beat_id == "b_pdf" for e in res.errors)


def test_acceptance_4_openclip_gate_rejects_low_score_with_candidates(tmp_path: Path) -> None:
    """4. Prop desenhado não rotulado ou score OpenCLIP abaixo do limiar -> reprova com candidatos e scores."""
    img = tmp_path / "generic.png"
    Image.new("RGB", (320, 180), (120, 120, 120)).save(img)

    class LowScorer:
        def score_image(self, image_path: Path, text_query: str) -> float:
            return 0.11

    cands = [
        MediaCandidate(candidate_id="c1", rank=1, url="https://w/1.jpg", thumbnail_path=str(img), licenca="cc"),
        MediaCandidate(candidate_id="c2", rank=2, url="https://w/2.jpg", thumbnail_path=str(img), licenca="cc"),
    ]
    with pytest.raises(ClipGateError) as exc_info:
        evaluate_candidates_with_clip(
            beat_id="b_001",
            query="luxury eyeglasses store display",
            candidates=cands,
            scorer=LowScorer(),
            min_threshold=0.22,
        )
    assert "b_001" in str(exc_info.value)
    assert len(exc_info.value.candidates) == 2

    # Também valida via validate_script(strict_render=True)
    script = VideoScript(
        script_id="clip_low",
        title="Eyewear",
        perfil="US",
        chapters=[
            Chapter(
                chapter_id="ch_hook",
                kind="hook",
                title="Hook",
                beats=[
                    Beat(
                        beat_id="b_001",
                        camada_narrativa="comentario",
                        narration_text="Look at this $200 frame.",
                        media=BeatMedia(
                            visual_type="colagem_2_5d",
                            origem_url=str(img),
                            asset_origin_kind="illustration",
                            is_illustration=False,
                            openclip_score=0.12,
                            candidates=cands,
                            visual_props=BeatVisualProps(
                                collage=CollageProps(left_label="Frame", left_price=200.0)
                            ),
                        ),
                    )
                ],
            )
        ],
    )
    res = validate_script(script, strict_render=True)
    assert res.valid is False
    codes = {e.code for e in res.errors}
    assert "OPENCLIP_BELOW_THRESHOLD" in codes
    assert "FABRICATED_ASSET" in codes


def test_acceptance_5_non_adjacent_duplicate_asset_rejected(tmp_path: Path) -> None:
    """5. Asset repetido em beats NÃO adjacentes -> reprovado (validador + DedupService)."""
    img_a = tmp_path / "photo_a.png"
    img_b = tmp_path / "photo_b.png"
    img_a_copy = tmp_path / "photo_a_copy.png"

    # Cria duas imagens com estruturas bem distintas (gradiente horizontal vs vertical invertido)
    im1 = Image.new("RGB", (64, 64))
    for x in range(64):
        for y in range(64):
            im1.putpixel((x, y), (x * 4, x * 4, x * 4))
    im1.save(img_a)
    im1.save(img_a_copy)

    im2 = Image.new("RGB", (64, 64))
    for x in range(64):
        for y in range(64):
            val = 255 - x * 4 if (y // 8) % 2 == 0 else (255 - y * 4)
            im2.putpixel((x, y), (val, val, val))
    im2.save(img_b)

    hashes, dups = DedupService().find_duplicates(
        {"b_001": img_a, "b_002": img_b, "b_003": img_a_copy}
    )
    assert len(dups) == 1
    assert dups[0][0] == "b_001" and dups[0][1] == "b_003"

    script = VideoScript(
        script_id="dup_non_adj",
        title="Dup",
        perfil="US",
        chapters=[
            Chapter(
                chapter_id="ch_hook",
                kind="hook",
                title="Hook",
                beats=[
                    Beat(beat_id="b_001", camada_narrativa="comentario", narration_text="One.", media=BeatMedia(visual_type="source_callout", perceptual_hash=hashes["b_001"])),
                    Beat(beat_id="b_002", camada_narrativa="mecanismo", narration_text="Two.", media=BeatMedia(visual_type="source_callout", perceptual_hash=hashes["b_002"])),
                    Beat(beat_id="b_003", camada_narrativa="transicao", narration_text="Three.", media=BeatMedia(visual_type="source_callout", perceptual_hash=hashes["b_003"])),
                ],
            )
        ],
    )
    res = validate_script(script, strict_render=True)
    assert res.valid is False
    assert any(e.code == "DUPLICATE_ASSET_IN_SCRIPT" and e.beat_id == "b_003" for e in res.errors)


def test_acceptance_10_capture_no_red_square_min8_candidates_and_5_videos(tmp_path: Path) -> None:
    """10. Captura (Fase 2A):
    - colagem sem imagem reprova (sem quadrado vermelho);
    - screenshot rejeita URL não-HTTP;
    - ImageHunterClient retorna >= 8 candidatos com licença comercial registrada;
    - MediaHunter._hunt_footage_real avalia cenas nos 5 vídeos, não só no primeiro.
    """
    # 10a. CutoutService sem imagem real -> CutoutError (nunca quadrado vermelho)
    with pytest.raises(CutoutError):
        CutoutService().remove_background(input_path=None, output_path=tmp_path / "out.png", label="b_001")

    # 10b. PageCaptureService recusa página local/mockada
    with pytest.raises(PageCaptureError):
        PageCaptureService().capture_page(url="file:///tmp/fake.html", output_png=tmp_path / "shot.png")

    # 10c. ImageHunterClient retorna >= 8 candidatos licenciados e descarta NC
    wm_pages = {
        str(i): {
            "imageinfo": [
                {
                    "url": f"https://upload.wikimedia.org/img_{i}.jpg",
                    "width": 1600,
                    "height": 1200,
                    "extmetadata": {
                        "LicenseShortName": {"value": "CC-BY-NC-4.0" if i == 0 else "CC BY-SA 4.0"},
                        "Artist": {"value": f"Photographer {i}"},
                    },
                }
            ]
        }
        for i in range(10)
    }

    def img_handler(request: httpx.Request) -> httpx.Response:
        if "commons.wikimedia.org" in str(request.url):
            return httpx.Response(200, json={"query": {"pages": wm_pages}})
        return httpx.Response(200, json={"results": []})

    img_client = ImageHunterClient(
        pexels_api_key="",
        pixabay_api_key="",
        http_client=httpx.Client(transport=httpx.MockTransport(img_handler)),
    )
    cands, errs = img_client.search_real_images(beat_id="b_001", query_en="eyeglasses store", min_candidates=8)
    assert len(cands) >= 8  # 9 válidos (i=0 era NC e foi descartado!)
    assert all(c.licenca in ("cc", "dominio_publico", "licenciado") for c in cands)
    assert any("PEXELS_API_KEY ausente" in e for e in errs)
    assert classify_image_license("CC-BY-NC-4.0") is None

    # 10d. MediaHunter analisa cenas dos 5 vídeos candidatos e escolhe cena do vídeo #3 (maior score OpenCLIP)
    scanned_video_ids: list[str] = []

    class FiveVideoDetector(SceneDetectorService):
        def search_videos(self, search_query_en: str, *, max_results: int = 5) -> list[VideoSearchResult]:
            return [
                VideoSearchResult(
                    video_id=f"vid_{i}",
                    title=f"Video {i}",
                    url=f"https://www.youtube.com/watch?v=vid_{i}",
                    channel="Reuters",
                    duration_s=60.0,
                    priority_score=90,
                    licenca="licenciado",
                )
                for i in range(5)
            ]

        def build_proxy_contact_sheet(self, video: VideoSearchResult, work_dir: Path) -> ContactSheetResult:
            scanned_video_ids.append(video.video_id)
            work_dir.mkdir(parents=True, exist_ok=True)
            fp = work_dir / f"{video.video_id}_frame.png"
            Image.new("RGB", (320, 180), (50, 50, 50)).save(fp)
            sheet_p = work_dir / "sheet.png"
            Image.new("RGB", (320, 180), (50, 50, 50)).save(sheet_p)
            return ContactSheetResult(
                video=video,
                proxy_path=str(work_dir / "p.mp4"),
                scenes=[SceneSegment(index=0, start_s=2.0, end_s=7.0, duration_s=5.0, mid_s=4.5, frame_path=str(fp))],
                contact_sheet_path=str(sheet_p),
            )

    class PreferVideo3Scorer:
        def score_image(self, image_path: Path, text_query: str) -> float:
            return 0.89 if "vid_3" in image_path.name else 0.30

    def fake_dl(cmd: list[str]) -> subprocess.CompletedProcess[str]:
        if "-o" in cmd:
            p = Path(cmd[cmd.index("-o") + 1])
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(b"fake-1080p")
        return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")

    hunter = MediaHunter(
        scene_detector=FiveVideoDetector(),
        vision_ranker=VisionRanker(None, cmd_runner=fake_dl),  # type: ignore[arg-type]
        clip_scorer=PreferVideo3Scorer(),
        min_openclip_score=0.22,
    )
    beat = Beat(
        beat_id="b_vid",
        camada_narrativa="mecanismo",
        narration_text="Eyewear factories produce frames for dozens of luxury labels.",
        media=BeatMedia(visual_type="footage_real", search_query_en="eyewear factory frames assembly"),
    )
    script = VideoScript(
        script_id="five_vid_test",
        title="Eyewear",
        perfil="US",
        chapters=[Chapter(chapter_id="c1", kind="hook", title="Hook", beats=[beat])],
    )
    hunter.hunt(script, tmp_path / "hunt5")
    # Garante que TODOS os 5 vídeos foram escaneados e o vencedor veio do vídeo #3!
    assert len(scanned_video_ids) == 5
    assert beat.media.candidates[0].url.endswith("vid_3")
    assert beat.media.openclip_score == 0.89


def test_acceptance_11_forbid_na_tbd_and_missing_claim_id() -> None:
    """Fala/tela com N/A, TBD ou claim_id inexistente no dossiê reprova em strict."""
    beat = Beat(
        beat_id="b_001",
        camada_narrativa="comentario",
        narration_text="Pick up a pair of frames and the tag reads N/A, while the budget pair is TBD.",
        claim_id="claim_does_not_exist_in_dossier",
        media=BeatMedia(
            visual_type="colagem_2_5d",
            origem_url="https://images.unsplash.com/photo-1556306510.png",
            licenca="licenciado",
        ),
    )
    script = VideoScript(
        script_id="na_tbd_test",
        title="Eyewear US",
        perfil="US",
        chapters=[Chapter(chapter_id="c1", kind="hook", title="Hook", beats=[beat])],
    )

    res = validate_script(script, strict_render=True)
    assert not res.valid
    codes = {e.code for e in res.errors}
    assert "FORBIDDEN_PLACEHOLDER_TEXT" in codes
    assert "CLAIM_NOT_FOUND_IN_DOSSIER" in codes
    assert any("N/A" in e.message and e.beat_id == "b_001" for e in res.errors)
    assert any("TBD" in e.message and e.beat_id == "b_001" for e in res.errors)
    assert any("claim_does_not_exist_in_dossier" in e.message for e in res.errors)
