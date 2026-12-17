#!/usr/bin/env python3
"""Draws Emberkin's logo pictures for the README and the release page.

  docs/images/emberkin-banner.svg   the campfire and the wordmark on the night sky, animated (flames, sparks, the coal)
  docs/images/emberkin-icon.svg     the campfire alone, animated
  docs/images/emberkin-banner.png   the banner as a still, for the release notes
  docs/images/social-preview.png    1280x640 still for GitHub's social preview (Settings → Social preview)

The lettering is URW Bookman Demi and P052 Italic (the launcher's typefaces), drawn as outlines so the pictures
look the same everywhere without the fonts. Needs fontTools and rsvg-convert.

  python3 tools/make_logo.py --fonts <EternityCore>/contrib/eternity-admin/fonts
"""

import argparse
import os
import subprocess

from fontTools.pens.boundsPen import BoundsPen
from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.pens.transformPen import TransformPen
from fontTools.ttLib import TTFont

NIGHT, NIGHT2, DUSK = "#141826", "#191e2f", "#212739"
BONE, BONE_DIM, ASH = "#ece3d0", "#cfc5b2", "#958f84"
COAL, EMBER, SPARK = "#b5401e", "#ee8530", "#ffd27e"


class Face:
    def __init__(self, path):
        self.font = TTFont(path)
        self.glyphs = self.font.getGlyphSet()
        self.cmap = self.font.getBestCmap()
        self.upm = self.font["head"].unitsPerEm
        self.kern = self._kerning()

    def _kerning(self):
        """Pair kerning from GPOS (format 1 pairs and format 2 classes), enough for a wordmark."""
        pairs = {}
        if "GPOS" not in self.font:
            return pairs
        gpos = self.font["GPOS"].table
        for lookup in gpos.LookupList.Lookup:
            for sub in lookup.SubTable:
                if lookup.LookupType == 9:
                    sub = sub.ExtSubTable
                if getattr(sub, "LookupType", lookup.LookupType) != 2:
                    continue
                cov = sub.Coverage.glyphs
                if sub.Format == 1:
                    for first, ps in zip(cov, sub.PairSet):
                        for rec in ps.PairValueRecord:
                            v = rec.Value1.XAdvance if rec.Value1 and hasattr(rec.Value1, "XAdvance") else 0
                            pairs.setdefault((first, rec.SecondGlyph), v)
                elif sub.Format == 2:
                    c1, c2 = sub.ClassDef1.classDefs, sub.ClassDef2.classDefs
                    for first in cov:
                        row = sub.Class1Record[c1.get(first, 0)]
                        for second in self.glyphs.keys():
                            rec = row.Class2Record[c2.get(second, 0)]
                            v = rec.Value1.XAdvance if rec.Value1 and hasattr(rec.Value1, "XAdvance") else 0
                            if v:
                                pairs.setdefault((first, second), v)
        return pairs

    def layout(self, text, size, tracking=0.0):
        """[(glyph name, x in font units)], total advance in font units."""
        out, x, prev = [], 0, None
        for ch in text:
            name = self.cmap[ord(ch)]
            if prev:
                x += self.kern.get((prev, name), 0)
            out.append((name, x))
            x += self.glyphs[name].width + tracking * self.upm
            prev = name
        return out, x - tracking * self.upm

    def path(self, text, size, x0, baseline, tracking=0.0):
        s = size / self.upm
        laid, _ = self.layout(text, size, tracking)
        pen = SVGPathPen(self.glyphs, ntos=lambda v: f"{v:.1f}".rstrip("0").rstrip("."))
        for name, x in laid:
            self.glyphs[name].draw(TransformPen(pen, (s, 0, 0, -s, x0 + x * s, baseline)))
        return pen.getCommands()

    def width(self, text, size, tracking=0.0):
        return self.layout(text, size, tracking)[1] * size / self.upm

    def bounds(self, name):
        pen = BoundsPen(self.glyphs)
        self.glyphs[name].draw(pen)
        return pen.bounds


