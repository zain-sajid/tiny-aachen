import struct, sys, requests
URL = "https://www.opengeodata.nrw.de/produkte/geobasis/lusat/akt/3dmesh/3dmesh/Mesh_AC1443T12_nw_2025.slpk"
S = requests.Session()
def rng(a, b):
    r = S.get(URL, headers={"Range": f"bytes={a}-{b}"}); r.raise_for_status()
    return r.content
size = int(S.head(URL).headers["Content-Length"])
tail = rng(size - 65536, size - 1)
i = tail.rfind(b"PK\x05\x06"); print("EOCD at", i)
j = tail.rfind(b"PK\x06\x07"); print("zip64 locator at", j)
z64off = struct.unpack("<Q", tail[j+8:j+16])[0]
z = rng(z64off, z64off + 55)
assert z[:4] == b"PK\x06\x06"
n_entries, cd_size, cd_off = struct.unpack("<QQQ", z[32:56])
print("entries", n_entries, "cd_size MB", cd_size / 1e6, "cd_off", cd_off)
cdtail = rng(cd_off + cd_size - 200000, cd_off + cd_size - 1)
p = 0
while True:
    p = cdtail.find(b"PK\x01\x02", p)
    if p < 0: break
    nlen, elen, clen = struct.unpack("<HHH", cdtail[p+28:p+34])
    name = cdtail[p+46:p+46+nlen].decode(errors="replace")
    if not name.startswith("nodes/"): print("tail entry:", name)
    p += 4
head = rng(cd_off, cd_off + 4000)
p = 0
for _ in range(15):
    p = head.find(b"PK\x01\x02", p)
    nlen = struct.unpack("<H", head[p+28:p+30])[0]
    print("head entry:", head[p+46:p+46+nlen].decode()); p += 4
