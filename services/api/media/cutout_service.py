"""Serviço de recorte PNG (BiRefNet / rembg) — ZERO fallback de quadrado vermelho em produção."""

from __future__ import annotations

from pathlib import Path
from typing import Optional

from PIL import Image


class CutoutError(RuntimeError):
    """Erro quando não há imagem real de entrada para recorte."""


class CutoutService:
    """Remove fundo de fotos reais licenciadas para `colagem_2_5d` via BiRefNet (MIT) ou rembg (MIT).

    REGRA-MÃE: nunca gera quadrado vermelho ou placeholder quando falta imagem de entrada.
    """

    def __init__(self, *, allow_pillow_alpha_fallback: bool = True) -> None:
        self.allow_pillow_alpha_fallback = allow_pillow_alpha_fallback

    def _remove_with_birefnet(self, input_path: Path, output_path: Path) -> bool:
        """Tenta recorte de alta resolução via BiRefNet (extra `vision`)."""
        try:
            import torch  # type: ignore[import-not-found]
            from torchvision import transforms  # type: ignore[import-not-found]
            from transformers import AutoModelForImageSegmentation  # type: ignore[import-not-found]
        except ImportError:
            return False

        dev = "cuda" if torch.cuda.is_available() else "cpu"
        model = AutoModelForImageSegmentation.from_pretrained(
            "ZhengPeng7/BiRefNet", trust_remote_code=True
        ).to(dev).eval()
        transform = transforms.Compose(
            [
                transforms.Resize((1024, 1024)),
                transforms.ToTensor(),
                transforms.Normalize([0.485, 0.456, 0.406], [0.229, 0.224, 0.225]),
            ]
        )
        with Image.open(input_path) as img:
            rgb = img.convert("RGB")
            orig_size = rgb.size
            inp = transform(rgb).unsqueeze(0).to(dev)
            with torch.no_grad():
                preds = model(inp)[-1].sigmoid().cpu()
            mask = transforms.ToPILImage()(preds[0].squeeze()).resize(orig_size)
            rgba = rgb.convert("RGBA")
            rgba.putalpha(mask)
            rgba.save(output_path, format="PNG")
        return True

    def remove_background(
        self,
        *,
        input_path: Optional[Path],
        output_path: Path,
        label: str = "",
    ) -> Path:
        if input_path is None or not input_path.exists():
            raise CutoutError(
                f"Beat '{label or 'desconhecido'}' (colagem_2_5d) reprovado: "
                f"foto real de entrada ausente ('{input_path}'). Placeholder proibido."
            )

        output_path.parent.mkdir(parents=True, exist_ok=True)

        # 1. BiRefNet (alta resolução, MIT)
        try:
            if self._remove_with_birefnet(input_path, output_path):
                return output_path
        except Exception:
            pass

        # 2. rembg (MIT) — limita lado máximo a 1920px (resolução 1080p) para evitar lentidão em fotos 8K na CPU
        try:
            import io
            from rembg import new_session, remove  # type: ignore[import-not-found]

            with Image.open(input_path) as src_im:
                rgb = src_im.convert("RGB")
                rgb.thumbnail((1920, 1920), Image.Resampling.LANCZOS)
                buf = io.BytesIO()
                rgb.save(buf, format="PNG")
                raw_bytes = buf.getvalue()

            session = new_session("u2net")
            output_path.write_bytes(remove(raw_bytes, session=session))
            return output_path
        except ImportError:
            if not self.allow_pillow_alpha_fallback:
                raise CutoutError(
                    "Nem BiRefNet nem rembg instalados para recorte de alta resolução."
                )

        # 3. Fallback limpo apenas sobre foto real existente (nunca desenha quadrado!)
        with Image.open(input_path) as img:
            rgba = img.convert("RGBA")
            pixels = rgba.load()
            w, h = rgba.size
            if pixels is not None:
                for y in range(h):
                    for x in range(w):
                        r, g, b, _ = pixels[x, y]
                        if r > 242 and g > 242 and b > 242:
                            pixels[x, y] = (r, g, b, 0)
            rgba.save(output_path, format="PNG")
            return output_path