def campfire(uid, animated=True):
    """The launcher's campfire, in a 48x48 box."""
    return f'''
    <defs>
      <radialGradient id="{uid}Glow" cx="50%" cy="72%" r="50%"><stop offset="0" stop-color="{EMBER}" stop-opacity="0.55"/><stop offset="1" stop-color="{EMBER}" stop-opacity="0"/></radialGradient>
      <linearGradient id="{uid}Log" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#6b4630"/><stop offset="1" stop-color="#2e1d14"/></linearGradient>
    </defs>
    <circle class="glow" cx="24" cy="33" r="22" fill="url(#{uid}Glow)"/>
    <rect x="9" y="37" width="30" height="5" rx="2.5" fill="url(#{uid}Log)" transform="rotate(-14 24 39.5)"/>
    <rect x="9" y="37" width="30" height="5" rx="2.5" fill="url(#{uid}Log)" transform="rotate(14 24 39.5)"/>
    <path class="flame" d="M24 6c3 7 11 12 11 21a11 11 0 0 1-22 0c0-5 3-8 5-11 1 4 3 5 4 5-1-6 0-11 2-15z" fill="{COAL}"/>
    <path class="flame f2" d="M24 14c2 5 7 8 7 14a7 7 0 0 1-14 0c0-3 2-5 3-7 1 2 2 3 3 3-1-4 0-7 1-10z" fill="{EMBER}"/>
    <path class="flame f3" d="M24 22c1 3 4 5 4 8a4 4 0 0 1-8 0c0-2 1-3 2-4 0 1 1 2 1 2 0-2 0-4 1-6z" fill="{SPARK}"/>
    <circle class="spark s1" cx="21" cy="10" r="1" fill="{SPARK}"/>
    <circle class="spark s2" cx="27" cy="8" r="0.8" fill="#ffb25c"/>
    <circle class="spark s3" cx="24" cy="12" r="0.7" fill="{SPARK}"/>'''


STYLE = f'''
  <style>
    .flame {{ transform-box: fill-box; transform-origin: 50% 100%; animation: flicker 1.6s ease-in-out infinite; }}
    .flame.f2 {{ animation-duration: 1.15s; animation-delay: -0.4s; }}
    .flame.f3 {{ animation-duration: 0.9s; animation-delay: -0.2s; }}
    @keyframes flicker {{ 0%, 100% {{ transform: scale(1, 1) skewX(0); }} 30% {{ transform: scale(0.96, 1.07) skewX(-2deg); }} 60% {{ transform: scale(1.03, 0.95) skewX(2deg); }} }}
    .spark {{ opacity: 0; animation: rise 2.6s linear infinite; }}
    .s1 {{ --dx: -3px; animation-delay: -0.6s; }} .s2 {{ --dx: 3px; animation-delay: -1.9s; }} .s3 {{ --dx: 1px; animation-delay: -1.2s; animation-duration: 3.1s; }}
    @keyframes rise {{ 0% {{ transform: translate(0, 0); opacity: 0; }} 15% {{ opacity: 1; }} 100% {{ transform: translate(var(--dx, 2px), -16px); opacity: 0; }} }}
    .glow, .coal-glow {{ animation: breathe 3.2s ease-in-out infinite; }}
    @keyframes breathe {{ 50% {{ opacity: 0.7; }} }}
    @media (prefers-reduced-motion: reduce) {{ .flame, .spark, .glow, .coal-glow {{ animation: none; }} .spark {{ opacity: 0.6; }} }}
  </style>'''


def stars(w, h, n, keep_out=(), seed=7):
    """Faint stars in the upper part of the sky, the same every run, none in the keep_out boxes."""
    out, x = [], seed
    for i in range(n * 3):
        if len(out) == n:
            break
        x = (x * 1103515245 + 12345) % 2**31
        sx = x % w
        x = (x * 1103515245 + 12345) % 2**31
        sy = 10 + x % int(h * 0.55)
        r = 0.6 + (i % 3) * 0.35
        op = 0.25 + (i % 4) * 0.12
        if any(x0 <= sx <= x1 and y0 <= sy <= y1 for x0, y0, x1, y1 in keep_out):
            continue
        out.append(f'<circle cx="{sx}" cy="{sy}" r="{r:.2f}" fill="{BONE}" opacity="{op:.2f}"/>')
    return "\n    ".join(out)


def wordmark(display, size, x, baseline):
    """'Emberkın' with the coal as the dot of the ı: (svg, width)."""
    text = "Emberkın"
    d = display.path(text, size, x, baseline, tracking=0.004)
    w = display.width(text, size, tracking=0.004)
    s = size / display.upm
    laid, _ = display.layout(text, size, 0.004)
    name, gx = laid[6]
    xmin, _, xmax, ymax = display.bounds(name)
    dot_x = x + (gx + (xmin + xmax) / 2) * s
    r = size * 0.064
    dot_y = baseline - ymax * s - size * 0.05 - r      # where the dot of an i sits
    svg = f'''
    <defs>
      <radialGradient id="coal" cx="40%" cy="35%" r="65%"><stop offset="0" stop-color="{SPARK}"/><stop offset="0.55" stop-color="{EMBER}"/><stop offset="1" stop-color="{COAL}"/></radialGradient>
      <filter id="blur" x="-1" y="-1" width="3" height="3"><feGaussianBlur stdDeviation="{r * 0.9:.1f}"/></filter>
    </defs>
    <path d="{d}" fill="{BONE}"/>
    <circle class="coal-glow" cx="{dot_x:.1f}" cy="{dot_y:.1f}" r="{r * 1.5:.1f}" fill="{EMBER}" opacity="0.85" filter="url(#blur)"/>
    <circle cx="{dot_x:.1f}" cy="{dot_y:.1f}" r="{r:.1f}" fill="url(#coal)"/>'''
    return svg, w


