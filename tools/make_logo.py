#!/usr/bin/env python3
"""Draws the README's banner and the other logo pictures from the launcher's own logo and camp picture.

  docs/images/emberkin-icon.svg     the ember mark alone (contrib/eternity-launcher/icon.svg)
  docs/images/emberkin-name.svg     the wordmark alone (from the launcher's header)
  docs/images/emberkin-banner.png   the camp by the lake with mark, wordmark and tagline, for README and release pages
  docs/images/social-preview.png    1280x640 for GitHub's social preview (Settings -> Social preview, by hand)

Needs Pillow and Chrome or Chromium.

  python3 tools/make_logo.py --core <EternityCore>
"""

import argparse
import os
import re
import subprocess
import tempfile

from PIL import Image

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SHADE = "linear-gradient(90deg,#070d1cd9 0%,#070d1c99 38%,#070d1c00 62%)"
HIDE = "<style>.ember-glint,.ember-gleam{opacity:0}</style>"      # (light effects of the launcher's animation)


def page(mark, name, font, w, h, radius, pos, left, top, mark_w, name_w, size):
    return f"""<!doctype html><meta charset=utf-8><style>
@font-face{{font-family:B;src:url(file://{font})}}
html,body{{margin:0;background:transparent}}
.b{{position:relative;width:{w}px;height:{h}px;border-radius:{radius}px;overflow:hidden;background:url(valley.png) {pos}/cover}}
.b:before{{content:"";position:absolute;inset:0;background:{SHADE}}}
.l{{position:absolute;left:{left}px;top:{top}px}} .r{{display:flex;align-items:center;gap:{mark_w // 14}px}}
.ember-mark{{width:{mark_w}px;overflow:visible}}
.ember-name{{width:{name_w}px;overflow:visible;filter:drop-shadow(0 4px 10px #000a)}}
p{{font:{size}px B;color:#f3e4c4;margin:{size * 0.7}px 0 0 {size * 0.35}px;text-shadow:0 2px 8px #000,0 0 18px #000c;line-height:1.3}}
</style><div class=b><div class=l><div class=r>{mark}{name}</div>
<p>Solo in the old world –<br>with companions who think for themselves.</p></div></div>"""


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--core", required=True, help="the EternityCore checkout")
    ap.add_argument("--chrome", default="google-chrome-stable")
    args = ap.parse_args()
    contrib = os.path.join(os.path.abspath(args.core), "contrib")
    out = os.path.join(HERE, "docs", "images")
    with open(os.path.join(contrib, "eternity-launcher", "icon.svg"), encoding="utf-8") as f:
        mark = re.sub(r"(<svg[^>]*>)", r"\1" + HIDE, f.read(), count=1)
    with open(os.path.join(contrib, "eternity-admin", "launcher.html"), encoding="utf-8") as f:
        name = re.search(r'<svg class="ember-name".*?</svg>', f.read(), re.S)[0]
    name = re.sub(r'<use class="ember-gleam"[^>]*/>', "", name)
    for file, svg in (("emberkin-icon.svg", mark),
                      ("emberkin-name.svg", name.replace("<svg ", '<svg xmlns="http://www.w3.org/2000/svg" ', 1))):
        with open(os.path.join(out, file), "w", encoding="utf-8") as f:
            f.write(svg.rstrip() + "\n")

    font = os.path.join(contrib, "eternity-admin", "fonts", "P052-Italic.otf")
    with tempfile.TemporaryDirectory() as tmp:
        Image.open(os.path.join(contrib, "eternity-admin", "camp", "valley.webp")).convert("RGB").save(
            os.path.join(tmp, "valley.png"))
        for file, w, h, *rest in (("emberkin-banner.png", 1920, 600, 44, "50% 60%", 80, 120, 170, 640, 44),
                                  ("social-preview.png", 1280, 640, 0, "88% 50%", 60, 60, 120, 470, 34)):
            with open(os.path.join(tmp, "page.html"), "w", encoding="utf-8") as f:
                f.write(page(mark, name, font, w, h, *rest))
            shot = os.path.join(tmp, "shot.png")
            subprocess.run([args.chrome, "--headless=new", f"--user-data-dir={tmp}/profile", "--no-first-run",
                            "--allow-file-access-from-files", "--default-background-color=00000000", "--hide-scrollbars",
                            f"--window-size={w},{h}", f"--screenshot={shot}", f"file://{tmp}/page.html"],
                           check=True, capture_output=True, timeout=60)
            Image.open(shot).save(os.path.join(out, file), optimize=True)
            print(file)


if __name__ == "__main__":
    main()
