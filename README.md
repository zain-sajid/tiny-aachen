<p align="center">
  <a href="https://zain-sajid.github.io/tiny-aachen/"><img src="assets/banner.jpg" alt="tiny aachen: the Altstadt in tiny pixels"></a>
</p>

<p align="center">
  <b><a href="https://zain-sajid.github.io/tiny-aachen/">Open the map →</a></b>
</p>

**tiny aachen** is a zoomable, hand-drawn-looking isometric map of the Aachen Altstadt, in the spirit of
[tiny.london](https://tiny.london). It is built from North Rhine-Westphalia's open 3D city mesh: the city is
rendered in 3D, every view is redrawn by an image model, and the drawings are stitched into one big map.

- **Area:** 1 × 1 km around the Dom, Markt and Elisenbrunnen
- **Size:** 4864 × 3328 px, drawn as 22 overlapping tiles
- **Cost:** about $1.40 in image-model calls for the final map

---

## How it works

| Step | What happens | Script |
|---|---|---|
| 1. Get the 3D data | Download only the Altstadt from a 289 GB mesh file, using HTTP range requests | `fetch_mesh.py` |
| 2. Render | View the mesh through one fixed orthographic camera and take overlapping 1024 px shots | `render_grid.py` |
| 3. Redraw | Turn each shot into an illustration with OpenAI's `gpt-image-2.6-flare` | `redraw.py` |
| 4. Stitch | Join the drawings along the cleanest seams and fade out the edges | `stitch.py` |
| 5. Publish | Cut the map into zoomable tiles and show it with OpenSeadragon | `make_dzi.py` |

---

## Run it yourself

### Setup

```sh
python3 -m venv .venv
.venv/bin/pip install requests pyproj numpy pillow playwright
.venv/bin/python -m playwright install chromium
echo "OPENAI_API_KEY=sk-..." > .env        # needed for step 3 only
```

### 1. Get the 3D data (~5 min, ~500 MB)

```sh
.venv/bin/python -I scripts/fetch_mesh.py
```

To look at the mesh, run `python3 -m http.server 8770 --bind 127.0.0.1 -d web` and open http://127.0.0.1:8770/.

### 2. Render the grid

Keep the mesh viewer from step 1 running, then:

```sh
.venv/bin/python -I scripts/render_grid.py
.venv/bin/python -I scripts/stitch.py renders/grid renders/grid_stitched.png --method blend
```

### 3. Redraw with the image model (~$0.06 per shot)

```sh
ls renders/grid/render_*.png | xargs .venv/bin/python -I scripts/redraw.py --tag grid
```

### 4. Stitch the map

```sh
.venv/bin/python -I scripts/stitch.py art/style_v3/gpt-image-2.6-flare_grid art/aachen_v3.png --fade 90
```

### 5. Build and view the site

```sh
.venv/bin/python -I scripts/make_dzi.py art/aachen_v3.png site/aachen
python3 -m http.server 8771 --bind 127.0.0.1 -d site      # → http://127.0.0.1:8771/
```

Pushing changes in `site/` to `main` deploys to GitHub Pages automatically.

> **Fixing one bad tile:** redraw just that shot with
> `redraw.py --tag grid renders/grid/render_rRR_cCC.png`, then re-run steps 4 and 5.

---

## Project layout

```
aoi.json            the 1 × 1 km area (UTM 32N and WGS84 corners)
plan.md             the original project plan
prompts/            prompts for the image model (style_v3.txt is the one in use)
scripts/
  slpk_remote.py    reads single files from the remote mesh archive
  fetch_mesh.py     downloads the Altstadt and converts it to .glb tiles
  render_grid.py    renders the grid of shots
  redraw.py         sends shots to the image model
  stitch.py         stitches shots into one image
  make_dzi.py       cuts the map into zoomable tiles
web/index.html      three.js mesh viewer used for rendering
site/               the published website
```

Downloaded data, renders and drafts (`data/`, `web/tiles/`, `renders/`, `art/`) are not in the repo.
The steps above rebuild them.

---

## Choices and lessons

- **Camera:** looks 15° west of north, tilted 45°, at 300 m per 1024 px. That is the same angle and scale
  as tiny.london. The camera never moves: each shot shifts the view by whole pixel steps, so shots line up
  exactly.
- **Model:** `gpt-image-2.6-flare` kept 97–100 % of buildings in place in our tests.
  `gpt-image-2.6-sunburst` rearranged whole blocks.
- **Prompt:** describe *how* to draw, never *what*. Telling the model that dark patches are shadows, and
  to draw trees only where crowns are visible, cut trees drawn into shadows by about two thirds.
- **Seams:** cross-fading overlaps left see-through "ghost" buildings. Cutting along the path where two
  drawings agree most fixed it.
- **Data gotcha:** in this mesh, vertex positions are world-aligned even when a node's bounding box is
  rotated. Applying the rotation misplaces about a quarter of the tiles.

---

## Credits

- **3D data:** 3D-Mesh NW © [Geobasis NRW](https://www.bezreg-koeln.nrw.de/geobasis-nrw),
  [Datenlizenz Deutschland – Namensnennung 2.0](https://www.govdata.de/dl-de/by-2-0).
  Package `Mesh_AC1443T12_nw_2025.slpk` (flown March 2025) from
  [opengeodata.nrw.de](https://www.opengeodata.nrw.de/produkte/geobasis/lusat/akt/3dmesh/3dmesh/).
- **Drawing:** OpenAI GPT Image 2.6.
- **Fonts:** [Silkscreen](https://github.com/googlefonts/silkscreen) and
  [Pixelify Sans](https://github.com/eifetx/Pixelify-Sans), both SIL Open Font License.
- **Viewer:** [OpenSeadragon](https://openseadragon.github.io/).
- **Inspiration:** [tiny.london](https://tiny.london), [isometric.nyc](https://isometric.nyc),
  [basel.isomap.app](https://basel.isomap.app), [pixelberlin.com](https://pixelberlin.com).
