"""Detecção de planos (PySceneDetect), busca yt-dlp e montagem de Contact Sheet (Pillow)."""

from __future__ import annotations

import json
import math
import subprocess
from pathlib import Path
from typing import Callable, Optional

from PIL import Image, ImageDraw, ImageFont
from pydantic import BaseModel, ConfigDict, Field

from tiplabs.schemas import LicencaMidia

PRIORITY_NEWS_CHANNELS: tuple[str, ...] = (
    "Reuters",
    "Bloomberg",
    "Al Jazeera English",
    "DW",
    "CNBC",
    "Euronews",
)

PRIORITY_PUBLIC_DOMAIN_CHANNELS: tuple[str, ...] = (
    "C-SPAN",
    "FDA",
    "FTC",
    "National Archives",
)


class SceneDetectorError(RuntimeError):
    """Erro na busca de vídeo, detecção de cenas ou geração de contact sheet."""


class VideoSearchResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    video_id: str
    title: str
    url: str
    channel: str
    duration_s: float = Field(default=0.0, ge=0.0)
    priority_score: int = 0
    licenca: LicencaMidia = "licenciado"


class SceneSegment(BaseModel):
    model_config = ConfigDict(extra="forbid")

    index: int = Field(..., ge=0)
    start_s: float = Field(..., ge=0.0)
    end_s: float = Field(..., ge=0.0)
    duration_s: float = Field(..., ge=0.0)
    mid_s: float = Field(..., ge=0.0)
    frame_path: str = ""


class ContactSheetResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    video: VideoSearchResult
    proxy_path: str
    scenes: list[SceneSegment] = Field(default_factory=list)
    contact_sheet_path: str


def classify_channel(channel: str) -> tuple[int, LicencaMidia]:
    """Atribui pontuação de prioridade e tipo de licença ao canal de origem."""
    ch_low = channel.strip().lower()
    for name in PRIORITY_PUBLIC_DOMAIN_CHANNELS:
        if name.lower() in ch_low:
            return (100, "dominio_publico")
    for name in PRIORITY_NEWS_CHANNELS:
        if name.lower() in ch_low:
            return (90, "licenciado")
    return (10, "licenciado")


