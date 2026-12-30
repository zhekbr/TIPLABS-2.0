"""Detecção global de assets duplicados ou quase-duplicados entre beats (imagededup / dHash)."""

from __future__ import annotations

from pathlib import Path
from typing import Optional

from PIL import Image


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