def banner(display, text_face, w=960, h=300):
    icon_size = 168
    word_size = 104
    tag = "Solo in the old world – with companions who think for themselves."
    tag_size = 25
    _, word_w = wordmark(display, word_size, 0, 0)
    tag_w = text_face.width(tag, tag_size)
    block_w = icon_size + 34 + max(word_w, tag_w)
    x0 = (w - block_w) / 2
    tx = x0 + icon_size + 34
    word_svg, _ = wordmark(display, word_size, tx, 158)
    tag_d = text_face.path(tag, tag_size, tx + 4, 206)
    return f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" height="{h}" role="img" aria-label="Emberkin – Solo in the old world">
  <title>Emberkin – Solo in the old world, with companions who think for themselves</title>{STYLE}
  <defs>
    <linearGradient id="sky" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="{NIGHT}"/><stop offset="0.7" stop-color="{NIGHT2}"/><stop offset="1" stop-color="{DUSK}"/></linearGradient>
    <radialGradient id="warm" cx="{(x0 + icon_size / 2) / w:.3f}" cy="0.78" r="0.42"><stop offset="0" stop-color="{EMBER}" stop-opacity="0.16"/><stop offset="1" stop-color="{EMBER}" stop-opacity="0"/></radialGradient>
    <clipPath id="frame"><rect width="{w}" height="{h}" rx="22"/></clipPath>
  </defs>
  <g clip-path="url(#frame)">
    <rect width="{w}" height="{h}" fill="url(#sky)"/>
    {stars(w, h, 46, keep_out=[(x0 - 30, (h - icon_size) / 2 - 30, x0 + icon_size + 20, h), (tx - 14, 158 - word_size, tx + max(word_w, tag_w) + 14, 216)])}
    <path d="M0 {h - 52} L70 {h - 92} L120 {h - 70} L190 {h - 112} L260 {h - 66} L330 {h - 88} L420 {h - 58} L500 {h - 96} L590 {h - 62} L660 {h - 84} L760 {h - 54} L840 {h - 100} L910 {h - 70} L{w} {h - 86} L{w} {h} L0 {h} Z" fill="#10131f" opacity="0.85"/>
    <rect width="{w}" height="{h}" fill="url(#warm)"/>
  </g>
  <svg x="{x0:.1f}" y="{(h - icon_size) / 2 - 6:.1f}" width="{icon_size}" height="{icon_size}" viewBox="0 0 48 48" overflow="visible">{campfire("b")}
  </svg>{word_svg}
  <path d="{tag_d}" fill="{BONE_DIM}"/>
</svg>
'''


def icon():
    return f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 48 48" width="256" height="256" role="img" aria-label="Emberkin">
  <title>Emberkin</title>{STYLE}{campfire("i")}
</svg>
'''


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--fonts", required=True)
    ap.add_argument("--out", default=os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "docs", "images"))
    args = ap.parse_args()
    os.makedirs(args.out, exist_ok=True)
    display = Face(os.path.join(args.fonts, "URWBookman-Demi.otf"))
    text_face = Face(os.path.join(args.fonts, "P052-Italic.otf"))
    with open(os.path.join(args.out, "emberkin-banner.svg"), "w", encoding="utf-8") as f:
        f.write(banner(display, text_face))
    with open(os.path.join(args.out, "emberkin-icon.svg"), "w", encoding="utf-8") as f:
        f.write(icon())
    # the banner as a still for the release notes (GitHub shows a PNG there more reliably than an SVG)
    subprocess.run(["rsvg-convert", "-w", "1920", "-o", os.path.join(args.out, "emberkin-banner.png"),
                    os.path.join(args.out, "emberkin-banner.svg")], check=True)
    # social preview: the banner on a 1280x640 night, as a still
    social = banner(display, text_face, w=1280, h=640).replace('rx="22"', 'rx="0"')
    tmp = os.path.join(args.out, ".social.svg")
    with open(tmp, "w", encoding="utf-8") as f:
        f.write(social)
    subprocess.run(["rsvg-convert", "-w", "1280", "-h", "640", "-o", os.path.join(args.out, "social-preview.png"), tmp], check=True)
    os.remove(tmp)
    for n in sorted(os.listdir(args.out)):
        print(n, os.path.getsize(os.path.join(args.out, n)))


if __name__ == "__main__":
    main()
