#!/usr/bin/env python3
"""
Fetches a fixed number of test meshes per category from Objaverse 1.0 and converts them to plain OBJ.

  <out>/meshes/<category>_<uid>.obj    triangles only (v and f lines), no materials
  <out>/manifest.json                  uid, licence, author, url, triangle count and sha256 of each mesh
  <out>/ATTRIBUTION.md                 the credit every CC-BY mesh requires
  <out>/cache/                         Objaverse's metadata and the GLB downloads

Objaverse 1.0 (the Sketchfab part of Objaverse-XL) is used because its metadata gives each object's licence,
triangle count and tags before anything is downloaded. Only CC0 and CC-BY objects are taken. Selection is
deterministic for a given seed, so the same command picks the same meshes. A run resumes: meshes already in the
manifest are kept. Only GLB files are read, and no downloaded file is ever executed.

Run it with its own venv, never tools/training/.venv; -I keeps the current folder off the import path:
  py -m venv build/objaverse_venv
  build/objaverse_venv/Scripts/python.exe -m pip install objaverse==0.1.7 trimesh==4.12.2
  build/objaverse_venv/Scripts/python.exe -I -B tools/meshes/fetch_objaverse.py --per-category 4 [--dry-run]
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import random
import shutil
import sys
from pathlib import Path
from typing import Any, Dict, Iterable, List, Mapping, Optional, Sequence, Tuple

REPO = Path(__file__).resolve().parents[2]
DEFAULT_OUT = REPO / "external" / "downloads" / "objaverse"
OBJAVERSE_VERSION = "0.1.7"  # _load_object_paths and _VERSIONED_PATH are private: re-check them on any upgrade

ALLOWED_LICENCES = ("cc0", "by")
MIN_FREE_GB = 5

# name -> (terms matched against tags, categories and title; minimum triangles; maximum triangles). A mesh joins the
# first category that matches, in this order. An uneven-detail scene cannot be found by tag, so it is not listed.
CATEGORIES: Dict[str, Tuple[Tuple[str, ...], int, int]] = {
    "lowpoly": (("lowpoly", "low-poly", "low_poly"), 200, 5000),
    "interior": (("interior", "room", "livingroom", "bedroom", "kitchen", "corridor"), 2000, 100000),
    "clutter": (("city", "town", "village", "street", "market", "warehouse", "junkyard"), 2000, 100000),
    "thin": (("tree", "plant", "fence", "bicycle", "scaffold", "wire"), 2000, 100000),
    "architecture": (("building", "architecture", "house", "castle", "church", "temple"), 2000, 100000),
    "organic": (("character", "creature", "animal", "statue", "sculpture", "scan"), 2000, 100000),
}


def terms_of(record: Mapping[str, Any]) -> List[str]:
    """Lower-case tag and category names, and the words of the title."""
    names = [str(t.get("name", "")) for t in record.get("tags") or []]
    names += [str(c.get("name", "")) for c in record.get("categories") or []]
    names += str(record.get("name", "")).replace("_", " ").split()
    return [n.lower() for n in names if n]


def category_of(record: Mapping[str, Any]) -> Optional[str]:
    """The first category with a matching term, or None. A term matches a whole tag or word."""
    terms = set(terms_of(record))
    for name, (wanted, _, _) in CATEGORIES.items():
        if terms.intersection(wanted):
            return name
    return None


def eligible(record: Mapping[str, Any], category: str) -> bool:
    """Open licence, not age-restricted, and a triangle count the category allows."""
    if record.get("license") not in ALLOWED_LICENCES or record.get("isAgeRestricted"):
        return False
    _, low, high = CATEGORIES[category]
    count = record.get("faceCount")
    return isinstance(count, int) and low <= count <= high


def shard_of(path: str) -> str:
    """'glbs/000-012/abc.glb' -> '000-012'."""
    return path.split("/")[1]


def seeded_shards(paths: Mapping[str, str], seed: int) -> List[str]:
    """Every metadata shard, in an order that depends only on the seed."""
    shards = sorted({shard_of(p) for p in paths.values()})
    random.Random(seed).shuffle(shards)
    return shards


def pick_candidates(records: Mapping[str, Mapping[str, Any]], seed: int) -> Dict[str, List[str]]:
    """category -> eligible uids, in an order that depends only on the seed."""
    out: Dict[str, List[str]] = {name: [] for name in CATEGORIES}
    for uid in sorted(records):
        category = category_of(records[uid])
        if category is not None and eligible(records[uid], category):
            out[category].append(uid)
    rng = random.Random(seed)
    for uids in out.values():
        rng.shuffle(uids)
    return out


def mesh_problem(vertices: Any, faces: Any, category: str) -> Optional[str]:
    """Why a converted mesh is unusable, or None. The triangle count is the converted one, not the metadata's."""
    import numpy as np

    v, f = np.asarray(vertices, np.float64), np.asarray(faces, np.int64)
    if v.ndim != 2 or v.shape[1:] != (3,) or f.ndim != 2 or f.shape[1:] != (3,) or len(v) == 0 or len(f) == 0:
        return "no triangles"
    if not np.isfinite(v).all():
        return "non-finite vertices"
    if f.min() < 0 or f.max() >= len(v):
        return "face index out of range"
    _, low, high = CATEGORIES[category]
    if not low <= len(f) <= high:
        return f"{len(f)} triangles is outside {low}-{high}"
    extent = np.sort(v.max(axis=0) - v.min(axis=0))
    if extent[1] <= 0.0:
        return "flat to a line"
    area = np.linalg.norm(np.cross(v[f[:, 1]] - v[f[:, 0]], v[f[:, 2]] - v[f[:, 0]]), axis=1)
    if float((area <= 0.0).mean()) > 0.5:
        return "more than half of the triangles have no area"
    return None


