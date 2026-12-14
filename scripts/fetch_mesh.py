"""Extract the finest-LOD 3D-Mesh NW nodes covering the AOI and convert them to .glb.

Usage:
    .venv/bin/python -I scripts/fetch_mesh.py            # download + convert
    .venv/bin/python -I scripts/fetch_mesh.py --tex 2048 # rebuild with full-res textures

Raw I3S resources are cached in data/raw/, so re-running only converts.
Output: web/tiles/<node>.glb + web/tiles/manifest.json
Coordinates in the glb: x = east, y = up, z = -north (three.js / glTF convention),
in metres, relative to aoi.center_utm and manifest.base_height.
"""
import argparse
import io
import json
import os
import struct
import sys
from concurrent.futures import ThreadPoolExecutor

import numpy as np
from PIL import Image

sys.path.insert(0, os.path.dirname(__file__))
from slpk_remote import RemoteSLPK  # noqa: E402

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
RAW = os.path.join(ROOT, "data", "raw")
OUT = os.path.join(ROOT, "web", "tiles")
NPP = 64


def find_leaves(s, bbox):
    x0, y0, x1, y1 = bbox
    pages = {}

    def node(i):
        p = i // NPP
        if p not in pages:
            pages[p] = json.loads(s.read(f"nodepages/{p}.json.gz"))["nodes"]
        return pages[p][i % NPP]

    def hits(n):
        c = n["obb"]["center"]
        # conservative: full 3D radius (halfSize axis order is not always x, y, z in this dataset)
        r = float(np.linalg.norm(n["obb"]["halfSize"]))
        return c[0] + r >= x0 and c[0] - r <= x1 and c[1] + r >= y0 and c[1] - r <= y1

    leaves, stack = [], [0]
    while stack:
        n = node(stack.pop())
        if not hits(n):
            continue
        kids = n.get("children", [])
        if kids:
            stack.extend(kids)
        elif "mesh" in n:
            leaves.append(n)
    return leaves


def fetch_raw(s, n):
    r = n["mesh"]["geometry"]["resource"]
    d = os.path.join(RAW, str(r))
    os.makedirs(d, exist_ok=True)
    for src, dst in ((f"nodes/{r}/geometries/0.bin.gz", "geom.bin"), (f"nodes/{r}/textures/0.jpg", "tex.jpg")):
        p = os.path.join(d, dst)
        if not os.path.exists(p):
            data = s.read(src)
            with open(p + ".part", "wb") as f:
                f.write(data)
            os.replace(p + ".part", p)
    return n


def write_glb(path, pos, uv, jpg_bytes):
    def pad(b, ch=b"\x00"):
        return b + ch * ((4 - len(b) % 4) % 4)

    pos_b, uv_b, img_b = pad(pos.astype(np.float32).tobytes()), pad(uv.astype(np.float32).tobytes()), pad(jpg_bytes)
    bin_ = pos_b + uv_b + img_b
    n = len(pos)
    gltf = {
        "asset": {"version": "2.0", "generator": "tiny-aachen fetch_mesh.py"},
        "extensionsUsed": ["KHR_materials_unlit"],
        "scene": 0,
        "scenes": [{"nodes": [0]}],
        "nodes": [{"mesh": 0}],
        "meshes": [{"primitives": [{"attributes": {"POSITION": 0, "TEXCOORD_0": 1}, "material": 0}]}],
        "materials": [{
            "pbrMetallicRoughness": {"baseColorTexture": {"index": 0}, "metallicFactor": 0, "roughnessFactor": 1},
            "doubleSided": True,
            "extensions": {"KHR_materials_unlit": {}},
        }],
        "textures": [{"source": 0, "sampler": 0}],
        "samplers": [{"magFilter": 9729, "minFilter": 9987, "wrapS": 33071, "wrapT": 33071}],
        "images": [{"bufferView": 2, "mimeType": "image/jpeg"}],
        "buffers": [{"byteLength": len(bin_)}],
        "bufferViews": [
            {"buffer": 0, "byteOffset": 0, "byteLength": n * 12, "target": 34962},
            {"buffer": 0, "byteOffset": len(pos_b), "byteLength": n * 8, "target": 34962},
            {"buffer": 0, "byteOffset": len(pos_b) + len(uv_b), "byteLength": len(jpg_bytes)},
        ],
        "accessors": [
            {"bufferView": 0, "componentType": 5126, "count": n, "type": "VEC3",
             "min": pos.min(0).tolist(), "max": pos.max(0).tolist()},
            {"bufferView": 1, "componentType": 5126, "count": n, "type": "VEC2"},
        ],
    }
    js = pad(json.dumps(gltf, separators=(",", ":")).encode(), b" ")
    total = 12 + 8 + len(js) + 8 + len(bin_)
    with open(path, "wb") as f:
        f.write(struct.pack("<III", 0x46546C67, 2, total))
        f.write(struct.pack("<II", len(js), 0x4E4F534A) + js)
        f.write(struct.pack("<II", len(bin_), 0x004E4942) + bin_)


