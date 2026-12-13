#!/usr/bin/env python3
"""Render the shared README and documentation cover for marketplace sellers.

Run python3 scripts/make_social_preview.py with Pillow and matplotlib.
Install DIN Condensed Bold and PT Sans Narrow Bold for the original typography.
"""
from __future__ import annotations

from pathlib import Path

from matplotlib.font_manager import FontProperties, findfont
from PIL import Image, ImageDraw, ImageFont
from PIL.PngImagePlugin import PngInfo

ROOT = Path(__file__).resolve().parents[1]
ASSETS = ROOT / "assets"
PAPER = "#FFFBF3"
INK = "#1B101D"
LIME = "#DAFA15"
LEFT, RIGHT = 42, 528
HEADLINE = ("Управляйте", "маркетплейсами", "через ИИ")
MARKETS = ("Wildberries · Ozon", "Яндекс Маркет · Авито")
PROMPTS = ("Сравни продажи", "Обнови цены и остатки", "Ответь на отзывы")


def font(size: int, *, display: bool = False) -> ImageFont.FreeTypeFont:
    try:
        if display:
            return ImageFont.truetype("DIN Condensed Bold.ttf", size)
        return ImageFont.truetype("PTSans.ttc", size, index=2)
    except OSError:
        families = ["PT Sans Narrow", "DejaVu Sans"]
        if display:
            families.insert(0, "DIN Condensed")
        props = FontProperties(family=families, weight="bold")
        return ImageFont.truetype(findfont(props), size)


def fit(face: ImageFont.FreeTypeFont, labels, limit: float) -> ImageFont.FreeTypeFont:
    width = max(face.getlength(text) for text in labels)
    if width > limit:
        return face.font_variant(size=int(face.size * limit / width))
    return face


def draw_headline(cover: Image.Image) -> None:
    # Angle only the lettering, in the direction of the courier's backpack.
    layer = Image.new("RGBA", (600, 320))
    draw = ImageDraw.Draw(layer)
    rows = [(117, 90, PAPER), (196, 84, PAPER), (273, 94, LIME)]
    for line, (baseline, size, color) in zip(HEADLINE, rows):
        label = line.upper()
        face = fit(font(size, display=True), [label], 500)
        draw.text((LEFT, baseline + 4), label, font=face, fill=INK, anchor="ls", stroke_width=2)
        draw.text((LEFT, baseline), label, font=face, fill=color, anchor="ls", stroke_width=1)
    title = layer.transform(layer.size, Image.Transform.AFFINE,
                            (1, 0.12, -33, 0.05, 1, -2), Image.Resampling.BICUBIC)
    cover.paste(title, (0, 0), title)


def render() -> Image.Image:
    with Image.open(ASSETS / "ai-couriers-wide.jpg") as art:
        cover = art.convert("RGB")

    draw_headline(cover)
    draw = ImageDraw.Draw(cover)
    names = fit(font(58), MARKETS, RIGHT - LEFT)
    for row, line in enumerate(MARKETS):
        draw.text((LEFT, 343 + row * 58), line, fill=PAPER, font=names, anchor="ls")

    message = fit(font(56), PROMPTS, RIGHT - LEFT)
    for row, prompt in enumerate(PROMPTS):
        verb, rest = prompt.split(" ", 1)
        y = 482 + row * 60
        draw.text((LEFT, y), verb, fill=LIME, font=message, anchor="ls")
        x = LEFT + message.getlength(verb + " ")
        draw.text((x, y), rest, fill=PAPER, font=message, anchor="ls",
                  stroke_width=2, stroke_fill=INK)
    return cover


def main() -> None:
    metadata = PngInfo()
    title = " ".join(HEADLINE)
    metadata.add_itxt("Title", title)
    metadata.add_itxt("Description", f"{title}. {' · '.join(MARKETS)}. {'. '.join(PROMPTS)}.")
    path = ASSETS / "social-preview.png"
    render().save(path, pnginfo=metadata, optimize=True)
    docs = ROOT / "docs" / "assets" / path.name
    docs.write_bytes(path.read_bytes())
    print(f"{title} · {path} · {docs}")


if __name__ == "__main__":
    main()