def _default_run_cmd(cmd: list[str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(cmd, capture_output=True, text=True, check=False)


class SceneDetectorService:
    """Busca vídeos via yt-dlp, baixa proxy 360p, detecta planos >= 3s com PySceneDetect
    e gera contact sheet numerado via Pillow."""

    def __init__(
        self,
        *,
        min_scene_duration_s: float = 3.0,
        content_threshold: float = 27.0,
        cmd_runner: Callable[[list[str]], subprocess.CompletedProcess[str]] = _default_run_cmd,
    ) -> None:
        self.min_scene_duration_s = min_scene_duration_s
        self.content_threshold = content_threshold
        self._run_cmd = cmd_runner

    def search_videos(self, search_query_en: str, *, max_results: int = 5) -> list[VideoSearchResult]:
        """Executa `yt-dlp ytsearch5:<search_query_en>` priorizando canais jornalísticos e US federais."""
        query = search_query_en.strip()
        if not query:
            return []

        cmd = [
            "yt-dlp",
            "--dump-json",
            "--no-warnings",
            "--skip-download",
            f"ytsearch{max_results}:{query}",
        ]
        proc = self._run_cmd(cmd)
        if proc.returncode != 0:
            raise SceneDetectorError(
                f"Falha ao buscar vídeos via yt-dlp para '{query}': {proc.stderr.strip()}"
            )

        results: list[VideoSearchResult] = []
        for line in proc.stdout.splitlines():
            line = line.strip()
            if not line:
                continue
            try:
                data = json.loads(line)
            except json.JSONDecodeError:
                continue

            channel = str(data.get("channel") or data.get("uploader") or "Unknown")
            priority, licenca = classify_channel(channel)
            video_id = str(data.get("id") or "")
            url = str(data.get("webpage_url") or (f"https://www.youtube.com/watch?v={video_id}" if video_id else ""))
            if not url:
                continue
            results.append(
                VideoSearchResult(
                    video_id=video_id or url,
                    title=str(data.get("title") or ""),
                    url=url,
                    channel=channel,
                    duration_s=float(data.get("duration") or 0.0),
                    priority_score=priority,
                    licenca=licenca,
                )
            )

        results.sort(key=lambda r: r.priority_score, reverse=True)
        return results

    def download_proxy_360p(self, video_url: str, output_path: Path) -> Path:
        """Baixa proxy leve em 360p via yt-dlp para análise rápida de cenas."""
        output_path.parent.mkdir(parents=True, exist_ok=True)
        cmd = [
            "yt-dlp",
            "-f",
            "bestvideo[height<=360]+bestaudio/best[height<=360]/worst",
            "--merge-output-format",
            "mp4",
            "-o",
            str(output_path),
            video_url,
        ]
        proc = self._run_cmd(cmd)
        if proc.returncode != 0:
            raise SceneDetectorError(
                f"Falha ao baixar proxy 360p de '{video_url}': {proc.stderr.strip()}"
            )
        return output_path

    def detect_scenes(self, video_path: Path) -> list[SceneSegment]:
        """Isola planos com duração >= min_scene_duration_s usando PySceneDetect (ContentDetector)."""
        from scenedetect import ContentDetector, SceneManager, open_video

        video = open_video(str(video_path))
        scene_manager = SceneManager()
        scene_manager.add_detector(ContentDetector(threshold=self.content_threshold))
        scene_manager.detect_scenes(video=video)
        raw_scenes = scene_manager.get_scene_list()

        segments: list[SceneSegment] = []
        if not raw_scenes:
            # Fallback para vídeo de plano único contínuo
            total_s = float(video.duration.get_seconds())
            if total_s >= self.min_scene_duration_s:
                segments.append(
                    SceneSegment(
                        index=0,
                        start_s=0.0,
                        end_s=round(total_s, 3),
                        duration_s=round(total_s, 3),
                        mid_s=round(total_s / 2.0, 3),
                    )
                )
            return segments

        idx = 0
        for start_tc, end_tc in raw_scenes:
            start_s = float(start_tc.get_seconds())
            end_s = float(end_tc.get_seconds())
            dur_s = end_s - start_s
            if dur_s >= self.min_scene_duration_s:
                segments.append(
                    SceneSegment(
                        index=idx,
                        start_s=round(start_s, 3),
                        end_s=round(end_s, 3),
                        duration_s=round(dur_s, 3),
                        mid_s=round(start_s + dur_s / 2.0, 3),
                    )
                )
                idx += 1
        return segments

    def extract_mid_frame(self, video_path: Path, timestamp_s: float, output_path: Path) -> Path:
        """Extrai o frame central de um plano via FFmpeg."""
        output_path.parent.mkdir(parents=True, exist_ok=True)
        cmd = [
            "ffmpeg",
            "-y",
            "-v",
            "error",
            "-ss",
            f"{timestamp_s:.3f}",
            "-i",
            str(video_path),
            "-frames:v",
            "1",
            "-q:v",
            "2",
            str(output_path),
        ]
        proc = self._run_cmd(cmd)
        if proc.returncode != 0:
            raise SceneDetectorError(
                f"Falha ao extrair frame em {timestamp_s:.2f}s de '{video_path}': {proc.stderr.strip()}"
            )
        return output_path

    def build_contact_sheet(
        self,
        scenes: list[SceneSegment],
        output_path: Path,
        *,
        cols: int = 3,
        thumb_size: tuple[int, int] = (320, 180),
        padding: int = 12,
    ) -> Path:
        """Monta grade numerada (contact sheet) via Pillow com índice e timestamps de cada plano."""
        if not scenes:
            raise SceneDetectorError("Não há planos para montar o contact sheet.")

        tw, th = thumb_size
        cols = max(1, min(cols, len(scenes)))
        rows = math.ceil(len(scenes) / cols)
        sheet_w = cols * tw + (cols + 1) * padding
        sheet_h = rows * th + (rows + 1) * padding

        sheet = Image.new("RGB", (sheet_w, sheet_h), color=(18, 18, 22))
        draw = ImageDraw.Draw(sheet)
        font = ImageFont.load_default()

        for pos, scene in enumerate(scenes):
            row = pos // cols
            col = pos % cols
            x = padding + col * (tw + padding)
            y = padding + row * (th + padding)

            frame_file = Path(scene.frame_path)
            if frame_file.exists():
                with Image.open(frame_file) as img:
                    thumb = img.convert("RGB").resize((tw, th), Image.Resampling.LANCZOS)
            else:
                thumb = Image.new("RGB", (tw, th), color=(45, 45, 55))

            sheet.paste(thumb, (x, y))

            # Badge numerado no canto superior esquerdo de cada célula
            label = f"#{scene.index}  {scene.start_s:.1f}s-{scene.end_s:.1f}s"
            badge_w = min(tw - 8, 155)
            badge_h = 24
            draw.rectangle(
                [x + 4, y + 4, x + 4 + badge_w, y + 4 + badge_h],
                fill=(15, 15, 15),
                outline=(235, 64, 52),
                width=2,
            )
            draw.text((x + 10, y + 10), label, fill=(255, 255, 255), font=font)

        output_path.parent.mkdir(parents=True, exist_ok=True)
        sheet.save(output_path, format="PNG")
        return output_path

    def build_proxy_contact_sheet(
        self,
        video: VideoSearchResult,
        work_dir: Path,
    ) -> ContactSheetResult:
        """Executa o fluxo completo: proxy 360p -> PySceneDetect -> mid-frames -> contact sheet."""
        work_dir.mkdir(parents=True, exist_ok=True)
        proxy_path = work_dir / f"{video.video_id}_360p.mp4"
        self.download_proxy_360p(video.url, proxy_path)

        scenes = self.detect_scenes(proxy_path)
        frames_dir = work_dir / "frames"
        for scene in scenes:
            frame_path = frames_dir / f"scene_{scene.index:03d}.png"
            self.extract_mid_frame(proxy_path, scene.mid_s, frame_path)
            scene.frame_path = str(frame_path)

        sheet_path = work_dir / f"{video.video_id}_contact_sheet.png"
        self.build_contact_sheet(scenes, sheet_path)

        return ContactSheetResult(
            video=video,
            proxy_path=str(proxy_path),
            scenes=scenes,
            contact_sheet_path=str(sheet_path),
        )
