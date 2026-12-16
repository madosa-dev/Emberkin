#!/usr/bin/env python3
"""Draws the pictures of the Windows setup program and the Linux AppImage from the campfire icon.

  packaging/windows/wizard-<size>.bmp   the tall picture on the setup's first and last page (night sky, campfire,
                                        "Emberkin"), in the sizes Inno Setup picks from by screen scaling
  packaging/windows/small-<size>.bmp    the campfire in the corner of the other pages
  packaging/windows/emberkin.ico        the setup's own icon (16 to 256 px)
  packaging/linux/emberkin.png          the AppImage's icon (256 px)

Needs Pillow and rsvg-convert; the lettering is URW Bookman Demi (the launcher's typeface).

  python3 tools/make_setup_images.py --fonts <EternityCore>/contrib/eternity-admin/fonts
"""

import argparse
import io
import os
import random
import subprocess

from PIL import Image, ImageDraw, ImageFilter, ImageFont

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ICON_SVG = os.path.join(HERE, "docs", "images", "emberkin-icon.svg")
NIGHT, DUSK = (20, 24, 38), (33, 39, 57)
BONE, ASH, EMBER = (236, 227, 208), (149, 143, 132), (238, 133, 48)
# Inno Setup's sizes for 100 %, 150 % and 200 % screen scaling
WIZARD = [(164, 314), (246, 459), (328, 604)]
SMALL = [(55, 55), (83, 80), (110, 106)]


def icon(px, own_glow=False):
    """The campfire; without the icon's own glow, which its square would cut off (the pictures draw a softer one)."""
    with open(ICON_SVG, encoding="utf-8") as f:
        svg = f.read()
    if not own_glow:
        svg = svg.replace('fill="url(#iGlow)"', 'fill="none"')
    png = subprocess.run(["rsvg-convert", "-w", str(px), "-h", str(px)], input=svg.encode(), check=True,
                         capture_output=True).stdout
    return Image.open(io.BytesIO(png)).convert("RGBA")


def sky(w, h, seed):
    """The launcher's night: dusk at the top, night below, a few stars, an ember glow where the fire sits."""
    img = Image.new("RGB", (w, h))
    px = img.load()
    for y in range(h):
        t = y / max(1, h - 1)
        row = tuple(round(DUSK[i] + (NIGHT[i] - DUSK[i]) * t) for i in range(3))
        for x in range(w):
            px[x, y] = row
    draw = ImageDraw.Draw(img)
    rnd = random.Random(seed)
    for _ in range(26):
        x, y = rnd.uniform(0, w), rnd.uniform(0, h * 0.5)
        r = rnd.choice([0.5, 0.6, 0.7, 0.9]) * w / 164
        a = rnd.uniform(0.2, 0.75)
        c = tuple(round(NIGHT[i] + (BONE[i] - NIGHT[i]) * a) for i in range(3))
        draw.ellipse([x - r, y - r, x + r, y + r], fill=c)
    return img


def glow(img, cx, cy, r, strength=0.35):
    layer = Image.new("L", img.size, 0)
    ImageDraw.Draw(layer).ellipse([cx - r, cy - r, cx + r, cy + r], fill=round(255 * strength))
    layer = layer.filter(ImageFilter.GaussianBlur(r * 0.45))
    return Image.composite(Image.new("RGB", img.size, EMBER), img, layer)


def wizard(w, h, font_path):
    img = sky(w, h, seed=w)
    s = w / 164
    size = round(112 * s)
    cx, cy = w // 2, round(h * 0.60)
    img = glow(img, cx, cy + size * 0.2, size * 0.7, 0.3)
    fire = icon(size)
    img.paste(fire, (cx - size // 2, cy - size // 2), fire)
    draw = ImageDraw.Draw(img)
    font = ImageFont.truetype(font_path, round(25 * s))
    text = "Emberkin"
    box = draw.textbbox((0, 0), text, font=font)
    draw.text(((w - (box[2] - box[0])) / 2 - box[0], cy + size * 0.55), text, font=font, fill=BONE)
    sub = ImageFont.truetype(font_path.replace("Demi", "LightItalic"), round(11 * s))
    line = "Solo durch die alte Welt"
    box = draw.textbbox((0, 0), line, font=sub)
    draw.text(((w - (box[2] - box[0])) / 2 - box[0], cy + size * 0.55 + 33 * s), line, font=sub, fill=ASH)
    return img


def small(w, h):
    """On the white page header of the setup's inner pages."""
    img = Image.new("RGB", (w, h), (255, 255, 255))
    size = min(w, h)
    fire = icon(size)
    img.paste(fire, ((w - size) // 2, (h - size) // 2), fire)
    return img


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--fonts", required=True, help="folder with URWBookman-Demi.otf and URWBookman-LightItalic.otf")
    args = ap.parse_args()
    win = os.path.join(HERE, "packaging", "windows")
    lin = os.path.join(HERE, "packaging", "linux")
    os.makedirs(win, exist_ok=True)
    os.makedirs(lin, exist_ok=True)
    font = os.path.join(args.fonts, "URWBookman-Demi.otf")
    for w, h in WIZARD:
        wizard(w, h, font).save(os.path.join(win, f"wizard-{w}x{h}.bmp"))
    for w, h in SMALL:
        small(w, h).save(os.path.join(win, f"small-{w}x{h}.bmp"))
    big = icon(256)
    big.save(os.path.join(win, "emberkin.ico"), sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
    big.save(os.path.join(lin, "emberkin.png"))
    print("packaging/windows: wizard and small pictures, emberkin.ico; packaging/linux/emberkin.png")


if __name__ == "__main__":
    main()
