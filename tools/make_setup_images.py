#!/usr/bin/env python3
"""Draws the pictures of the Windows setup program and the Linux AppImage from the launcher's logo and camp picture.

  packaging/windows/wizard-<size>.bmp   the tall picture on the setup's first and last page (the camp by the
                                        lake with the logo), in the sizes Inno Setup picks from by screen scaling
  packaging/windows/small-<size>.bmp    the ember mark in the corner of the other pages
  packaging/windows/emberkin.ico        the setup's own icon (16 to 256 px)
  packaging/linux/emberkin.png          the AppImage's icon (256 px)

Needs Pillow and rsvg-convert. The logo comes from docs/images (tools/make_logo.py).

  python3 tools/make_setup_images.py --core <EternityCore>
"""

import argparse
import io
import os
import subprocess

from PIL import Image

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ICON_SVG = os.path.join(HERE, "docs", "images", "emberkin-icon.svg")
NAME_SVG = os.path.join(HERE, "docs", "images", "emberkin-name.svg")
NIGHT = (7, 13, 28)
# Inno Setup's sizes for 100 %, 150 % and 200 % screen scaling
WIZARD = [(164, 314), (246, 459), (328, 604)]
SMALL = [(55, 55), (83, 80), (110, 106)]


def render(path, width, own_glow=False):
    """An SVG as a picture; the mark without its own glow, which a square would cut off."""
    with open(path, encoding="utf-8") as f:
        svg = f.read()
    if not own_glow:
        svg = svg.replace('fill="url(#ek-heat)"', 'fill="none"')
    png = subprocess.run(["rsvg-convert", "-a", "-w", str(width)], input=svg.encode(), check=True,
                         capture_output=True).stdout
    return Image.open(io.BytesIO(png)).convert("RGBA")


def wizard(w, h, core):
    """The launcher's camp by the lake, a tall cut around castle and fire, mark and wordmark above it."""
    camp = Image.open(os.path.join(core, "contrib", "eternity-admin", "camp", "valley.webp")).convert("RGB")
    cut = round(camp.height * w / h)
    left = round(camp.width * 0.69) - cut // 2
    img = camp.crop((left, 0, left + cut, camp.height)).resize((w, h), Image.LANCZOS)
    shade = Image.new("L", (1, h))
    shade.putdata([round(215 * max(0.0, 1 - y / (h * 0.62))) for y in range(h)])      # dark at the top, for the logo
    img = Image.composite(Image.new("RGB", (w, h), NIGHT), img, shade.resize((w, h)))
    size = round(w * 0.42)
    fire = render(ICON_SVG, size, own_glow=True)
    img.paste(fire, ((w - size) // 2, round(h * 0.05)), fire)
    name = render(NAME_SVG, round(w * 0.84))
    img.paste(name, ((w - name.width) // 2, round(h * 0.05) + size + round(h * 0.015)), name)
    return img


def small(w, h):
    """On the white page header of the setup's inner pages."""
    img = Image.new("RGB", (w, h), (255, 255, 255))
    size = min(w, h)
    fire = render(ICON_SVG, size)
    img.paste(fire, ((w - size) // 2, (h - size) // 2), fire)
    return img


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--core", required=True, help="the EternityCore checkout")
    args = ap.parse_args()
    win = os.path.join(HERE, "packaging", "windows")
    lin = os.path.join(HERE, "packaging", "linux")
    os.makedirs(win, exist_ok=True)
    os.makedirs(lin, exist_ok=True)
    for w, h in WIZARD:
        wizard(w, h, args.core).save(os.path.join(win, f"wizard-{w}x{h}.bmp"))
    for w, h in SMALL:
        small(w, h).save(os.path.join(win, f"small-{w}x{h}.bmp"))
    big = render(ICON_SVG, 256)
    big.save(os.path.join(win, "emberkin.ico"), sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
    big.save(os.path.join(lin, "emberkin.png"))
    print("packaging/windows: wizard and small pictures, emberkin.ico; packaging/linux/emberkin.png")


if __name__ == "__main__":
    main()
