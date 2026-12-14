"""Render the whole AOI as a grid of overlapping 1024 px shots from ONE fixed camera.

Like tiny.london: the camera never moves; each shot shifts the orthographic frustum by a whole
number of pixel steps, so shots line up exactly on one global canvas.

Needs the viewer at http://127.0.0.1:8770/. Output: renders/grid/render_rRR_cCC.png + grid.json
"""
import json
import math
import os

import numpy as np
from PIL import Image
from playwright.sync_api import sync_playwright

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
OUT = os.path.join(ROOT, "renders", "grid")
HEADING, PITCH = 345, 45          # tiny.london angle
TILE, STEP = 1024, 768            # px; 25 % overlap
MPP = 300 / 1024                  # metres per pixel (≈ tiny.london's 0.293)
TARGET_Y = 20                     # street level above base_height
BG = (233, 228, 216)              # viewer background colour


def basis():
    h, p = math.radians(HEADING), math.radians(PITCH)
    d = np.array([math.sin(h) * math.cos(p), -math.sin(p), -math.cos(h) * math.cos(p)])  # view dir
    z = -d                                        # three.js camera z axis (points back)
    x = np.cross([0, 1, 0], z); x /= np.linalg.norm(x)
    y = np.cross(z, x)
    return x, y


def main():
    m = json.load(open(os.path.join(ROOT, "web", "tiles", "manifest.json")))
    (x0, y0, x1, y1), (cx, cy) = m["bbox_utm"], m["center_utm"]
    right, up = basis()
    target = np.array([0, TARGET_Y, 0])
    pts = [np.array([e - cx, h, -(n - cy)]) for e in (x0, x1) for n in (y0, y1) for h in (5, 100)]
    sx = [float((p - target) @ right) for p in pts]
    sy = [float((p - target) @ up) for p in pts]
    w_px, h_px = (max(sx) - min(sx)) / MPP, (max(sy) - min(sy)) / MPP
    cols = max(1, math.ceil((w_px - TILE) / STEP) + 1)
    rows = max(1, math.ceil((h_px - TILE) / STEP) + 1)
    canvas = ((cols - 1) * STEP + TILE, (rows - 1) * STEP + TILE)
    # centre the grid on the AOI's projected extent
    left = (min(sx) + max(sx)) / 2 - canvas[0] * MPP / 2
    top = (min(sy) + max(sy)) / 2 + canvas[1] * MPP / 2
    print(f"AOI extent {w_px:.0f}×{h_px:.0f} px → grid {rows} rows × {cols} cols, canvas {canvas[0]}×{canvas[1]} px")

    os.makedirs(OUT, exist_ok=True)
    shots = []
    with sync_playwright() as p:
        b = p.chromium.launch(args=["--use-angle=metal", "--enable-gpu", "--ignore-gpu-blocklist"])
        pg = b.new_page(viewport={"width": TILE, "height": TILE})
        pg.goto("http://127.0.0.1:8770/?clean&clip")
        pg.wait_for_function("window.__tilesLoaded === true", timeout=300000)
        assert not pg.evaluate("window.__failedTiles || 0"), "some tiles failed to load"
        for r in range(rows):
            for c in range(cols):
                ox = left + (c * STEP + TILE / 2) * MPP
                oy = top - (r * STEP + TILE / 2) * MPP
                pg.evaluate("v => window.setView(v)", {"heading": HEADING, "pitch": PITCH, "width": TILE * MPP,
                                                         "x": 0, "z": 0, "y": TARGET_Y, "ox": ox, "oy": oy})
                pg.wait_for_timeout(300)
                name = f"render_r{r:02d}_c{c:02d}.png"
                path = os.path.join(OUT, name)
                pg.screenshot(path=path)
                a = np.asarray(Image.open(path).convert("RGB"), np.int16)
                content = float((np.abs(a - BG).sum(-1) > 12).mean())
                shots.append({"file": name, "row": r, "col": c, "px": [c * STEP, r * STEP], "content": round(content, 3)})
                print(f"  {name}  content {content:5.1%}")
        b.close()
    json.dump({"heading": HEADING, "pitch": PITCH, "mpp": MPP, "tile": TILE, "step": STEP, "rows": rows, "cols": cols,
               "canvas": canvas, "background": BG, "shots": shots}, open(os.path.join(OUT, "grid.json"), "w"), indent=1)


if __name__ == "__main__":
    main()
