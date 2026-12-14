"""Read individual files out of a remote (huge) SLPK via HTTP range requests.

An SLPK is a zip archive (entries stored, files themselves often .gz).
We download the zip central directory once, cache it, and then fetch any
entry with a single range request.
"""
import gzip
import os
import pickle
import struct
import threading

import requests

DEFAULT_URL = (
    "https://www.opengeodata.nrw.de/produkte/geobasis/lusat/akt/3dmesh/3dmesh/"
    "Mesh_AC1443T12_nw_2025.slpk"
)
CACHE_DIR = os.path.join(os.path.dirname(__file__), "..", "data", "cache")


class RemoteSLPK:
    def __init__(self, url=DEFAULT_URL, cache_dir=CACHE_DIR):
        self.url = url
        self.cache_dir = os.path.abspath(cache_dir)
        os.makedirs(self.cache_dir, exist_ok=True)
        self._local = threading.local()
        self.index = self._load_index()

    @property
    def session(self):
        if not hasattr(self._local, "s"):
            self._local.s = requests.Session()
        return self._local.s

    def _range(self, a, b):
        for attempt in range(5):
            try:
                r = self.session.get(self.url, headers={"Range": f"bytes={a}-{b}"}, timeout=120)
                r.raise_for_status()
                if r.status_code != 206:
                    raise RuntimeError("server ignored Range header")
                return r.content
            except (requests.RequestException,) as e:
                if attempt == 4:
                    raise
                print(f"  retry {attempt + 1} for bytes {a}-{b}: {e}")

    # ---- central directory -------------------------------------------------
    def _load_index(self):
        base = os.path.basename(self.url).replace(".slpk", "")
        idx_path = os.path.join(self.cache_dir, base + ".index.pkl")
        if os.path.exists(idx_path):
            with open(idx_path, "rb") as f:
                return pickle.load(f)

        size = int(self.session.head(self.url, timeout=60).headers["Content-Length"])
        tail = self._range(size - 65536, size - 1)
        j = tail.rfind(b"PK\x06\x07")
        z64off = struct.unpack("<Q", tail[j + 8 : j + 16])[0]
        z = self._range(z64off, z64off + 55)
        assert z[:4] == b"PK\x06\x06", "no zip64 EOCD"
        n_entries, cd_size, cd_off = struct.unpack("<QQQ", z[32:56])
        print(f"central directory: {n_entries} entries, {cd_size / 1e6:.0f} MB — downloading once")

        cd = bytearray()
        chunk = 16 * 1024 * 1024
        for a in range(cd_off, cd_off + cd_size, chunk):
            b = min(a + chunk, cd_off + cd_size) - 1
            cd += self._range(a, b)
            print(f"  {len(cd) / cd_size * 100:5.1f}%", end="\r")
        print()

        index = {}
        p = 0
        mv = memoryview(cd)
        while p < len(cd):
            assert mv[p : p + 4] == b"PK\x01\x02", f"bad CD entry at {p}"
            method = struct.unpack_from("<H", cd, p + 10)[0]
            csize, usize = struct.unpack_from("<II", cd, p + 20)
            nlen, elen, clen = struct.unpack_from("<HHH", cd, p + 28)
            lho = struct.unpack_from("<I", cd, p + 42)[0]
            name = bytes(mv[p + 46 : p + 46 + nlen]).decode()
            extra = bytes(mv[p + 46 + nlen : p + 46 + nlen + elen])
            if 0xFFFFFFFF in (csize, usize, lho):
                q = 0
                while q < len(extra):
                    hid, hlen = struct.unpack_from("<HH", extra, q)
                    if hid == 1:
                        vals = extra[q + 4 : q + 4 + hlen]
                        k = 0
                        if usize == 0xFFFFFFFF:
                            usize = struct.unpack_from("<Q", vals, k)[0]; k += 8
                        if csize == 0xFFFFFFFF:
                            csize = struct.unpack_from("<Q", vals, k)[0]; k += 8
                        if lho == 0xFFFFFFFF:
                            lho = struct.unpack_from("<Q", vals, k)[0]; k += 8
                        break
                    q += 4 + hlen
            index[name.lower()] = (lho, csize, method)
            p += 46 + nlen + elen + clen
        with open(idx_path, "wb") as f:
            pickle.dump(index, f, protocol=pickle.HIGHEST_PROTOCOL)
        print(f"indexed {len(index)} entries -> {idx_path}")
        return index

    # ---- entries -----------------------------------------------------------
    def has(self, name):
        return name.lower() in self.index

    def read_raw(self, name):
        lho, csize, method = self.index[name.lower()]
        assert method == 0, f"{name}: zip method {method} unsupported (SLPK entries should be stored)"
        hdr = self._range(lho, lho + 29 + 1024 + csize)
        assert hdr[:4] == b"PK\x03\x04"
        nlen, elen = struct.unpack_from("<HH", hdr, 26)
        start = 30 + nlen + elen
        data = hdr[start : start + csize]
        if len(data) < csize:  # unusually long local extra field
            data = self._range(lho + start, lho + start + csize - 1)
        return data

    def read(self, name):
        """Read an entry, transparently gunzipping *.gz entries."""
        data = self.read_raw(name)
        return gzip.decompress(data) if name.endswith(".gz") else data


if __name__ == "__main__":
    import json

    s = RemoteSLPK()
    names = [n for n in s.index if not n.startswith(("nodes/", "nodepages/"))]
    print("non-node entries:", names)
    for n in names:
        if n.endswith(".json") or n.endswith(".json.gz"):
            print("====", n)
            print(json.dumps(json.loads(s.read(n)), indent=1)[:4000])
