import json, sys, os, collections
sys.path.insert(0, os.path.dirname(__file__))
from slpk_remote import RemoteSLPK
import numpy as np

aoi = json.load(open("aoi.json"))
x0, y0, x1, y1 = aoi["bbox_utm"]
s = RemoteSLPK()
NPP = 64
pages = {}
def node(i):
    p = i // NPP
    if p not in pages:
        pages[p] = json.loads(s.read(f"nodepages/{p}.json.gz"))["nodes"]
    return pages[p][i % NPP]

def hits(n):
    c = n["obb"]["center"]; r = np.linalg.norm(n["obb"]["halfSize"])
    return c[0] + r >= x0 and c[0] - r <= x1 and c[1] + r >= y0 and c[1] - r <= y1

levels = collections.defaultdict(lambda: [0, 0, 0, []])
frontier = [(0, 0)]
while frontier:
    i, d = frontier.pop()
    n = node(i)
    if not hits(n): continue
    L = levels[d]
    L[0] += 1
    if "mesh" in n:
        r = n["mesh"]["geometry"]["resource"]
        for nm in (f"nodes/{r}/geometries/0.bin.gz", f"nodes/{r}/geometries/1.bin.gz", f"nodes/{r}/textures/0.jpg"):
            pass
        L[1] += s.index.get(f"nodes/{r}/geometries/1.bin.gz", (0, 0))[1]
        L[2] += s.index.get(f"nodes/{r}/textures/0.jpg", (0, 0))[1]
        if len(L[3]) < 2: L[3].append({k: n[k] for k in n if k != "children"} | {"nchildren": len(n.get("children", []))})
    for c in n.get("children", []): frontier.append((c, d + 1))
print("nodepages fetched:", len(pages))
for d in sorted(levels):
    cnt, g, t, ex = levels[d]
    print(f"depth {d:2d}: {cnt:5d} nodes  draco {g/1e6:8.1f} MB  tex {t/1e6:8.1f} MB  halfSize~{ex[0]['obb']['halfSize'] if ex else '-'}")
print(json.dumps(levels[max(levels)][3][0], indent=1))
print(json.dumps(levels[max(levels)-3][3][0], indent=1))