def convert(n, cx, cy, base_h, tex_max):
    r = n["mesh"]["geometry"]["resource"]
    d = os.path.join(RAW, str(r))
    g = open(os.path.join(d, "geom.bin"), "rb").read()  # already gunzipped by RemoteSLPK.read
    vc = struct.unpack_from("<I", g, 0)[0]
    if vc == 0:
        return None
    p = np.frombuffer(g, np.float32, vc * 3, 8).reshape(-1, 3).astype(np.float64)
    uv = np.frombuffer(g, np.float32, vc * 2, 8 + vc * 12).reshape(-1, 2)
    # NOTE: vertex offsets are world-axis aligned (relative to obb.center) even when the
    # OBB has a rotation quaternion — do NOT rotate them (verified against vertex extents).
    p += np.array(n["obb"]["center"])
    local = np.stack([p[:, 0] - cx, p[:, 2] - base_h, -(p[:, 1] - cy)], axis=1)

    jpg = open(os.path.join(d, "tex.jpg"), "rb").read()
    if tex_max:
        im = Image.open(io.BytesIO(jpg))
        if max(im.size) > tex_max:
            k = tex_max / max(im.size)
            im = im.resize((round(im.width * k), round(im.height * k)), Image.LANCZOS)
            buf = io.BytesIO()
            im.save(buf, "JPEG", quality=88)
            jpg = buf.getvalue()

    name = f"{n['index']}.glb"
    write_glb(os.path.join(OUT, name), local, uv, jpg)
    xyz = p
    return {"file": name, "min": xyz.min(0).tolist(), "max": xyz.max(0).tolist(), "vertices": int(vc)}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--tex", type=int, default=1024, help="max texture edge in px (0 = keep original 2048)")
    ap.add_argument("--workers", type=int, default=16)
    args = ap.parse_args()

    aoi = json.load(open(os.path.join(ROOT, "aoi.json")))
    cx, cy = aoi["center_utm"]
    s = RemoteSLPK()
    print("walking node tree…")
    leaves = find_leaves(s, aoi["bbox_utm"])
    print(f"{len(leaves)} leaf nodes intersect the AOI")

    done = 0
    with ThreadPoolExecutor(args.workers) as ex:
        for _ in ex.map(lambda n: fetch_raw(s, n), leaves):
            done += 1
            if done % 50 == 0 or done == len(leaves):
                print(f"  downloaded {done}/{len(leaves)}")

    # ground reference: robust low percentile of node bottoms (mesh has noisy spikes)
    base_h = float(np.floor(np.percentile([n["obb"]["center"][2] - n["obb"]["halfSize"][2] for n in leaves], 5)))
    os.makedirs(OUT, exist_ok=True)
    for f in os.listdir(OUT):
        if f.endswith(".glb"):
            os.remove(os.path.join(OUT, f))
    with ThreadPoolExecutor(8) as ex:
        tiles = [t for t in ex.map(lambda n: convert(n, cx, cy, base_h, args.tex), leaves) if t]

    manifest = {
        "name": aoi["name"], "crs": aoi["crs"], "center_utm": [cx, cy], "base_height": base_h,
        "bbox_utm": aoi["bbox_utm"], "attribution": aoi["attribution"],
        "axes": "x=east, y=up (minus base_height), z=-north; metres relative to center_utm",
        "tiles": tiles,
    }
    json.dump(manifest, open(os.path.join(OUT, "manifest.json"), "w"), indent=1)
    size = sum(os.path.getsize(os.path.join(OUT, t["file"])) for t in tiles)
    print(f"wrote {len(tiles)} glb tiles ({size / 1e6:.0f} MB), base height {base_h} m")


if __name__ == "__main__":
    main()
