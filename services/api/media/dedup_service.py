"""Detecção global de assets duplicados ou quase-duplicados entre beats (imagededup / dHash)."""

from __future__ import annotations

import subprocess
import tempfile
from pathlib import Path
from typing import Optional

from PIL import Image, ImageStat
from pydantic import BaseModel, ConfigDict, Field


class RenderFrameDuplicate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    timestamp_a_s: float
    timestamp_b_s: float
    hamming_distance: int


class FrozenFrameSegment(BaseModel):
    model_config = ConfigDict(extra="forbid")

    start_s: float
    end_s: float
    duration_s: float


class RenderFreezeReport(BaseModel):
    """Auditoria de frames congelados (>0.5s) via imagededup entre frames vizinhos do render final."""

    model_config = ConfigDict(extra="forbid")

    video_path: str
    frames_audited: int
    black_frames_skipped: int
    max_allowed_freeze_s: float
    passed: bool
    frozen_segments: list[FrozenFrameSegment] = Field(default_factory=list)


class RenderRepetitionReport(BaseModel):
    """Auditoria de telas quase idênticas no MP4 final renderizado via imagededup (PHash)."""

    model_config = ConfigDict(extra="forbid")

    video_path: str
    frames_audited: int
    black_frames_skipped: int
    passed: bool
    duplicates: list[RenderFrameDuplicate] = Field(default_factory=list)


def compute_perceptual_hash(image_path: Path) -> str:
    """Calcula hash perceptual (imagededup PHash se instalado; fallback dHash 64-bit via Pillow)."""
    try:
        from imagededup.methods import PHash  # type: ignore[import-not-found]

        phasher = PHash()
        encoding = phasher.encode_image(image_file=str(image_path))
        if encoding:
            return str(encoding).lower()
    except ImportError:
        pass

    with Image.open(image_path) as img:
        # dHash combinado: 32 bits horizontais (8x4) + 32 bits verticais (4x8) = 64 bits
        gray_h = img.convert("L").resize((9, 4), Image.Resampling.LANCZOS)
        px_h = list(gray_h.tobytes())
        bits = 0
        for row in range(4):
            off = row * 9
            for col in range(8):
                bits = (bits << 1) | (1 if px_h[off + col] > px_h[off + col + 1] else 0)

        gray_v = img.convert("L").resize((4, 9), Image.Resampling.LANCZOS)
        px_v = list(gray_v.tobytes())
        for row in range(8):
            off = row * 4
            next_off = (row + 1) * 4
            for col in range(4):
                bits = (bits << 1) | (1 if px_v[off + col] > px_v[next_off + col] else 0)
        return f"{bits:016x}"


def hamming_distance_hex(hash_a: str, hash_b: str) -> int:
    if len(hash_a) != len(hash_b):
        return 64
    return (int(hash_a, 16) ^ int(hash_b, 16)).bit_count()


class DedupService:
    """Detecta duplicatas exatas e quase-duplicatas entre QUAISQUER dois beats do roteiro."""

    def __init__(self, *, max_hamming_distance: int = 6) -> None:
        self.max_hamming_distance = max_hamming_distance

    def find_duplicates(
        self, beat_images: dict[str, Path]
    ) -> tuple[dict[str, str], list[tuple[str, str, int]]]:
        """Retorna `(hashes_por_beat, lista_de_duplicatas[(beat_a, beat_b, dist)])`."""
        hashes: dict[str, str] = {}
        duplicates: list[tuple[str, str, int]] = []

        for beat_id, path in beat_images.items():
            if not path.exists():
                continue
            h = compute_perceptual_hash(path)
            for prev_beat_id, prev_hash in hashes.items():
                dist = hamming_distance_hex(h, prev_hash)
                if dist <= self.max_hamming_distance:
                    duplicates.append((prev_beat_id, beat_id, dist))
            hashes[beat_id] = h

        return hashes, duplicates


def _is_black_frame(image_path: Path, *, luma_threshold: float = 12.0) -> bool:
    with Image.open(image_path) as img:
        mean_luma = ImageStat.Stat(img.convert("L")).mean[0]
        return mean_luma < luma_threshold


