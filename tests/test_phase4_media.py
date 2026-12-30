"""Testes automatizados da Fase 4 — Captura Visual Precisa (PyMuPDF, Pillow, VisionRanker, MediaHunter)."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path
from typing import Any, TypeVar

import httpx
import pymupdf as fitz
from fastapi.testclient import TestClient
from PIL import Image
from pydantic import BaseModel

from services.api.main import app, get_media_hunter
from services.api.media.article_capture import ArticleCaptureService
from services.api.media.cutout_service import CutoutService
from services.api.media.media_hunter import MediaHunter, StockMediaClient
from services.api.media.scene_detector import (
    ContactSheetResult,
    SceneDetectorService,
    SceneSegment,
    VideoSearchResult,
)
from services.api.media.vision_ranker import (
    RankedSceneDecision,
    VisionRanker,
    VisionRankingResponse,
)
from tiplabs.schemas import Beat, BeatMedia, Chapter, Fonte, VideoScript

T = TypeVar("T", bound=BaseModel)


def _create_in_memory_multiline_pdf() -> bytes:
    """Cria um PDF real em memória via PyMuPDF com um parágrafo quebrando em múltiplas linhas."""
    doc = fitz.open()
    page = doc.new_page(width=595, height=842)  # A4
    text_rect = fitz.Rect(72, 120, 340, 360)
    paragraph = (
        "National Seafood Fraud Study 2024.\n"
        "DNA barcoding revealed that thirty three percent of retail white fish samples "
        "tested across twenty two states were mislabeled as higher value snapper."
    )
    page.insert_textbox(text_rect, paragraph, fontsize=12, fontname="helv")
    pdf_bytes = doc.tobytes()
    doc.close()
    return pdf_bytes


class FakeVisionLLM:
    """Mock multimodal para VisionRanker: rejeita âncora (#0) e ranqueia Top 3 B-roll (#1, #2, #3)."""

    def __init__(self) -> None:
        self.received_images: list[Path] = []

    def generate_structured_multimodal(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        image_paths: list[Path],
        response_model: type[T],
        temperature: float = 0.1,
        agent_name: str = "",
    ) -> T:
        self.received_images.extend(image_paths)
        return VisionRankingResponse(
            selected_top3=[
                RankedSceneDecision(
                    scene_index=1,
                    accepted=True,
                    rank=1,
                    score=0.95,
                    reason="Clean B-roll of commercial fishing port boxes.",
                ),
                RankedSceneDecision(
                    scene_index=2,
                    accepted=True,
                    rank=2,
                    score=0.88,
                    reason="Close-up of white fish fillets on supermarket ice.",
                ),
                RankedSceneDecision(
                    scene_index=3,
                    accepted=True,
                    rank=3,
                    score=0.81,
                    reason="Cold storage warehouse logistics shot.",
                ),
            ],
            rejected=[
                RankedSceneDecision(
                    scene_index=0,
                    accepted=False,
                    rejection_reason="News anchor talking head in studio.",
                )
            ],
        )  # type: ignore[return-value]


def test_pymupdf_real_300dpi_and_multiline_highlight_boxes(tmp_path: Path) -> None:
    """Testa PyMuPDF real gerando PDF em memória, renderizando PNG 300 DPI e extraindo
    highlight_boxes[] multi-linha com coordenadas normalizadas x, y, w, h."""
    pdf_bytes = _create_in_memory_multiline_pdf()
    service = ArticleCaptureService()
    out_png = tmp_path / "article_300dpi.png"

    # Trecho que deliberadamente atravessa múltiplas linhas no textbox estreito
    target_quote = (
        "thirty three percent of retail white fish samples "
        "tested across twenty two states were mislabeled"
    )
    rendered_path, boxes = service.render_and_highlight_pdf(
        pdf_source=pdf_bytes,
        search_text=target_quote,
        output_png=out_png,
        dpi=300,
    )

    assert rendered_path.exists()
    with Image.open(rendered_path) as img:
        # A4 a 300 DPI ≈ 2480 x 3508 px
        assert img.width >= 2400
        assert img.height >= 3400

    # Deve extrair múltiplas caixas (1 por linha quebrada) com coordenadas normalizadas [0..1]
    assert len(boxes) >= 2
    for box in boxes:
        assert box.page == 1
        assert box.x is not None and 0.0 <= box.x <= 1.0
        assert box.y is not None and 0.0 <= box.y <= 1.0
        assert box.w is not None and 0.0 < box.w <= 1.0
        assert box.h is not None and 0.0 < box.h <= 1.0
        assert box.x + box.w <= 1.0001
        assert box.y + box.h <= 1.0001


def test_article_capture_openalex_and_fallback_card(tmp_path: Path) -> None:
    """Testa resolução OpenAlex -> PDF aberto e fallback para documento_destaque."""
    pdf_bytes = _create_in_memory_multiline_pdf()

    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if "api.openalex.org" in url and "10.1000/open" in url:
            return httpx.Response(
                200,
                json={"best_oa_location": {"pdf_url": "https://repo.example.org/paper.pdf"}},
            )
        if url == "https://repo.example.org/paper.pdf":
            return httpx.Response(200, content=pdf_bytes)
        return httpx.Response(404)

    service = ArticleCaptureService(
        http_client=httpx.Client(transport=httpx.MockTransport(handler))
    )

    # Caso 1: PDF aberto encontrado via OpenAlex
    beat_open = Beat(
        beat_id="b_pdf_open",
        camada_narrativa="dado",
        narration_text="thirty three percent of retail white fish samples tested across twenty two states",
        fonte=Fonte(nome="Oceana Study", data="2024-03-15", url_ou_doi="10.1000/open"),
        media=BeatMedia(visual_type="pdf_academico"),
    )
    res_open = service.capture_for_beat(beat_open, tmp_path / "open")
    assert res_open.fallback_used is False
    assert res_open.visual_type == "pdf_academico"
    assert len(res_open.highlight_boxes) >= 2
    assert Path(res_open.image_path).exists()

    # Caso 2: Paywall / sem PDF aberto -> fallback documento_destaque
    beat_closed = Beat(
        beat_id="b_pdf_closed",
        camada_narrativa="dado",
        narration_text="Dados restritos do relatório fechado.",
        fonte=Fonte(nome="Paywalled Journal", data="2024-05-01", url_ou_doi="10.1000/closed"),
        media=BeatMedia(visual_type="pdf_academico"),
    )
    res_closed = service.capture_for_beat(beat_closed, tmp_path / "closed")
    assert res_closed.fallback_used is True
    assert res_closed.visual_type == "documento_destaque"
    assert beat_closed.media.visual_type == "documento_destaque"
    assert Path(res_closed.image_path).exists()


def test_pillow_contact_sheet_and_channel_prioritization(tmp_path: Path) -> None:
    """Testa geração real do contact sheet via Pillow e priorização de canais jornalísticos/federais."""
    # Mock de saída JSONL do yt-dlp ytsearch5
    ytdlp_lines = "\n".join(
        [
            json.dumps({"id": "vid_random", "title": "Random Vlog", "channel": "RandomVlogger", "duration": 120}),
            json.dumps({"id": "vid_reuters", "title": "Seafood Port", "channel": "Reuters", "duration": 180}),
            json.dumps({"id": "vid_cspan", "title": "FDA Hearing", "channel": "C-SPAN", "duration": 600}),
        ]
    )

    def fake_runner(cmd: list[str]) -> subprocess.CompletedProcess[str]:
        return subprocess.CompletedProcess(cmd, 0, stdout=ytdlp_lines, stderr="")

    detector = SceneDetectorService(cmd_runner=fake_runner)
    results = detector.search_videos("commercial fishing port", max_results=5)
    assert len(results) == 3
    # C-SPAN (domínio público, score 100) -> Reuters (jornalístico, score 90) -> RandomVlogger (10)
    assert results[0].channel == "C-SPAN"
    assert results[0].licenca == "dominio_publico"
    assert results[1].channel == "Reuters"
    assert results[2].channel == "RandomVlogger"

    # Cria 4 frames reais via Pillow e monta contact sheet real
    scenes: list[SceneSegment] = []
    colors = [(200, 50, 50), (50, 180, 70), (50, 90, 210), (190, 160, 40)]
    for i, color in enumerate(colors):
        frame_p = tmp_path / f"frame_{i}.png"
        Image.new("RGB", (640, 360), color=color).save(frame_p)
        scenes.append(
            SceneSegment(
                index=i,
                start_s=i * 4.0,
                end_s=(i + 1) * 4.0,
                duration_s=4.0,
                mid_s=i * 4.0 + 2.0,
                frame_path=str(frame_p),
            )
        )

    sheet_path = tmp_path / "contact_sheet.png"
    detector.build_contact_sheet(scenes, sheet_path, cols=2, thumb_size=(320, 180))
    assert sheet_path.exists()
    with Image.open(sheet_path) as sheet:
        assert sheet.format == "PNG"
        assert sheet.width == 2 * 320 + 3 * 12
        assert sheet.height == 2 * 180 + 3 * 12


def test_media_hunter_and_fastapi_hunt_and_select_candidate(tmp_path: Path) -> None:
    """Testa VisionRanker, MediaHunter (4 visual_types) e endpoints /media/hunt + /media/select-candidate."""
    pdf_bytes = _create_in_memory_multiline_pdf()
    pdf_file = tmp_path / "local_study.pdf"
    pdf_file.write_bytes(pdf_bytes)

    # Mock de comando yt-dlp que cria arquivos .mp4 stub para download cirúrgico 1080p
    recorded_cmds: list[list[str]] = []

    def fake_download_cmd(cmd: list[str]) -> subprocess.CompletedProcess[str]:
        recorded_cmds.append(cmd)
        if "-o" in cmd:
            out_idx = cmd.index("-o") + 1
            out_file = Path(cmd[out_idx])
            out_file.parent.mkdir(parents=True, exist_ok=True)
            out_file.write_bytes(b"fake-mp4-1080p-clip")
        return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")

    class MockSceneDetector(SceneDetectorService):
        def search_videos(self, search_query_en: str, *, max_results: int = 5) -> list[VideoSearchResult]:
            return [
                VideoSearchResult(
                    video_id="reuters_001",
                    title="Port Inspection",
                    url="https://www.youtube.com/watch?v=reuters_001",
                    channel="Reuters",
                    duration_s=120.0,
                    priority_score=90,
                    licenca="licenciado",
                )
            ]

        def build_proxy_contact_sheet(self, video: VideoSearchResult, work_dir: Path) -> ContactSheetResult:
            work_dir.mkdir(parents=True, exist_ok=True)
            scenes = []
            for i in range(4):
                fp = work_dir / f"s_{i}.png"
                Image.new("RGB", (320, 180), color=(40 * i, 100, 160)).save(fp)
                scenes.append(
                    SceneSegment(
                        index=i,
                        start_s=i * 5.0,
                        end_s=i * 5.0 + 4.5,
                        duration_s=4.5,
                        mid_s=i * 5.0 + 2.25,
                        frame_path=str(fp),
                    )
                )
            sheet_p = work_dir / "sheet.png"
            self.build_contact_sheet(scenes, sheet_p)
            return ContactSheetResult(
                video=video,
                proxy_path=str(work_dir / "proxy.mp4"),
                scenes=scenes,
                contact_sheet_path=str(sheet_p),
            )

    def pexels_handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "videos": [
                    {
                        "url": "https://pexels.com/v1",
                        "image": "https://pexels.com/i1.jpg",
                        "user": {"name": "OceanCam"},
                        "video_files": [{"link": "https://cdn.pexels.com/v1_1080p.mp4"}],
                    },
                    {
                        "url": "https://pexels.com/v2",
                        "image": "https://pexels.com/i2.jpg",
                        "user": {"name": "MarketShot"},
                        "video_files": [{"link": "https://cdn.pexels.com/v2_1080p.mp4"}],
                    },
                ]
            },
        )

    fake_vision = FakeVisionLLM()
    hunter = MediaHunter(
        scene_detector=MockSceneDetector(),
        vision_ranker=VisionRanker(fake_vision, cmd_runner=fake_download_cmd),  # type: ignore[arg-type]
        article_capture=ArticleCaptureService(),
        cutout_service=CutoutService(allow_pillow_alpha_fallback=True),
        stock_client=StockMediaClient(
            pexels_api_key="test-pexels",
            http_client=httpx.Client(transport=httpx.MockTransport(pexels_handler)),
        ),
    )

    sample_photo = tmp_path / "real_photo_input.png"
    Image.new("RGB", (800, 600), color=(210, 195, 180)).save(sample_photo)

    script = VideoScript(
        script_id="vid_media_001",
        title="Seafood Investigation",
        perfil="US",
        concretude="fisico",
        chapters=[
            Chapter(
                chapter_id="ch_01",
                kind="conteudo",
                title="Proof",
                beats=[
                    Beat(
                        beat_id="b_footage",
                        camada_narrativa="mecanismo",
                        narration_text="Boxes of white fish arrive at commercial ports without labels.",
                        media=BeatMedia(
                            visual_type="footage_real",
                            search_query_en="commercial fishing port warehouse boxes",
                        ),
                    ),
                    Beat(
                        beat_id="b_pdf",
                        camada_narrativa="dado",
                        narration_text="thirty three percent of retail white fish samples tested across twenty two states",
                        fonte=Fonte(nome="Oceana Study", data="2024-03-15", url_ou_doi=str(pdf_file)),
                        media=BeatMedia(visual_type="pdf_academico"),
                    ),
                    Beat(
                        beat_id="b_cutout",
                        camada_narrativa="comentario",
                        narration_text="Compare the $12 fillet with the $48 label.",
                        media=BeatMedia(
                            visual_type="colagem_2_5d",
                            origem_url=str(sample_photo),
                        ),
                    ),
                    Beat(
                        beat_id="b_stock",
                        camada_narrativa="transicao",
                        narration_text="Walk into any supermarket seafood aisle.",
                        media=BeatMedia(
                            visual_type="broll_stock",
                            search_query_en="supermarket seafood aisle",
                        ),
                    ),
                ],
            )
        ],
    )

    app.dependency_overrides[get_media_hunter] = lambda: hunter
    try:
        client = TestClient(app)

        # 1. POST /api/v1/media/hunt
        hunt_resp = client.post(
            "/api/v1/media/hunt",
            json={"script": script.model_dump(), "output_dir": str(tmp_path / "media_out")},
        )
        assert hunt_resp.status_code == 200, hunt_resp.text
        hunt_data = hunt_resp.json()

        beats_by_id = {
            b["beat_id"]: b
            for ch in hunt_data["script"]["chapters"]
            for b in ch["beats"]
        }

        # Verifica footage_real: Top 3 candidatos, crédito Reuters, download cirúrgico --download-sections
        bf = beats_by_id["b_footage"]
        assert len(bf["media"]["candidates"]) == 3
        assert bf["media"]["credito"] == "Reuters"
        assert bf["media"]["selected_candidate_id"] == "b_footage_c1"
        assert any("--download-sections" in cmd for cmd in recorded_cmds)
        assert len(fake_vision.received_images) == 1

        # Verifica pdf_academico: PNG 300 DPI + highlight_boxes multi-linha
        bp = beats_by_id["b_pdf"]
        assert len(bp["media"]["highlight_boxes"]) >= 2
        assert Path(bp["media"]["origem_url"]).exists()

        # Verifica colagem_2_5d: PNG RGBA gerado
        bc = beats_by_id["b_cutout"]
        assert Path(bc["media"]["origem_url"]).exists()
        with Image.open(bc["media"]["origem_url"]) as cut_img:
            assert cut_img.mode == "RGBA"

        # Verifica broll_stock: candidatos Pexels
        bs = beats_by_id["b_stock"]
        assert len(bs["media"]["candidates"]) == 2
        assert "Pexels" in bs["media"]["credito"]

        # 2. POST /api/v1/media/select-candidate (troca em 1 clique para candidato 2)
        sel_resp = client.post(
            "/api/v1/media/select-candidate",
            json={
                "script": hunt_data["script"],
                "beat_id": "b_footage",
                "candidate_id": "b_footage_c2",
            },
        )
        assert sel_resp.status_code == 200, sel_resp.text
        sel_data = sel_resp.json()
        assert sel_data["beat"]["media"]["selected_candidate_id"] == "b_footage_c2"
        assert sel_data["beat"]["media"]["origem_url"] == bf["media"]["candidates"][1]["local_path"]
    finally:
        app.dependency_overrides.clear()
