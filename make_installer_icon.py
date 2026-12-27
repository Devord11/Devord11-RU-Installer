# -*- coding: utf-8 -*-
"""Генерация иконки установщика assets/installer.ico и installer.png."""
from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

BASE = Path(__file__).resolve().parent
ASSETS = BASE / "assets"
ASSETS.mkdir(exist_ok=True)
SIZE = 256
SS = 4
W = SIZE * SS


def lerp(a, b, t):
    return tuple(int(round(a[i] + (b[i] - a[i]) * t)) for i in range(3))


def vertical_gradient(size, top, bottom):
    img = Image.new("RGB", (size, size))
    px = img.load()
    for y in range(size):
        color = lerp(top, bottom, y / max(1, size - 1))
        for x in range(size):
            px[x, y] = color
    return img


def load_font(size):
    for name in ("segoeuib.ttf", "arialbd.ttf"):
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            continue
    return ImageFont.load_default()


def build():
    bg = Image.new("RGBA", (W, W), (0, 0, 0, 0))
    grad = vertical_gradient(W, (64, 145, 255), (82, 74, 230)).convert("RGBA")
    mask = Image.new("L", (W, W), 0)
    md = ImageDraw.Draw(mask)
    margin = int(W * 0.045)
    radius = int(W * 0.23)
    md.rounded_rectangle((margin, margin, W - margin, W - margin), radius=radius, fill=255)
    bg.paste(grad, (0, 0), mask)

    gloss = Image.new("RGBA", (W, W), (0, 0, 0, 0))
    gd = ImageDraw.Draw(gloss)
    gd.ellipse((-int(W * 0.25), -int(W * 0.62), int(W * 1.25), int(W * 0.42)), fill=(255, 255, 255, 46))
    gloss = gloss.filter(ImageFilter.GaussianBlur(int(W * 0.02)))
    bg = Image.alpha_composite(bg, Image.composite(gloss, Image.new("RGBA", (W, W), (0, 0, 0, 0)), mask))
    draw = ImageDraw.Draw(bg)

    white = (255, 255, 255, 255)
    # Стрелка вниз
    shaft_w = int(W * 0.135)
    cx = W // 2
    shaft_top = int(W * 0.18)
    shaft_bottom = int(W * 0.52)
    draw.rounded_rectangle(
        (cx - shaft_w // 2, shaft_top, cx + shaft_w // 2, shaft_bottom),
        radius=shaft_w // 2,
        fill=white,
    )
    head_w = int(W * 0.34)
    head_top = int(W * 0.45)
    head_tip = int(W * 0.68)
    draw.polygon(
        [
            (cx - head_w // 2, head_top),
            (cx + head_w // 2, head_top),
            (cx, head_tip),
        ],
        fill=white,
    )
    # Лоток
    line_w = int(W * 0.075)
    tray_y = int(W * 0.80)
    tray_x1 = int(W * 0.20)
    tray_x2 = int(W * 0.80)
    draw.line(
        [(tray_x1, int(W * 0.66)), (tray_x1, tray_y), (tray_x2, tray_y), (tray_x2, int(W * 0.66))],
        fill=white,
        width=line_w,
        joint="curve",
    )
    for px0, py0 in ((tray_x1, int(W * 0.66)), (tray_x2, int(W * 0.66))):
        r = line_w // 2
        draw.ellipse((px0 - r, py0 - r, px0 + r, py0 + r), fill=white)
    for px0 in (tray_x1, tray_x2):
        r = line_w // 2
        draw.ellipse((px0 - r, tray_y - r, px0 + r, tray_y + r), fill=white)

    # Бейдж RU в левом верхнем углу
    badge_w, badge_h = int(W * 0.29), int(W * 0.18)
    bx1, by1 = int(W * 0.12), int(W * 0.12)
    draw.rounded_rectangle((bx1, by1, bx1 + badge_w, by1 + badge_h), radius=int(W * 0.045), fill=(47, 208, 166, 255))
    font_ru = load_font(int(W * 0.115))
    tb = draw.textbbox((0, 0), "RU", font=font_ru)
    tx = bx1 + (badge_w - (tb[2] - tb[0])) / 2 - tb[0]
    ty = by1 + (badge_h - (tb[3] - tb[1])) / 2 - tb[1] - int(W * 0.004)
    draw.text((tx, ty), "RU", font=font_ru, fill=(8, 42, 34, 255))

    border = Image.new("RGBA", (W, W), (0, 0, 0, 0))
    bd = ImageDraw.Draw(border)
    bd.rounded_rectangle(
        (margin, margin, W - margin, W - margin),
        radius=radius,
        outline=(255, 255, 255, 46),
        width=int(W * 0.009),
    )
    bg = Image.alpha_composite(bg, border)

    final = bg.resize((SIZE, SIZE), Image.Resampling.LANCZOS)
    final.save(ASSETS / "installer.png")
    final.save(
        ASSETS / "installer.ico",
        sizes=[(256, 256), (128, 128), (64, 64), (48, 48), (32, 32), (24, 24), (16, 16)],
    )
    preview = Image.new("RGBA", (SIZE + 24 + 48 + 12 + 32 + 24, SIZE + 24), (16, 19, 27, 255))
    preview.paste(final, (12, 12), final)
    small = final.resize((48, 48), Image.Resampling.LANCZOS)
    preview.paste(small, (SIZE + 24, 24), small)
    tiny = final.resize((32, 32), Image.Resampling.LANCZOS)
    preview.paste(tiny, (SIZE + 24 + 48 + 12, 32), tiny)
    preview.save(ASSETS / "installer_preview.png")
    print("OK", ASSETS / "installer.ico")


if __name__ == "__main__":
    build()