def audit_rendered_video_repetition(
    video_path: Path,
    *,
    sample_interval_s: float = 4.0,
    min_separation_s: float = 8.0,
    max_hamming_distance: int = 4,
) -> RenderRepetitionReport:
    """Audita os frames finais do MP4 renderizado via imagededup (PHash).
    Ignora telas pretas (Black Beat) e reprova pares de frames quase idênticos
    separados por >= `min_separation_s` segundos, retornando os timestamps exatos."""
    if not video_path.exists():
        raise FileNotFoundError(f"Vídeo renderizado não encontrado: {video_path}")

    with tempfile.TemporaryDirectory(prefix="tiplabs_render_dedup_") as tmp:
        tmp_dir = Path(tmp)
        fps_expr = f"fps=1/{max(0.5, sample_interval_s):.3f}"
        proc = subprocess.run(
            [
                "ffmpeg",
                "-y",
                "-v",
                "error",
                "-i",
                str(video_path),
                "-vf",
                f"{fps_expr},scale=320:180",
                str(tmp_dir / "f_%05d.png"),
            ],
            capture_output=True,
            text=True,
            check=False,
        )
        if proc.returncode != 0:
            raise RuntimeError(f"FFmpeg falhou ao extrair frames de '{video_path}': {proc.stderr[:300]}")

        frame_files = sorted(tmp_dir.glob("f_*.png"))
        hashes: list[tuple[float, str]] = []
        duplicates: list[RenderFrameDuplicate] = []
        black_skipped = 0

        for idx, fpath in enumerate(frame_files):
            ts_s = round(idx * sample_interval_s, 1)
            if _is_black_frame(fpath):
                black_skipped += 1
                continue
            h = compute_perceptual_hash(fpath)
            for prev_ts, prev_h in hashes:
                if (ts_s - prev_ts) < min_separation_s:
                    continue
                dist = hamming_distance_hex(h, prev_h)
                if dist <= max_hamming_distance:
                    duplicates.append(
                        RenderFrameDuplicate(
                            timestamp_a_s=prev_ts,
                            timestamp_b_s=ts_s,
                            hamming_distance=dist,
                        )
                    )
                    break
            hashes.append((ts_s, h))

        return RenderRepetitionReport(
            video_path=str(video_path),
            frames_audited=len(hashes),
            black_frames_skipped=black_skipped,
            passed=len(duplicates) == 0,
            duplicates=duplicates,
        )


def audit_rendered_video_freezes(
    video_path: Path,
    *,
    sample_interval_s: float = 0.25,
    max_freeze_s: float = 0.5,
    max_hamming_distance: int = 1,
) -> RenderFreezeReport:
    """Detecta frames congelados por mais de `max_freeze_s` (padrão 0.5s) usando imagededup (PHash)
    entre frames VIZINHOS do render final. Ignora telas pretas (Black Beat) e reporta timestamps exatos."""
    if not video_path.exists():
        raise FileNotFoundError(f"Vídeo renderizado não encontrado: {video_path}")

    with tempfile.TemporaryDirectory(prefix="tiplabs_freeze_audit_") as tmp:
        tmp_dir = Path(tmp)
        fps_val = 1.0 / max(0.05, sample_interval_s)
        proc = subprocess.run(
            [
                "ffmpeg",
                "-y",
                "-v",
                "error",
                "-i",
                str(video_path),
                "-vf",
                f"fps={fps_val:.3f},scale=320:180",
                str(tmp_dir / "z_%06d.png"),
            ],
            capture_output=True,
            text=True,
            check=False,
        )
        if proc.returncode != 0:
            raise RuntimeError(f"FFmpeg falhou ao extrair frames para auditoria de freeze: {proc.stderr[:300]}")

        frame_files = sorted(tmp_dir.glob("z_*.png"))
        frozen_segments: list[FrozenFrameSegment] = []
        black_skipped = 0
        audited = 0

        prev_hash: Optional[str] = None
        run_start_s: Optional[float] = None
        prev_ts_s: float = 0.0

        def _flush_run(end_ts: float) -> None:
            nonlocal run_start_s
            if run_start_s is not None:
                dur = round(end_ts - run_start_s, 2)
                if dur > max_freeze_s:
                    frozen_segments.append(
                        FrozenFrameSegment(
                            start_s=round(run_start_s, 2),
                            end_s=round(end_ts, 2),
                            duration_s=dur,
                        )
                    )
                run_start_s = None

        for idx, fpath in enumerate(frame_files):
            ts_s = round(idx * sample_interval_s, 3)
            if _is_black_frame(fpath):
                black_skipped += 1
                _flush_run(prev_ts_s)
                prev_hash = None
                continue

            cur_hash = compute_perceptual_hash(fpath)
            audited += 1
            if prev_hash is not None and hamming_distance_hex(prev_hash, cur_hash) <= max_hamming_distance:
                if run_start_s is None:
                    run_start_s = prev_ts_s
            else:
                _flush_run(prev_ts_s)
            prev_hash = cur_hash
            prev_ts_s = ts_s

        _flush_run(prev_ts_s)

        return RenderFreezeReport(
            video_path=str(video_path),
            frames_audited=audited,
            black_frames_skipped=black_skipped,
            max_allowed_freeze_s=max_freeze_s,
            passed=len(frozen_segments) == 0,
            frozen_segments=frozen_segments,
        )
