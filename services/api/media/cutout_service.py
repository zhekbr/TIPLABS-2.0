"""Serviço de recorte PNG (fundo transparente) via rembg com fallback limpo para testes."""

from __future__ import annotations

from pathlib import Path
from typing import Optional

from PIL import Image


class CutoutService:
    """Remove fundo de imagens para beats `colagem_2_5d` usando `rembg` quando disponível."""

    def __init__(self, *, allow_fallback: bool = True) -> None:
        self.allow_fallback = allow_fallback

    def remove_background(
        self,
        *,
        input_path: Optional[Path],
        output_path: Path,
        label: str = "",
    ) -> Path:
        output_path.parent.mkdir(parents=True, exist_ok=True)

        if input_path is not None and input_path.exists():
            try:
                from rembg import remove  # type: ignore[import-not-found]

                raw = input_path.read_bytes()
                cut = remove(raw)
                output_path.write_bytes(cut)
                return output_path
            except ImportError:
                if not self.allow_fallback:
                    raise

            # Fallback limpo via Pillow: converte para RGBA removendo pixels quase brancos da borda
            with Image.open(input_path) as img:
                rgba = img.convert("RGBA")
                pixels = rgba.load()
                w, h = rgba.size
                if pixels is not None:
                    for y in range(h):
                        for x in range(w):
                            r, g, b, a = pixels[x, y]
                            if r > 240 and g > 240 and b > 240:
                                pixels[x, y] = (r, g, b, 0)
                rgba.save(output_path, format="PNG")
                return output_path

        if not self.allow_fallback:
            raise FileNotFoundError(f"Imagem de entrada para recorte não encontrada: '{input_path}'.")

        # Gera recorte placeholder RGBA transparente (útil em testes ou pré-visualização)
        canvas = Image.new("RGBA", (512, 512), (0, 0, 0, 0))
        box = Image.new("RGBA", (320, 320), (235, 64, 52, 255))
        canvas.paste(box, (96, 96), box)
        canvas.save(output_path, format="PNG")
        return output_path
