# tiny aachen

Isometric map of Aachen (in the spirit of tiny.london). See `plan.md`.

## Step 1–2: 3D data → viewer (done for the Altstadt)

```sh
python3 -m venv .venv && .venv/bin/pip install requests pyproj numpy pillow playwright
.venv/bin/python -I scripts/fetch_mesh.py          # ~5 min first run, ~500 MB
python3 -m http.server 8770 --bind 127.0.0.1 -d web
open http://127.0.0.1:8770/                        # ?clean&box&width=250&x=-40&z=70&heading=45&pitch=30
```

- `aoi.json` — the 1 × 1 km Altstadt box (EPSG:25832 + WGS84 corners).
- `scripts/slpk_remote.py` — reads single files out of the remote 289 GB SLPK via HTTP range
  requests (zip central directory is downloaded once, 207 MB, cached in `data/cache/`).
- `scripts/fetch_mesh.py` — walks the I3S node tree, downloads the finest LOD leaves that touch
  the AOI (`data/raw/`), converts each to an unlit textured `.glb` in local metres (`web/tiles/`).
  `--tex 2048` keeps full-resolution textures (default 1024).
- `web/index.html` — three.js viewer, orthographic camera, fixed iso angle. Exposes
  `window.setView({x, z, width, heading, pitch})` and `window.__tilesLoaded` for Playwright.
- `scripts/snap.py OUT.png "query"` — headless screenshot of the viewer.

Data: **3D-Mesh NW © Geobasis NRW**, Datenlizenz Deutschland – Namensnennung 2.0.
Source package: `Mesh_AC1443T12_nw_2025.slpk` (flight 2025-03-08) from
https://www.opengeodata.nrw.de/produkte/geobasis/lusat/akt/3dmesh/3dmesh/

Gotcha: in this dataset vertex offsets are world-axis aligned relative to `obb.center` even when the
OBB carries a rotation quaternion — rotating them misplaces ~25 % of the tiles.

## Steps 3–7: render → redraw → stitch → zoomable site (done for the Altstadt)

```sh
python3 -m http.server 8770 --bind 127.0.0.1 -d web            # mesh viewer (needed for rendering)
.venv/bin/python -I scripts/render_grid.py                       # 4×6 shots, one fixed camera → renders/grid/
.venv/bin/python -I scripts/stitch.py renders/grid renders/grid_stitched.png --method blend
ls renders/grid/render_*.png | xargs .venv/bin/python -I scripts/redraw.py --tag grid   # ≈ $0.06 per shot
.venv/bin/python -I scripts/stitch.py art/style_v3/gpt-image-2.6-flare_grid art/aachen_v3.png --mask-bg
.venv/bin/python -I scripts/make_dzi.py art/aachen_v3.png site/aachen
python3 -m http.server 8771 --bind 127.0.0.1 -d site            # → http://127.0.0.1:8771/
```

- Camera: heading 345°, pitch 45°, 300 m per 1024 px (tiny.london). Shots shift the frustum, the camera never moves.
- Model: `gpt-image-2.6-flare` (keeps layout far better than `-sunburst`), prompt `prompts/style_v3.txt`.
  Needs `OPENAI_API_KEY` in `.env`. Every call is logged in `art/log.jsonl`.
- Stitching: min-cost seam per overlap (no ghosting); `--method blend` cross-fades instead.
- `site/` is a static OpenSeadragon page (≈ 7 MB), ready for GitHub Pages / Cloudflare Pages.
- To redo one bad shot: `redraw.py --tag grid renders/grid/render_rRR_cCC.png`, then re-run stitch + make_dzi.
