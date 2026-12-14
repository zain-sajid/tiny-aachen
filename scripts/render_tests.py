"""Render a few named test views at the final camera setup (tiny.london angle and scale).

Needs the viewer served at http://127.0.0.1:8770/. Output: renders/test/<name>.png
"""
import os
from playwright.sync_api import sync_playwright

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
OUT = os.path.join(ROOT, "renders", "test")
CAMERA = {"heading": 345, "pitch": 45, "width": 300}  # 300 m / 1024 px ≈ 0.293 m/px (tiny.london)
SPOTS = {  # local metres: x = east, z = -north, relative to aoi.center_utm
    "dom": {"x": -38, "z": 69},
    "rathaus_markt": {"x": -45, "z": -100},
    "street_block": {"x": 200, "z": 300},
}

os.makedirs(OUT, exist_ok=True)
with sync_playwright() as p:
    b = p.chromium.launch(args=["--use-angle=metal", "--enable-gpu", "--ignore-gpu-blocklist"])
    pg = b.new_page(viewport={"width": 1024, "height": 1024})
    pg.goto("http://127.0.0.1:8770/?clean")
    pg.wait_for_function("window.__tilesLoaded === true", timeout=300000)
    assert not pg.evaluate("window.__failedTiles || 0"), "some tiles failed to load"
    for name, spot in SPOTS.items():
        pg.evaluate("v => window.setView(v)", {**CAMERA, **spot})
        pg.wait_for_timeout(400)
        pg.screenshot(path=os.path.join(OUT, name + ".png"))
        print("rendered", name)
    b.close()
