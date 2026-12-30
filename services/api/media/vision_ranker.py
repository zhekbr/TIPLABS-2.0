"""Curadoria multimodal de planos B-roll (Gemini Flash) + download cirúrgico 1080p."""

from __future__ import annotations

import subprocess
from pathlib import Path
from typing import Callable, Optional

from pydantic import BaseModel, ConfigDict, Field

from services.api.agents.llm_client import UnifiedLLMClient
from services.api.media.scene_detector import ContactSheetResult, SceneSegment
from tiplabs.schemas import Beat, MediaCandidate

VISION_RANKER_SYSTEM_PROMPT = """Você é o Curador Visual de B-roll do TipLabs 2.0 (DNA Elementar).
Você receberá um contact sheet numerado (#0, #1, #2...) extraído de um vídeo jornalístico/documental e a narração do beat.

Regras rigorosas de curadoria:
1. REJEITAR obrigatoriamente qualquer plano com:
   - âncoras de telejornal em estúdio;
   - entrevistas / talking heads olhando para câmera ou entrevistador;
   - telas tomadas por texto gigante, slides de apresentação ou gráficos de TV;
   - marca d'água central ou tarja intrusiva cobrindo o assunto.
2. RANQUEAR os Top 3 planos limpos (clean B-roll) com maior aderência semântica à narração.
3. Retorne `selected_top3` ordenado do melhor (rank 1) ao 3º melhor (rank 3) e liste os descartados em `rejected` com `rejection_reason`.
"""


class VisionRankerError(RuntimeError):
    """Erro na curadoria multimodal ou download cirúrgico 1080p."""


class RankedSceneDecision(BaseModel):
    model_config = ConfigDict(extra="forbid")

    scene_index: int = Field(..., ge=0)
    accepted: bool
    rank: Optional[int] = Field(default=None, ge=1, le=3)
    score: float = Field(default=0.0, ge=0.0, le=1.0)
    rejection_reason: Optional[str] = None
    reason: str = ""


class VisionRankingResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    selected_top3: list[RankedSceneDecision] = Field(default_factory=list, max_length=3)
    rejected: list[RankedSceneDecision] = Field(default_factory=list)


def _default_run_cmd(cmd: list[str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(cmd, capture_output=True, text=True, check=False)


def _format_ts(seconds: float) -> str:
    total = max(0.0, seconds)
    mins = int(total // 60)
    secs = total - mins * 60
    return f"{mins:02d}:{secs:05.2f}"


class VisionRanker:
    """Envia contact sheet numerado ao Vision LLM e baixa cirurgicamente Top 3 em 1080p."""

    def __init__(
        self,
        llm: UnifiedLLMClient,
        *,
        cmd_runner: Callable[[list[str]], subprocess.CompletedProcess[str]] = _default_run_cmd,
    ) -> None:
        self.llm = llm
        self._run_cmd = cmd_runner

    def rank_contact_sheet(
        self,
        *,
        contact_sheet_path: Path,
        narration_text: str,
        scenes: list[SceneSegment],
    ) -> VisionRankingResponse:
        scene_summary = "\n".join(
            f"- #{s.index}: {s.start_s:.1f}s até {s.end_s:.1f}s (duração {s.duration_s:.1f}s)"
            for s in scenes
        )
        user_prompt = (
            f"Narração do beat:\n\"{narration_text}\"\n\n"
            f"Planos disponíveis no contact sheet:\n{scene_summary}\n\n"
            "Analise a imagem do contact sheet, rejeite âncoras/talking heads/texto gigante/marca d'água central "
            "e ranqueie os Top 3 planos de clean B-roll."
        )
        return self.llm.generate_structured_multimodal(
            system_prompt=VISION_RANKER_SYSTEM_PROMPT,
            user_prompt=user_prompt,
            image_paths=[contact_sheet_path],
            response_model=VisionRankingResponse,
            temperature=0.1,
            agent_name="vision_ranker",
        )

    def download_clip_1080p(
        self,
        *,
        video_url: str,
        start_s: float,
        end_s: float,
        output_path: Path,
    ) -> Path:
        """Download cirúrgico em 1080p apenas do trecho vencedor via yt-dlp --download-sections."""
        output_path.parent.mkdir(parents=True, exist_ok=True)
        section = f"*{_format_ts(start_s)}-{_format_ts(end_s)}"
        cmd = [
            "yt-dlp",
            "-f",
            "bestvideo[height<=1080]+bestaudio/best[height<=1080]/best",
            "--download-sections",
            section,
            "--force-keyframes-at-cuts",
            "--merge-output-format",
            "mp4",
            "-o",
            str(output_path),
            video_url,
        ]
        proc = self._run_cmd(cmd)
        if proc.returncode != 0:
            raise VisionRankerError(
                f"Falha no download cirúrgico 1080p ({section}) de '{video_url}': {proc.stderr.strip()}"
            )
        return output_path

    def curate_and_download(
        self,
        *,
        beat: Beat,
        sheet_result: ContactSheetResult,
        clips_dir: Path,
    ) -> list[MediaCandidate]:
        """Ranqueia os planos, baixa os Top 3 em 1080p e atualiza `beat.media`."""
        ranking = self.rank_contact_sheet(
            contact_sheet_path=Path(sheet_result.contact_sheet_path),
            narration_text=beat.narration_text,
            scenes=sheet_result.scenes,
        )

        scene_by_idx = {s.index: s for s in sheet_result.scenes}
        accepted_decisions = [d for d in ranking.selected_top3 if d.accepted and d.scene_index in scene_by_idx]
        accepted_decisions.sort(key=lambda d: (d.rank or 99, -d.score))
        accepted_decisions = accepted_decisions[:3]

        candidates: list[MediaCandidate] = []
        for pos, decision in enumerate(accepted_decisions, start=1):
            scene = scene_by_idx[decision.scene_index]
            clip_path = clips_dir / f"{beat.beat_id}_cand{pos}_s{scene.index}.mp4"
            self.download_clip_1080p(
                video_url=sheet_result.video.url,
                start_s=scene.start_s,
                end_s=scene.end_s,
                output_path=clip_path,
            )
            candidates.append(
                MediaCandidate(
                    candidate_id=f"{beat.beat_id}_c{pos}",
                    rank=pos,
                    url=sheet_result.video.url,
                    local_path=str(clip_path),
                    credito=sheet_result.video.channel,
                    licenca=sheet_result.video.licenca,
                    start_s=scene.start_s,
                    end_s=scene.end_s,
                    score=decision.score,
                    reason=decision.reason,
                    thumbnail_path=scene.frame_path,
                )
            )

        beat.media.candidates = candidates
        if candidates:
            top = candidates[0]
            beat.media.selected_candidate_id = top.candidate_id
            beat.media.origem_url = top.local_path or top.url
            beat.media.credito = top.credito
            beat.media.licenca = top.licenca

        return candidates
