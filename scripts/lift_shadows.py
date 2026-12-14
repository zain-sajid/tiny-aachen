"""Brighten dark (shadowed) areas of renders so the image model doesn't read them as plants.

usage: lift_shadows.py IN.png... --out DIR [--gamma 0.6]
Applies a gamma curve to luminance only (keeps colours), so darks are lifted, highlights kept.
"""
import argparse, os
import numpy as np
from PIL import Image

ap = argparse.ArgumentParser()
ap.add_argument("images", nargs="+")
ap.add_argument("--out", required=True)
ap.add_argument("--gamma", type=float, default=0.6)
a = ap.parse_args()
os.makedirs(a.out, exist_ok=True)
for p in a.images:
    im = np.asarray(Image.open(p).convert("RGB"), np.float32) / 255
    lum = (0.2126 * im[..., 0] + 0.7152 * im[..., 1] + 0.0722 * im[..., 2]).clip(1e-4, 1)
    gain = (lum ** a.gamma) / lum
    out = (im * gain[..., None]).clip(0, 1)
    Image.fromarray((out * 255).round().astype(np.uint8)).save(os.path.join(a.out, os.path.basename(p)))
    print("lifted", os.path.basename(p))
