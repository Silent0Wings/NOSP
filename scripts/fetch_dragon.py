#!/usr/bin/env python3
"""Fetch the Stanford Dragon and write it as OBJ meshes under external/3d/.

Run from anywhere:  python scripts/fetch_dragon.py [--levels 3 4] [--tarball PATH]

Source: the npm package `stanford-dragon@1.1.1` (hughsk/stanford-dragon), which
ships the Stanford 3D Scanning Repository's vrip reconstructions as ASCII PLY:

  level 1  dragon_vrip.ply.gz       437,645 vertices / 871,414 faces (original)
  level 2  dragon_vrip_res2.ply.gz  100,250 / 202,520
  level 3  dragon_vrip_res3.ply.gz   22,998 /  47,794
  level 4  dragon_vrip_res4.ply.gz    5,205 /  11,102

The npm `postinstall` step (which needs three more npm packages) only converts
these PLY files into JavaScript; this script reads the PLY files straight from the
tarball instead, so neither Node nor `npm install` is required.

Output: external/3d/dragon_res<N>.obj.txt, the same layout as bunny.obj.txt:
`v` and `f` records only, triangular faces, 1-based indices, LF endings, and the
`.obj.txt` extension (`.gitignore` excludes `*.obj`, which are MSVC object files).
`external/` is git-ignored, so the mesh must be re-fetchable; every input is pinned
by SHA-256 and a mismatch is a hard failure. The conversion is deterministic.
"""

from __future__ import annotations

import argparse
import gzip
import hashlib
import io
import sys
import tarfile
import urllib.request
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
OUT_DIR = REPO_ROOT / "external" / "3d"

TARBALL_URL = "https://registry.npmjs.org/stanford-dragon/-/stanford-dragon-1.1.1.tgz"
TARBALL_SHA256 = "31851a830b29c8438dfff5eff5534c0f843b69d087af36b8aab2db013ee14839"

# level -> (member inside the tarball, sha256 of the .ply.gz, vertices, faces)
LEVELS = {
    1: ("package/models/dragon_vrip.ply.gz",
        "25ce741c3e264ebf28180a6277c5c60df2b48817edccefc3a3ff09017733e1fc", 437645, 871414),
    2: ("package/models/dragon_vrip_res2.ply.gz",
        "c2ce8bd94d038d850ad23d2a5eef3e03f8333bb4023f08896f96a7b1d2e208cc", 100250, 202520),
    3: ("package/models/dragon_vrip_res3.ply.gz",
        "c1edd86f1e3deb12a1d360a3f8d052c063adffbd91596710be52b50937ca5e47", 22998, 47794),
    4: ("package/models/dragon_vrip_res4.ply.gz",
        "6a2c7e3d1df05cd4d1507130563aa12b0c1d6cd97a3d7d33c00d24c733affeef", 5205, 11102),
}


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def load_tarball(path: Path | None) -> bytes:
    if path is not None:
        data = path.read_bytes()
    else:
        print(f"downloading {TARBALL_URL}")
        with urllib.request.urlopen(TARBALL_URL, timeout=120) as resp:
            data = resp.read()
    if sha256(data) != TARBALL_SHA256:
        sys.exit(f"tarball SHA-256 mismatch: expected {TARBALL_SHA256}, got {sha256(data)}")
    return data


def ply_to_obj(ply_text: str, vertices: int, faces: int) -> str:
    lines = ply_text.split("\n")
    header_end = lines.index("end_header")
    header = lines[:header_end]
    if "format ascii 1.0" not in header:
        sys.exit("expected an ASCII PLY")
    body = lines[header_end + 1:]
    out = [f"# Stanford Dragon (vrip), converted by scripts/fetch_dragon.py",
           f"# vertex count = {vertices}",
           f"# face count = {faces}"]
    for row in body[:vertices]:
        x, y, z = row.split()[:3]
        out.append(f"v {x} {y} {z}")
    for row in body[vertices:vertices + faces]:
        parts = row.split()
        if parts[0] != "3":
            sys.exit(f"non-triangular face: {row!r}")
        a, b, c = (int(i) + 1 for i in parts[1:4])
        out.append(f"f {a} {b} {c}")
    if len(out) != 3 + vertices + faces:
        sys.exit("vertex/face count does not match the PLY header")
    return "\n".join(out) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--levels", type=int, nargs="+", default=[3, 4], choices=sorted(LEVELS),
                        help="decimation levels to write (default: 3 4)")
    parser.add_argument("--tarball", type=Path, default=None,
                        help="use an already-downloaded stanford-dragon-1.1.1.tgz")
    args = parser.parse_args()

    data = load_tarball(args.tarball)
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    with tarfile.open(fileobj=io.BytesIO(data), mode="r:gz") as tar:
        for level in sorted(set(args.levels)):
            member, digest, vertices, faces = LEVELS[level]
            fileobj = tar.extractfile(member)
            if fileobj is None:
                sys.exit(f"{member} missing from the tarball")
            gz = fileobj.read()
            if sha256(gz) != digest:
                sys.exit(f"{member}: SHA-256 mismatch: expected {digest}, got {sha256(gz)}")
            obj = ply_to_obj(gzip.decompress(gz).decode("ascii"), vertices, faces)
            out = OUT_DIR / f"dragon_res{level}.obj.txt"
            out.write_bytes(obj.encode("ascii"))
            print(f"wrote {out.relative_to(REPO_ROOT)}  ({vertices} vertices, {faces} faces, "
                  f"sha256 {sha256(obj.encode('ascii'))})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
