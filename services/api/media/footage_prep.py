"""Preparação de footage anti-congelamento (TipLabs 2.0).

Regra de render: duração do beat <= duração útil do clipe.
Quando o clipe é mais curto que a fala, aplica nesta ordem exata:
  (1) Desacelera até 0.7x no máximo (`setpts`);
  (2) Loop com crossfade no ponto de menor movimento (`xfade`);
  (3) Corta o beat em dois clipes do mesmo assunto (`split_two_clips`).
Footage nunca congela no último frame.
"""

from __future__ import annotations

import subprocess
import tempfile
from pathlib import Path
from typing import Literal, Optional

from PIL import Image, ImageChops, ImageStat
from pydantic import BaseModel, ConfigDict, Field


FootagePrepStrategy = Literal[
    "trim_native",
    "slowdown",
    "crossfade_loop",
    "split_two_clips",
]


class FootagePrepResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    output_path: str
    strategy: FootagePrepStrategy
    source_duration_s: float = Field(..., ge=0.0)
    beat_duration_s: float = Field(..., gt=0.0)
    output_duration_s: float = Field(..., ge=0.0)
    playback_speed: float = Field(default=1.0, ge=0.7, le=1.0)
    loop_seam_s: Optional[float] = None
    secondary_clip_used: Optional[str] = None


