"""Orquestrador MediaHunter: roteia cada beat por visual_type e gerencia candidatos Top 3."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Optional

import httpx
from pydantic import BaseModel, ConfigDict, Field

from services.api.media.article_capture import ArticleCaptureService
from services.api.media.cutout_service import CutoutService
from services.api.media.scene_detector import SceneDetectorService
from services.api.media.vision_ranker import VisionRanker
from tiplabs.schemas import Beat, MediaCandidate, VideoScript


class MediaHunterError(RuntimeError):
    """Erro durante a captura ou seleção de mídia visual."""


class BeatHuntSummary(BaseModel):
    model_config = ConfigDict(extra="forbid")

    beat_id: str
    visual_type: str
    candidates_count: int = 0
    selected_candidate_id: Optional[str] = None
    credito: str = ""
    origem_url: str = ""


class MediaHuntResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    script: VideoScript
    processed_beats: list[BeatHuntSummary] = Field(default_factory=list)


class StockMediaClient:
    """Cliente de B-roll licenciado/CC via Pexels / Pixabay para beats `broll_stock`."""

    def __init__(
        self,
        *,
        pexels_api_key: Optional[str] = None,
        pixabay_api_key: Optional[str] = None,
        timeout_s: float = 20.0,
        http_client: Optional[httpx.Client] = None,
    ) -> None:
        self.pexels_api_key = pexels_api_key or os.getenv("PEXELS_API_KEY", "")
        self.pixabay_api_key = pixabay_api_key or os.getenv("PIXABAY_API_KEY", "")
        self.timeout_s = timeout_s
        self._http_client = http_client

    def _get(self, url: str, headers: Optional[dict[str, str]] = None) -> httpx.Response:
        if self._http_client is not None:
            return self._http_client.get(url, headers=headers or {})
        with httpx.Client(timeout=self.timeout_s) as client:
            return client.get(url, headers=headers or {})

    def search_top3(self, beat_id: str, query_en: str) -> list[MediaCandidate]:
        query = query_en.strip()
        if not query:
            return []

        if self.pexels_api_key:
            resp = self._get(
                f"https://api.pexels.com/videos/search?query={query}&per_page=3",
                headers={"Authorization": self.pexels_api_key},
            )
            if resp.status_code == 200:
                videos = resp.json().get("videos", [])[:3]
                candidates: list[MediaCandidate] = []
                for idx, v in enumerate(videos, start=1):
                    files = v.get("video_files") or []
                    best_file = files[0].get("link", "") if files else v.get("url", "")
                    user = (v.get("user") or {}).get("name", "Pexels")
                    candidates.append(
                        MediaCandidate(
                            candidate_id=f"{beat_id}_stock_{idx}",
                            rank=idx,
                            url=str(best_file),
                            local_path="",
                            credito=f"Pexels / {user}",
                            licenca="licenciado",
                            score=round(1.0 - (idx - 1) * 0.1, 2),
                            reason="Pexels stock B-roll",
                            thumbnail_path=str(v.get("image", "")),
                        )
                    )
                return candidates

        if self.pixabay_api_key:
            resp = self._get(
                f"https://pixabay.com/api/videos/?key={self.pixabay_api_key}&q={query}&per_page=3"
            )
            if resp.status_code == 200:
                hits = resp.json().get("hits", [])[:3]
                candidates = []
                for idx, h in enumerate(hits, start=1):
                    medium = (h.get("videos") or {}).get("medium") or {}
                    url = medium.get("url", h.get("pageURL", ""))
                    candidates.append(
                        MediaCandidate(
                            candidate_id=f"{beat_id}_stock_{idx}",
                            rank=idx,
                            url=str(url),
                            local_path="",
                            credito=f"Pixabay / {h.get('user', 'Pixabay')}",
                            licenca="cc",
                            score=round(1.0 - (idx - 1) * 0.1, 2),
                            reason="Pixabay stock B-roll",
                            thumbnail_path="",
                        )
                    )
                return candidates

        return []


class MediaHunter:
    """Roteia cada beat pelo `visual_type` (`footage_real`, `pdf_academico`, `colagem_2_5d`, `broll_stock`)."""

    def __init__(
        self,
        *,
        scene_detector: Optional[SceneDetectorService] = None,
        vision_ranker: Optional[VisionRanker] = None,
        article_capture: Optional[ArticleCaptureService] = None,
        cutout_service: Optional[CutoutService] = None,
        stock_client: Optional[StockMediaClient] = None,
    ) -> None:
        self.scene_detector = scene_detector or SceneDetectorService()
        self.vision_ranker = vision_ranker
        self.article_capture = article_capture or ArticleCaptureService()
        self.cutout_service = cutout_service or CutoutService()
        self.stock_client = stock_client or StockMediaClient()

    def _hunt_footage_real(self, beat: Beat, beat_dir: Path) -> None:
        query = beat.media.search_query_en.strip() or beat.narration_text[:80]
        videos = self.scene_detector.search_videos(query, max_results=5)
        if not videos or self.vision_ranker is None:
            return

        top_video = videos[0]
        sheet_result = self.scene_detector.build_proxy_contact_sheet(
            top_video, beat_dir / "proxy"
        )
        self.vision_ranker.curate_and_download(
            beat=beat,
            sheet_result=sheet_result,
            clips_dir=beat_dir / "clips",
        )

    def _hunt_broll_stock(self, beat: Beat) -> None:
        query = beat.media.search_query_en.strip() or beat.narration_text[:80]
        candidates = self.stock_client.search_top3(beat.beat_id, query)
        beat.media.candidates = candidates
        if candidates:
            top = candidates[0]
            beat.media.selected_candidate_id = top.candidate_id
            beat.media.origem_url = top.url
            beat.media.credito = top.credito
            beat.media.licenca = top.licenca

    def _hunt_pdf_academico(self, beat: Beat, beat_dir: Path) -> None:
        result = self.article_capture.capture_for_beat(beat, beat_dir / "article")
        candidate = MediaCandidate(
            candidate_id=f"{beat.beat_id}_article_1",
            rank=1,
            url=result.source_url,
            local_path=result.image_path,
            credito=result.credito,
            licenca=result.licenca,
            score=0.95 if not result.fallback_used else 0.75,
            reason="PyMuPDF 300 DPI + highlight_boxes" if not result.fallback_used else "Fallback documento_destaque",
            thumbnail_path=result.image_path,
        )
        beat.media.candidates = [candidate]
        beat.media.selected_candidate_id = candidate.candidate_id

    def _hunt_colagem_2_5d(self, beat: Beat, beat_dir: Path) -> None:
        src_path = Path(beat.media.origem_url) if beat.media.origem_url else None
        out_png = beat_dir / "cutouts" / f"{beat.beat_id}_cutout.png"
        cut_path = self.cutout_service.remove_background(
            input_path=src_path,
            output_path=out_png,
            label=beat.beat_id,
        )
        candidate = MediaCandidate(
            candidate_id=f"{beat.beat_id}_cutout_1",
            rank=1,
            url=beat.media.origem_url,
            local_path=str(cut_path),
            credito=beat.media.credito,
            licenca=beat.media.licenca,
            score=0.9,
            reason="Recorte PNG RGBA para colagem 2.5D",
            thumbnail_path=str(cut_path),
        )
        beat.media.candidates = [candidate]
        beat.media.selected_candidate_id = candidate.candidate_id
        beat.media.origem_url = str(cut_path)

    def hunt(self, script: VideoScript, output_dir: Path) -> MediaHuntResult:
        """Processa todos os beats do VideoScript de acordo com seu `visual_type`."""
        output_dir.mkdir(parents=True, exist_ok=True)
        summaries: list[BeatHuntSummary] = []

        for chapter in script.chapters:
            for beat in chapter.beats:
                beat_dir = output_dir / beat.beat_id
                vt = beat.media.visual_type

                if vt == "footage_real":
                    self._hunt_footage_real(beat, beat_dir)
                elif vt == "broll_stock":
                    self._hunt_broll_stock(beat)
                elif vt == "pdf_academico":
                    self._hunt_pdf_academico(beat, beat_dir)
                elif vt == "colagem_2_5d":
                    self._hunt_colagem_2_5d(beat, beat_dir)

                summaries.append(
                    BeatHuntSummary(
                        beat_id=beat.beat_id,
                        visual_type=beat.media.visual_type,
                        candidates_count=len(beat.media.candidates),
                        selected_candidate_id=beat.media.selected_candidate_id,
                        credito=beat.media.credito,
                        origem_url=beat.media.origem_url,
                    )
                )

        return MediaHuntResult(script=script, processed_beats=summaries)

    @staticmethod
    def select_candidate(
        script: VideoScript,
        beat_id: str,
        candidate_id: str,
    ) -> Beat:
        """Troca em 1 clique o candidato ativo de um beat."""
        target_beat: Optional[Beat] = None
        for chapter in script.chapters:
            for beat in chapter.beats:
                if beat.beat_id == beat_id:
                    target_beat = beat
                    break
            if target_beat is not None:
                break

        if target_beat is None:
            raise MediaHunterError(f"Beat '{beat_id}' não encontrado no roteiro.")

        chosen = next(
            (c for c in target_beat.media.candidates if c.candidate_id == candidate_id),
            None,
        )
        if chosen is None:
            raise MediaHunterError(
                f"Candidato '{candidate_id}' não encontrado no beat '{beat_id}'."
            )

        target_beat.media.selected_candidate_id = chosen.candidate_id
        target_beat.media.origem_url = chosen.local_path or chosen.url
        target_beat.media.credito = chosen.credito
        target_beat.media.licenca = chosen.licenca
        return target_beat