def write_obj(path: Path, vertices: Any, faces: Any) -> None:
    """Triangles only, LF line ends, so the bytes and the sha256 do not depend on the platform."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="ascii", newline="\n") as out:
        for x, y, z in vertices:
            out.write(f"v {float(x):.9g} {float(y):.9g} {float(z):.9g}\n")
        for a, b, c in faces:
            out.write(f"f {int(a) + 1} {int(b) + 1} {int(c) + 1}\n")


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def attribution_text(entries: Iterable[Mapping[str, Any]]) -> str:
    lines = ["# Objaverse mesh attribution", "", "Meshes from Objaverse 1.0 (Sketchfab), converted to triangles-only OBJ.", ""]
    for e in sorted(entries, key=lambda x: x["file"]):
        lines.append(f"- `{e['file']}`: \"{e['title']}\" by {e['author']} ({e['author_url']}), {e['url']}, licence {e['license']}.")
    return "\n".join(lines) + "\n"


def load_manifest(path: Path) -> List[Dict[str, Any]]:
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else []


def save_outputs(out: Path, entries: Sequence[Mapping[str, Any]]) -> None:
    out.mkdir(parents=True, exist_ok=True)
    with open(out / "manifest.json", "w", encoding="utf-8", newline="\n") as f:
        json.dump(list(entries), f, indent=1, sort_keys=True)
        f.write("\n")
    with open(out / "ATTRIBUTION.md", "w", encoding="utf-8", newline="\n") as f:
        f.write(attribution_text(entries))


def free_gb(path: Path) -> float:
    return shutil.disk_usage(path).free / (1 << 30)


def convert(glb: Path, category: str) -> Tuple[Optional[Any], Optional[Any], Optional[str]]:
    """(vertices, faces, None), or (None, None, why it was rejected)."""
    import trimesh

    try:
        mesh = trimesh.load(str(glb), force="mesh", process=False)
        vertices, faces = mesh.vertices, mesh.faces
    except Exception as exc:  # any malformed download is a rejected candidate, not a crash
        return None, None, f"conversion failed: {type(exc).__name__}"
    problem = mesh_problem(vertices, faces, category)
    return (None, None, problem) if problem else (vertices, faces, None)


def entry_of(uid: str, record: Mapping[str, Any], category: str, obj: Path, glb_sha: str, triangles: int) -> Dict[str, Any]:
    user = record.get("user") or {}
    return {"uid": uid, "category": category, "file": obj.name, "title": str(record.get("name", "")),
            "license": record.get("license"), "author": str(user.get("displayName") or user.get("username") or "unknown"),
            "author_url": str(user.get("profileUrl", "")), "url": str(record.get("viewerUrl", "")),
            "triangles": int(triangles), "obj_sha256": sha256_file(obj), "glb_sha256": glb_sha}


def main(argv: Optional[Sequence[str]] = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--per-category", type=int, default=4, help="meshes to keep in each category")
    ap.add_argument("--categories", nargs="+", choices=sorted(CATEGORIES), default=sorted(CATEGORIES))
    ap.add_argument("--out", type=Path, default=DEFAULT_OUT)
    ap.add_argument("--seed", type=int, default=20261109)
    ap.add_argument("--max-shards", type=int, default=8, help="metadata shards to read at most (about 20 MB each)")
    ap.add_argument("--candidates", type=int, default=5, help="eligible candidates wanted per mesh, to replace rejects")
    ap.add_argument("--dry-run", action="store_true", help="read metadata and list the candidates; download no mesh")
    args = ap.parse_args(argv)

    import objaverse

    if objaverse.__version__ != OBJAVERSE_VERSION:
        print(f"objaverse {objaverse.__version__} is not the tested {OBJAVERSE_VERSION}", file=sys.stderr)
        return 2
    cache = (args.out / "cache").resolve()
    cache.mkdir(parents=True, exist_ok=True)
    objaverse.BASE_PATH = str(cache)
    objaverse._VERSIONED_PATH = str(cache)

    paths = objaverse._load_object_paths()
    wanted = args.per_category * args.candidates
    records: Dict[str, Mapping[str, Any]] = {}
    pool: Dict[str, List[str]] = {}
    for shard in seeded_shards(paths, args.seed)[:args.max_shards]:
        if free_gb(args.out) < MIN_FREE_GB:
            print(f"stopped: under {MIN_FREE_GB} GB free", file=sys.stderr)
            return 3
        records.update(objaverse.load_annotations([u for u, p in paths.items() if shard_of(p) == shard]))
        pool = pick_candidates(records, args.seed)
        print(f"shard {shard}: " + ", ".join(f"{c} {len(pool[c])}" for c in args.categories))
        if all(len(pool[c]) >= wanted for c in args.categories):
            break
    if args.dry_run:
        for category in args.categories:
            for uid in pool[category][:args.per_category]:
                r = records[uid]
                print(f"{category:13s}{uid} {r.get('faceCount'):>7d} {r.get('license'):4s} {r.get('name')}")
        return 0

    entries = load_manifest(args.out / "manifest.json")
    missing = 0
    for category in args.categories:
        have = {e["uid"] for e in entries if e["category"] == category}
        for uid in pool[category]:
            if len(have) >= args.per_category:
                break
            if uid in have:
                continue
            if free_gb(args.out) < MIN_FREE_GB:
                print(f"stopped: under {MIN_FREE_GB} GB free", file=sys.stderr)
                save_outputs(args.out, entries)
                return 3
            got = objaverse.load_objects([uid], download_processes=1)
            if uid not in got:
                print(f"{category} {uid}: not downloaded")
                continue
            glb = Path(got[uid])
            vertices, faces, problem = convert(glb, category)
            glb_sha = sha256_file(glb)
            os.remove(glb)  # the OBJ and its hash are what the runs use
            if problem:
                print(f"{category} {uid}: rejected, {problem}")
                continue
            obj = args.out / "meshes" / f"{category}_{uid}.obj"
            write_obj(obj, vertices, faces)
            entries.append(entry_of(uid, records[uid], category, obj, glb_sha, len(faces)))
            have.add(uid)
            save_outputs(args.out, entries)
            print(f"{category} {uid}: {len(faces)} triangles")
        if len(have) < args.per_category:
            print(f"{category}: only {len(have)} of {args.per_category}; raise --max-shards", file=sys.stderr)
            missing += 1
    save_outputs(args.out, entries)
    print(f"{len(entries)} meshes in {args.out}")
    return 1 if missing else 0


if __name__ == "__main__":
    sys.exit(main())
