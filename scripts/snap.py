"""Quick screenshot of the viewer: snap.py OUT.png [query-string]"""
import sys, time
from playwright.sync_api import sync_playwright
out = sys.argv[1]; qs = sys.argv[2] if len(sys.argv) > 2 else "clean"
with sync_playwright() as p:
    b = p.chromium.launch(args=["--use-angle=metal", "--enable-gpu", "--ignore-gpu-blocklist"])
    pg = b.new_page(viewport={"width": 1024, "height": 1024})
    pg.on("console", lambda m: m.type == "error" and print("console:", m.text))
    t = time.time()
    pg.goto(f"http://127.0.0.1:8770/?{qs}")
    pg.wait_for_function("window.__tilesLoaded === true", timeout=300000)
    pg.wait_for_timeout(500)
    print(f"loaded in {time.time()-t:.1f}s;", pg.evaluate("JSON.stringify(window.getView())"))
    pg.screenshot(path=out)
    b.close()