def probe_video_duration_s(video_path: Path) -> float:
    """Retorna a duração útil real do clipe em segundos via ffprobe."""
    proc = subprocess.run(
        [
            "ffprobe",
            "-v",
            "error",
            "-show_entries",
            "format=duration",
            "-of",
            "default=noprint_wrappers=1:nokey=1",
            str(video_path),
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode != 0 or not proc.stdout.strip():
        raise RuntimeError(f"ffprobe falhou para '{video_path}': {proc.stderr[:200]}")
    return max(0.0, float(proc.stdout.strip()))


def find_lowest_motion_timestamp_s(video_path: Path, duration_s: float) -> float:
    """Encontra o ponto de menor movimento entre frames vizinhos (melhor costura para crossfade loop)."""
    if duration_s <= 1.2:
        return round(duration_s * 0.5, 2)

    with tempfile.TemporaryDirectory(prefix="tiplabs_motion_") as tmp:
        tmp_dir = Path(tmp)
        proc = subprocess.run(
            [
                "ffmpeg",
                "-y",
                "-v",
                "error",
                "-i",
                str(video_path),
                "-vf",
                "fps=2,scale=160:90",
                str(tmp_dir / "m_%04d.png"),
            ],
            capture_output=True,
            text=True,
            check=False,
        )
        if proc.returncode != 0:
            return round(duration_s * 0.75, 2)

        frames = sorted(tmp_dir.glob("m_*.png"))
        if len(frames) < 4:
            return round(duration_s * 0.75, 2)

        best_idx = len(frames) // 2
        best_diff = float("inf")
        # Evita o primeiro e último 15% do clipe para manter crossfade limpo
        lo = max(1, int(len(frames) * 0.2))
        hi = max(lo + 1, int(len(frames) * 0.85))
        for i in range(lo, hi):
            with Image.open(frames[i - 1]) as im_prev, Image.open(frames[i]) as im_cur:
                diff = ImageChops.difference(im_prev.convert("L"), im_cur.convert("L"))
                score = ImageStat.Stat(diff).mean[0]
                if score < best_diff:
                    best_diff = score
                    best_idx = i
        return round(best_idx * 0.5, 2)


def prepare_footage_for_beat(
    clip_path: Path,
    beat_duration_s: float,
    output_path: Path,
    *,
    secondary_clip_path: Optional[Path] = None,
    min_speed: float = 0.7,
    crossfade_s: float = 0.4,
    prefer_split_when_secondary: bool = False,
) -> FootagePrepResult:
    """Garante duração útil >= `beat_duration_s` sem nunca congelar o último frame.

    Ordem obrigatória:
      0) Se beat_duration_s <= clip_duration_s: recorte nativo 1.0x.
      1) Desacelera até `min_speed` (0.7x) no máximo.
      2) Loop com crossfade no ponto de menor movimento.
      3) Corta o beat em dois clipes do mesmo assunto (`secondary_clip_path`).
    """
    if not clip_path.exists():
        raise FileNotFoundError(f"Clipe de footage não encontrado: {clip_path}")
    if beat_duration_s <= 0:
        raise ValueError("beat_duration_s deve ser > 0")

    src_dur = probe_video_duration_s(clip_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    # Caso 0: clipe já cobre o beat inteiro
    if src_dur >= beat_duration_s - 0.05:
        proc = subprocess.run(
            [
                "ffmpeg", "-y", "-v", "error",
                "-i", str(clip_path),
                "-t", f"{beat_duration_s:.3f}",
                "-an", "-c:v", "libx264", "-preset", "fast", "-crf", "20", "-pix_fmt", "yuv420p",
                str(output_path),
            ],
            capture_output=True, text=True, check=False,
        )
        if proc.returncode != 0:
            raise RuntimeError(f"FFmpeg trim falhou: {proc.stderr[:300]}")
        return FootagePrepResult(
            output_path=str(output_path),
            strategy="trim_native",
            source_duration_s=round(src_dur, 3),
            beat_duration_s=round(beat_duration_s, 3),
            output_duration_s=round(probe_video_duration_s(output_path), 3),
            playback_speed=1.0,
        )

    # (1) Desacelera até 0.7x no máximo
    max_slowed_dur = src_dur / min_speed
    if max_slowed_dur >= beat_duration_s - 0.05:
        speed = max(min_speed, min(1.0, src_dur / beat_duration_s))
        pts_factor = 1.0 / speed
        proc = subprocess.run(
            [
                "ffmpeg", "-y", "-v", "error",
                "-i", str(clip_path),
                "-vf", f"setpts={pts_factor:.5f}*PTS",
                "-r", "30",
                "-t", f"{beat_duration_s:.3f}",
                "-an", "-c:v", "libx264", "-preset", "fast", "-crf", "20", "-pix_fmt", "yuv420p",
                str(output_path),
            ],
            capture_output=True, text=True, check=False,
        )
        if proc.returncode != 0:
            raise RuntimeError(f"FFmpeg slowdown falhou: {proc.stderr[:300]}")
        return FootagePrepResult(
            output_path=str(output_path),
            strategy="slowdown",
            source_duration_s=round(src_dur, 3),
            beat_duration_s=round(beat_duration_s, 3),
            output_duration_s=round(probe_video_duration_s(output_path), 3),
            playback_speed=round(speed, 3),
        )

    # (3) Se fornecido segundo clipe do mesmo assunto e preferido (ou clipe muito curto para loop suave)
    if secondary_clip_path is not None and secondary_clip_path.exists() and (prefer_split_when_secondary or src_dur * 2.0 < beat_duration_s):
        fade = min(crossfade_s, max(0.15, src_dur * 0.2))
        offset = max(0.2, src_dur - fade)
        proc = subprocess.run(
            [
                "ffmpeg", "-y", "-v", "error",
                "-i", str(clip_path),
                "-i", str(secondary_clip_path),
                "-filter_complex",
                (
                    f"[0:v]fps=30,scale=1920:1080:force_original_aspect_ratio=increase,crop=1920:1080,setsar=1[v0];"
                    f"[1:v]fps=30,scale=1920:1080:force_original_aspect_ratio=increase,crop=1920:1080,setsar=1[v1];"
                    f"[v0][v1]xfade=transition=fade:duration={fade:.3f}:offset={offset:.3f}[vout]"
                ),
                "-map", "[vout]",
                "-t", f"{beat_duration_s:.3f}",
                "-an", "-c:v", "libx264", "-preset", "fast", "-crf", "20", "-pix_fmt", "yuv420p",
                str(output_path),
            ],
            capture_output=True, text=True, check=False,
        )
        if proc.returncode == 0:
            out_dur = probe_video_duration_s(output_path)
            if out_dur >= beat_duration_s - 0.15:
                return FootagePrepResult(
                    output_path=str(output_path),
                    strategy="split_two_clips",
                    source_duration_s=round(src_dur, 3),
                    beat_duration_s=round(beat_duration_s, 3),
                    output_duration_s=round(out_dur, 3),
                    playback_speed=1.0,
                    secondary_clip_used=str(secondary_clip_path),
                )

    # (2) Loop com crossfade no ponto de menor movimento
    seam_s = find_lowest_motion_timestamp_s(clip_path, src_dur)
    fade = min(crossfade_s, max(0.15, seam_s * 0.25))
    seg_len = max(fade + 0.5, seam_s)
    step = max(0.3, seg_len - fade)
    repeats = max(2, int((beat_duration_s / step) + 2))

    # Monta cadeia de xfades com `repeats` cópias aparadas no ponto de menor movimento
    inputs: list[str] = []
    for _ in range(repeats):
        inputs.extend(["-i", str(clip_path)])

    filter_parts: list[str] = []
    for i in range(repeats):
        filter_parts.append(f"[{i}:v]trim=0:{seg_len:.3f},setpts=PTS-STARTPTS,fps=30,setsar=1[v{i}]")

    cur_label = "[v0]"
    cur_dur = seg_len
    for i in range(1, repeats):
        out_label = f"[xf{i}]"
        offset = max(0.1, cur_dur - fade)
        filter_parts.append(
            f"{cur_label}[v{i}]xfade=transition=fade:duration={fade:.3f}:offset={offset:.3f}{out_label}"
        )
        cur_label = out_label
        cur_dur = offset + seg_len

    proc = subprocess.run(
        [
            "ffmpeg", "-y", "-v", "error",
            *inputs,
            "-filter_complex", ";".join(filter_parts),
            "-map", cur_label,
            "-t", f"{beat_duration_s:.3f}",
            "-an", "-c:v", "libx264", "-preset", "fast", "-crf", "20", "-pix_fmt", "yuv420p",
            str(output_path),
        ],
        capture_output=True, text=True, check=False,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"FFmpeg crossfade_loop falhou: {proc.stderr[:300]}")

    return FootagePrepResult(
        output_path=str(output_path),
        strategy="crossfade_loop",
        source_duration_s=round(src_dur, 3),
        beat_duration_s=round(beat_duration_s, 3),
        output_duration_s=round(probe_video_duration_s(output_path), 3),
        playback_speed=1.0,
        loop_seam_s=seam_s,
    )
