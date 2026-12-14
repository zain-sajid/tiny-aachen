"""Cut a big image into a Deep Zoom (DZI) tile pyramid for OpenSeadragon (no libvips needed).

usage: make_dzi.py IN.png OUT_DIR/NAME [--bg "#f3ecdc"]
       -> OUT_DIR/NAME.dzi (+ .js) + OUT_DIR/NAME_files/<level>/<col>_<row>.webp

Transparent input (faded edges) is flattened onto --bg: OpenSeadragon draws a coarser level under
each tile while loading/zooming, and semi-transparent tiles add up there (border blinks, hairlines).
Opaque tiles avoid that; the page background must use the same colour.
"""
import math
import os
import shutil
import argparse

from PIL import Image

TILE, OVERLAP, FMT, QUALITY = 254, 1, "webp", 90


def main(src, dst, bg):
    im = Image.open(src)
    if "A" in im.getbands():
        flat = Image.new("RGBA", im.size, bg)
        flat.alpha_composite(im.convert("RGBA"))
        im = flat
    im = im.convert("RGB")
    W, H = im.size
    files = dst + "_files"
    if os.path.exists(files):
        shutil.rmtree(files)
    max_level = math.ceil(math.log2(max(W, H)))
    n = 0
    for level in range(max_level, -1, -1):
        scale = 2 ** (max_level - level)
        w, h = max(1, math.ceil(W / scale)), max(1, math.ceil(H / scale))
        lim = im if (w, h) == im.size else im.resize((w, h), Image.LANCZOS)
        os.makedirs(os.path.join(files, str(level)), exist_ok=True)
        for c in range(math.ceil(w / TILE)):
            for r in range(math.ceil(h / TILE)):
                x0 = max(0, c * TILE - OVERLAP); y0 = max(0, r * TILE - OVERLAP)
                x1 = min(w, (c + 1) * TILE + OVERLAP); y1 = min(h, (r + 1) * TILE + OVERLAP)
                lim.crop((x0, y0, x1, y1)).save(os.path.join(files, str(level), f"{c}_{r}.{FMT}"), quality=QUALITY)
                n += 1
        im = lim  # downscale progressively from the previous level
    with open(dst + ".dzi", "w") as f:
        f.write(f'<?xml version="1.0" encoding="UTF-8"?>\n<Image xmlns="http://schemas.microsoft.com/deepzoom/2008" '
                f'Format="{FMT}" Overlap="{OVERLAP}" TileSize="{TILE}"><Size Width="{W}" Height="{H}"/></Image>\n')
    # same descriptor as a script, so the page also works when opened straight from disk (file://)
    name = os.path.basename(dst)
    with open(dst + ".js", "w") as f:
        f.write(f'window.DZI = {{Image: {{xmlns: "http://schemas.microsoft.com/deepzoom/2008", Url: "{name}_files/", '
                f'Format: "{FMT}", Overlap: "{OVERLAP}", TileSize: "{TILE}", Size: {{Width: "{W}", Height: "{H}"}}}}}};\n')
    print(f"{n} tiles, {max_level + 1} levels, {W}×{H} -> {dst}.dzi (+ .js)")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("src"); ap.add_argument("dst")
    ap.add_argument("--bg", default="#f3ecdc", help="page background colour to flatten transparency onto")
    a = ap.parse_args()
    main(a.src, a.dst, a.bg)
