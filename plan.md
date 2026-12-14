# Isometric pixel-art map of Aachen — small version

Goal: a zoomable, AI-drawn isometric map of central Aachen, built from NRW's open 3D data, in the style of tiny.london and basel.isomap.app.

**Scope:** about 1 × 1 km around the Dom, Markt and Elisenbrunnen
**Expected effort:** a weekend
**Expected cost:** a few dollars of image-model calls (roughly 50–100 tiles)

---

## 1. Pick the area

- Define a bounding box of about 1 × 1 km over the Altstadt (Dom, Rathaus/Markt, Elisenbrunnen).
- Keep it small. Mistakes should cost cents and minutes, not days.
- Write down the coordinates (WGS84 lat/lon) of the four corners. Every script uses them.

## 2. Get the 3D data

- Source: **3D-Mesh NW** from Geobasis NRW, a textured 3D surface model of all of NRW made from aerial photos.
- ✅ Found: the b3dm version needs a CODE-DE account + support ticket, but the **SLPK (I3S) version is open** at
  opengeodata.nrw.de/produkte/geobasis/lusat/akt/3dmesh/3dmesh/. Aachen centre = `Mesh_AC1443T12_nw_2025.slpk` (289 GB).
- ✅ Done: we read only the Altstadt leaf nodes via HTTP range requests (~500 MB) → `.glb` tiles. See README.
- Check the license on the dataset page, and plan to credit **Geobasis NRW** on the finished map.

## 3. Render isometric views

- ✅ Viewer built with **three.js** instead of CesiumJS (local metric coords, no globe, simpler ortho camera). Build a small local web page that:
  - loads the NRW mesh tileset
  - uses an **orthographic** camera (no perspective)
  - uses a fixed view angle, e.g. heading 45°, pitch about −30° to −45°
  - hides the globe UI, sky, atmosphere and labels
- Write a **Playwright** script (Python or Node) that:
  - moves the camera across the bounding box in a grid
  - waits until all tiles have loaded at each position
  - saves a 1024 × 1024 px screenshot
  - overlaps neighbouring shots by about 10–25% (needed for stitching)
- Name the files by grid position, e.g. `render_r03_c07.png`.

## 4. Redraw the tiles with an image model

- No training needed at this size.
- Use an image model that can edit images (e.g. GPT Image or Gemini's Nano Banana).
- For each tile, send:
  - the render
  - one **style reference** tile (the look you want; make or pick this first)
  - a prompt along the lines of: *"Redraw this image as isometric pixel art in the style of the reference. Do not move, add or remove any buildings or streets. Keep the exact layout."*
- Tune the prompt and reference on 3–5 tiles by hand before batching the rest.
- Save the outputs as `art_r03_c07.png`.

## 5. Check and redo bad tiles

- Put each render next to its redrawn version.
- Common faults: invented buildings, missing streets, shifted layout, colour drift between tiles.
- Regenerate the bad ones. With a small area you can check them all by eye.

## 6. Stitch into one image

- Python + **Pillow**: place each tile at its grid offset.
- Blend the overlapping strips (a linear alpha ramp) to soften the seams.
- Expect some visible seams. Larger projects fixed this with trained models and shared-canvas drawing.
- Output one large PNG of the whole area.

## 7. Make it zoomable and publish

- Cut the big image into a tile pyramid:
  `vips dzsave aachen.png aachen_tiles`
- Show it with **OpenSeadragon** on a plain HTML page.
- Host it for free on **GitHub Pages** or **Cloudflare Pages**.
- Add a credits line: Geobasis NRW (data), the image model used, and inspiration (tiny.london, Isometric NYC, basel.isomap.app).

## 8. Scale up later (optional)

If you want the whole city:

- Collect a few hundred of your best render → art pairs.
- Train a **LoRA** on a small open image model with **ai-toolkit** on a rented GPU (e.g. Vast.ai).
- Use the LoRA to draw the whole city in one consistent style.
- Look at the tiny.london model card for the shared-canvas method that removes seams.
- When it's done, submit it to the tiny.london/world list (GitHub: PennyroyalTea/tiny-world).

---

## Tool checklist

| Purpose | Tool |
|---|---|
| 3D data | 3D-Mesh NW (Geobasis NRW) |
| Rendering | CesiumJS |
| Screenshots | Playwright |
| Restyling | GPT Image / Nano Banana (later: own LoRA) |
| Stitching | Python + Pillow |
| Tiling | libvips (`dzsave`) |
| Viewer | OpenSeadragon |
| Hosting | GitHub Pages / Cloudflare Pages |

## References

- tiny.london and its "how" page (tiny.london/how)
- basel.isomap.app/info: models, costs and timings for the Basel map
- Isometric NYC by Andy Coenen (cannoneyed.com/projects/isometric-nyc)