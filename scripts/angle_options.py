"""Render the same spot from several camera angles and make a labelled contact sheet.

Needs the viewer served at http://127.0.0.1:8770/ (see README).
Output: renders/angles/<name>.png and renders/angles/sheet.png
"""
import os

from PIL import Image, ImageDraw, ImageFont
from playwright.sync_api import sync_playwright

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
OUT = os.path.join(ROOT, "renders", "angles")
URL = "http://127.0.0.1:8770/?clean"

# Spot between the Dom (south) and Rathaus/Markt (north), ~220 m across.
SPOT = {"x": -42, "z": -10, "width": 220}
OPTIONS = [
    ("A_game_iso_h45_p30", "A · heading 45°, pitch 30° (classic 2:1 game iso)", {"heading": 45, "pitch": 30}),
    ("B_true_iso_h45_p35", "B · heading 45°, pitch 35.26° (true isometric)", {"heading": 45, "pitch": 35.264}),
    ("C_steep_h45_p45", "C · heading 45°, pitch 45° (steeper, more roof)", {"heading": 45, "pitch": 45}),
    ("D_tinylondon_h15_p45", "D · heading 15°, pitch 45° (tiny.london: 45° tilt, 15° turn)", {"heading": 15, "pitch": 45}),
]


def main():
    os.makedirs(OUT, exist_ok=True)
    with sync_playwright() as p:
        b = p.chromium.launch(args=["--use-angle=metal", "--enable-gpu", "--ignore-gpu-blocklist"])
        pg = b.new_page(viewport={"width": 1024, "height": 1024})
        pg.goto(URL)
        pg.wait_for_function("window.__tilesLoaded === true", timeout=300000)
        failed = pg.evaluate("window.__failedTiles || 0")
        if failed:
            print(f"WARNING: {failed} tiles failed to load")
        for name, _, ang in OPTIONS:
            pg.evaluate("v => window.setView(v)", {**SPOT, **ang})
            pg.wait_for_timeout(400)
            pg.screenshot(path=os.path.join(OUT, name + ".png"))
            print("rendered", name)
        b.close()

    # 2x2 contact sheet with labels, scaled to half size
    S, pad, lab = 768, 12, 34
    sheet = Image.new("RGB", (2 * S + 3 * pad, 2 * (S + lab) + 3 * pad), "white")
    d = ImageDraw.Draw(sheet)
    try:
        font = ImageFont.truetype("/System/Library/Fonts/Helvetica.ttc", 22)
    except OSError:
        font = ImageFont.load_default()
    for i, (name, label, _) in enumerate(OPTIONS):
        x = pad + (i % 2) * (S + pad)
        y = pad + (i // 2) * (S + lab + pad)
        d.text((x, y + 4), label, fill="black", font=font)
        sheet.paste(Image.open(os.path.join(OUT, name + ".png")).resize((S, S), Image.LANCZOS), (x, y + lab))
    sheet.save(os.path.join(OUT, "sheet.png"))
    print("sheet ->", os.path.join(OUT, "sheet.png"))


if __name__ == "__main__":
    main()
