"""Gera a Thumbnail 1280x720 do vídeo completo dos óculos (US).

Requisitos: pessoa expressiva (BiRefNet), emoção clara, fundo claro, $280 vs $20, 1–2 palavras ('14X MARKUP').
"""

from __future__ import annotations

from pathlib import Path
from PIL import Image, ImageDraw, ImageFilter, ImageFont

REPO_ROOT = Path(__file__).resolve().parents[1]
WORK_DIR = REPO_ROOT / "output" / "oculos_us_completo"


def _load_font(size: int, bold: bool = True) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    candidates = [
        r"C:\Windows\Fonts\arialbd.ttf" if bold else r"C:\Windows\Fonts\arial.ttf",
        r"C:\Windows\Fonts\segoeuib.ttf" if bold else r"C:\Windows\Fonts\segoeui.ttf",
        r"C:\Windows\Fonts\impact.ttf",
    ]
    for p in candidates:
        if Path(p).exists():
            return ImageFont.truetype(p, size)
    return ImageFont.load_default()


def _paste_with_shadow(base: Image.Image, fg: Image.Image, xy: tuple[int, int], blur: int = 16) -> None:
    alpha = fg.split()[3]
    shadow = Image.new("RGBA", fg.size, (0, 0, 0, 115))
    shadow.putalpha(alpha.point(lambda a: int(a * 0.42)))
    shadow = shadow.filter(ImageFilter.GaussianBlur(blur))
    base.paste(shadow, (xy[0] + 10, xy[1] + 14), shadow)
    base.paste(fg, xy, fg)


def main() -> int:
    W, H = 1280, 720
    # Fundo claro de estúdio com grade editorial sutil
    canvas = Image.new("RGBA", (W, H), (244, 246, 250, 255))
    draw = ImageDraw.Draw(canvas)

    # Gradiente/vinheta suave nas bordas para destacar o centro claro
    for x in range(0, W, 40):
        draw.line([(x, 0), (x, H)], fill=(224, 229, 238, 255), width=1)
    for y in range(0, H, 40):
        draw.line([(0, y), (W, y)], fill=(224, 229, 238, 255), width=1)

    # Faixa vermelha vertical de acento à esquerda
    draw.rectangle([0, 0, 18, H], fill=(229, 57, 53, 255))

    # 1. Retrato BiRefNet da pessoa expressiva à direita
    portrait_p = WORK_DIR / "thumbnail_assets" / "portrait_birefnet.png"
    if portrait_p.exists():
        with Image.open(portrait_p).convert("RGBA") as p_im:
            target_h = 690
            scale = target_h / p_im.height
            p_im = p_im.resize((int(p_im.width * scale), target_h), Image.Resampling.LANCZOS)
            px = W - p_im.width + 20
            py = H - p_im.height
            _paste_with_shadow(canvas, p_im, (px, py), blur=18)

    # 2. Título de 2 palavras no topo-esquerdo: "14X MARKUP"
    f_huge = _load_font(86, bold=True)
    f_price = _load_font(62, bold=True)
    f_tag = _load_font(30, bold=True)

    # Pill vermelho "14X MARKUP" com folga lateral segura
    draw.rounded_rectangle([54, 42, 720, 162], radius=18, fill=(229, 57, 53, 255))
    draw.text((92, 54), "14X MARKUP", font=f_huge, fill=(255, 255, 255, 255))

    # 3. Prop 1 (Clubmaster $280) e Prop 2 (Zenni $20) recortados com BiRefNet
    prop1_p = REPO_ROOT / "output" / "piloto_oculos_us" / "media_v3_props" / "cutouts" / "5_v3_us2_us_3.png"
    prop2_p = REPO_ROOT / "output" / "piloto_oculos_us" / "media_v3_props" / "cutouts" / "2_v3_px1_px_2.png"

    if prop1_p.exists():
        with Image.open(prop1_p).convert("RGBA") as g1:
            g1.thumbnail((340, 210), Image.Resampling.LANCZOS)
            _paste_with_shadow(canvas, g1, (64, 240), blur=12)
        draw.rounded_rectangle([64, 456, 274, 540], radius=14, fill=(229, 57, 53, 255))
        draw.text((92, 464), "$280", font=f_price, fill=(255, 255, 255, 255))
        draw.text((70, 552), "WITH LENSES", font=f_tag, fill=(35, 40, 52, 255))

    # VS central
    draw.ellipse([386, 330, 464, 408], fill=(18, 22, 32, 255))
    draw.text((403, 349), "VS", font=_load_font(34, bold=True), fill=(255, 255, 255, 255))

    if prop2_p.exists():
        with Image.open(prop2_p).convert("RGBA") as g2:
            g2.thumbnail((330, 200), Image.Resampling.LANCZOS)
            _paste_with_shadow(canvas, g2, (482, 255), blur=12)
        draw.rounded_rectangle([518, 456, 700, 540], radius=14, fill=(245, 158, 11, 255))
        draw.text((552, 464), "$20", font=f_price, fill=(18, 20, 26, 255))
        draw.text((514, 552), "BASE FRAME", font=f_tag, fill=(35, 40, 52, 255))

    out_png = WORK_DIR / "thumbnail_oculos_us.png"
    canvas.convert("RGB").save(out_png, format="PNG")
    print(f"Thumbnail salva em: {out_png} ({out_png.stat().st_size // 1024} KB)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
