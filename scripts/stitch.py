"""Stitch grid shots (renders or redrawn art) into one big image.

usage: stitch.py SRC_DIR OUT.png [--mask-bg] [--method seam|blend]

seam (default): image-quilting style. Shots are placed row by row; in each overlap a minimum-cost
  seam is found where the new and existing drawings agree most (usually streets), and each side
  keeps its own pixels with only a narrow soft edge. No double exposure, so no ghosting.
blend: linear cross-fade over the whole overlap (fine for renders, ghosts where drawings differ).

--mask-bg paints the background back wherever the 3D render was empty (clean map edges).
--fade PX writes an RGBA image whose edges fade to transparent over ~PX pixels (implies the mask).
"""
import argparse
import json
import os

import numpy as np
from PIL import Image, ImageFilter

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
GRID = os.path.join(ROOT, "renders", "grid")


def ramp(n, overlap, first, last):
    w = np.ones(n, np.float32)
    r = np.linspace(0, 1, overlap + 2, dtype=np.float32)[1:-1]
    if not first:
        w[:overlap] = r
    if not last:
        w[-overlap:] = r[::-1]
    return w


def min_seam(cost):
    """Minimum-cost top-to-bottom path through cost (H×W), moving at most 1 column per row.
    Returns the seam column for every row."""
    H, W = cost.shape
    acc = cost.copy()
    back = np.zeros((H, W), np.int8)
    for y in range(1, H):
        prev = acc[y - 1]
        left = np.r_[np.inf, prev[:-1]]
        right = np.r_[prev[1:], np.inf]
        stack = np.stack([left, prev, right])
        k = stack.argmin(0)
        acc[y] += stack[k, np.arange(W)]
        back[y] = k - 1
    seam = np.zeros(H, int)
    seam[-1] = int(acc[-1].argmin())
    for y in range(H - 1, 0, -1):
        seam[y - 1] = seam[y] + back[y, seam[y]]
    return seam


def seam_mask(new, old, have, ov, left, top):
    """Mask (T×T, 1 = take new) for placing `new` over the existing canvas region `old`."""
    T = new.shape[0]
    diff = np.abs(new - old).sum(-1)
    # smooth the cost a little so the seam prefers broad agreement, not single lucky pixels
    diff8 = Image.fromarray((diff / 3).clip(0, 255).astype(np.uint8))  # 0..765 -> 0..255
    diff = np.asarray(diff8.filter(ImageFilter.BoxBlur(3)), np.float32)
    diff[~have] = 0
    m = np.ones((T, T), bool)
    if left:   # vertical seam inside the left overlap strip
        s = min_seam(diff[:, :ov])
        m &= np.arange(T)[None, :] >= s[:, None]
    if top:    # horizontal seam inside the top overlap strip
        s = min_seam(diff[:ov, :].T.copy())
        m &= np.arange(T)[:, None] >= s[None, :]
    m |= ~have                       # nothing there yet: always take the new shot
    soft = Image.fromarray((m * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(3))
    w = np.asarray(soft, np.float32) / 255
    w[~have] = 1
    return w


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("src")
    ap.add_argument("out")
    ap.add_argument("--mask-bg", action="store_true")
    ap.add_argument("--method", choices=["seam", "blend"], default="seam")
    ap.add_argument("--min-content", type=float, default=0.03)
    ap.add_argument("--fade", type=int, default=0, help="fade map edges to transparent over ~PX px")
    a = ap.parse_args()
    g = json.load(open(os.path.join(GRID, "grid.json")))
    T, ov = g["tile"], g["tile"] - g["step"]
    W, H = g["canvas"]
    bg = np.array(g["background"], np.float32)
    acc = np.zeros((H, W, 3), np.float32)
    wsum = np.zeros((H, W), np.float32)
    have = np.zeros((H, W), bool)
    missing = []
    for s in sorted(g["shots"], key=lambda s: (s["row"], s["col"])):
        p = os.path.join(a.src, s["file"])
        if s["content"] < a.min_content:
            continue
        if not os.path.exists(p):
            missing.append(s["file"]); continue
        im = np.asarray(Image.open(p).convert("RGB").resize((T, T), Image.LANCZOS), np.float32)
        x, y = s["px"]
        if a.method == "blend":
            wx = ramp(T, ov, s["col"] == 0, s["col"] == g["cols"] - 1)
            wy = ramp(T, ov, s["row"] == 0, s["row"] == g["rows"] - 1)
            w = wy[:, None] * wx[None, :]
            acc[y:y + T, x:x + T] += im * w[..., None]
            wsum[y:y + T, x:x + T] += w
        else:
            region_have = have[y:y + T, x:x + T]
            old = acc[y:y + T, x:x + T]
            w = seam_mask(im, old, region_have, ov,
                          left=region_have[:, :ov].any(), top=region_have[:ov, :].any())
            acc[y:y + T, x:x + T] = old * (1 - w[..., None]) + im * w[..., None]
            have[y:y + T, x:x + T] = True
    if a.method == "blend":
        out = np.where(wsum[..., None] > 0, acc / np.maximum(wsum, 1e-6)[..., None], bg)
    else:
        out = np.where(have[..., None], acc, bg)
    if a.mask_bg or a.fade:
        ref = np.asarray(Image.open(os.path.join(ROOT, "renders", "grid_stitched.png")).convert("RGB"), np.float32)
        content = np.abs(ref - bg).sum(-1) > 12
        out[~content] = bg
    rgb = Image.fromarray(out.clip(0, 255).round().astype(np.uint8))
    if a.fade:
        # erode the content mask by ~fade px (blur + strict threshold), then blur again for a smooth ramp
        m = Image.fromarray((content * 255).astype(np.uint8))
        eroded = m.filter(ImageFilter.GaussianBlur(a.fade / 2)).point(lambda v: 255 if v >= 250 else 0)
        alpha = np.minimum(np.asarray(eroded.filter(ImageFilter.GaussianBlur(a.fade / 2))), np.asarray(m))
        rgb.putalpha(Image.fromarray(alpha.astype(np.uint8)))
    rgb.save(a.out)
    print(f"wrote {a.out} ({W}×{H}, {a.method})" + (f"; missing {len(missing)}: {missing}" if missing else ""))


if __name__ == "__main__":
    main()
