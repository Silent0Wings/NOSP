#!/usr/bin/env python3
"""
Idea 98 (the occlusion mesh on one real model): picks the model before any run (plan section 3, owner round 49 item 6).
Objaverse 1.0 objects with a CC0 or CC-BY licence, tagged as a single object (idea 78's organic terms) and 200k to 300k
triangles, are listed in the order of seed 20261249 with tools/meshes/fetch_objaverse.py (called, never edited: only its
CATEGORIES table is rebound here). At most 10 are fetched, one at a time; each is converted to a triangle .obj and its
closed share is read from idea 79's tool (--mode prepare, topology.json; the share does not depend on the geometry
arguments). The first with a closed share of at least 50 % is the model. Every candidate tried is written to
configs/model_selection.json with its uid, licence, author, url, triangles, closed share and sha256.

Run with the Objaverse venv (as tools/meshes/README.md), never tools/training/.venv:
  build/objaverse_venv/Scripts/python.exe -I -B playground/98_occlusion_real_model/scripts/select_model.py [--dry-run]
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any, Dict, List

REPO = Path(__file__).resolve().parents[3]
IDEA = Path(__file__).resolve().parents[1]
OUT = REPO / "external" / "downloads" / "objaverse_98"
CACHE = REPO / "external" / "downloads" / "objaverse" / "cache"  # the metadata shards already fetched for idea 78
X79 = REPO / "build-variants" / "x79" / "bin" / "nosp_x79_buckets.exe"
SEED = 20261249
LOW, HIGH = 200_000, 300_000
MAX_FETCH = 10
MIN_CLOSED_SHARE = 0.5
# Idea 79's buckets.json geometry, with a placeholder rig: topology.json counts closed triangles before any geometry.
X79_GEOMETRY = ["--target", "0,0,0", "--shell-distances", "2,4,8", "--directions", "32", "--max-group", "64",
                "--margin", "0.01", "--bucket", "4", "--bins", "16", "--ct", "1", "--ci", "1.2"]


def _fetch_module() -> Any:
    spec = importlib.util.spec_from_file_location("fetch_objaverse", REPO / "tools" / "meshes" / "fetch_objaverse.py")
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules["fetch_objaverse"] = module
    spec.loader.exec_module(module)
    organic_terms = module.CATEGORIES["organic"][0]
    module.CATEGORIES = {"single": (organic_terms, LOW, HIGH)}  # the rebinding: one category, this idea's range
    return module


def closed_share(obj: Path) -> Dict[str, Any]:
    """Idea 79's tool's topology of `obj`: triangles, closed triangles and their share."""
    with tempfile.TemporaryDirectory() as tmp:
        proc = subprocess.run([str(X79), "--mode", "prepare", "--out-dir", tmp, "--mesh", str(obj), *X79_GEOMETRY],
                              capture_output=True, text=True)
        topo = Path(tmp) / "topology.json"
        if proc.returncode != 0 or not topo.is_file():
            return {"error": f"idea 79's tool exit {proc.returncode}: {proc.stderr.strip()[-300:]}"}
        t = json.loads(topo.read_text(encoding="utf-8"))
    tri, closed = int(t["triangles"]), int(t["closed_triangles"])
    return {"triangles": tri, "closed_triangles": closed, "closed_share": closed / tri if tri else 0.0}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--max-shards", type=int, default=40, help="metadata shards to read at most (about 20 MB each)")
    ap.add_argument("--dry-run", action="store_true", help="list the candidates; download no mesh")
    args = ap.parse_args()
    if not X79.is_file():
        print(f"{X79} is missing", file=sys.stderr)
        return 2
    FA = _fetch_module()
    import objaverse

    if objaverse.__version__ != FA.OBJAVERSE_VERSION:
        print(f"objaverse {objaverse.__version__} is not the tested {FA.OBJAVERSE_VERSION}", file=sys.stderr)
        return 2
    objaverse.BASE_PATH = str(CACHE)
    objaverse._VERSIONED_PATH = str(CACHE)
    paths = objaverse._load_object_paths()
    records: Dict[str, Any] = {}
    pool: List[str] = []
    shards: List[str] = []
    for shard in FA.seeded_shards(paths, SEED)[:args.max_shards]:
        shards.append(shard)
        if FA.free_gb(REPO) < FA.MIN_FREE_GB:
            print(f"stopped: under {FA.MIN_FREE_GB} GB free", file=sys.stderr)
            return 3
        records.update(objaverse.load_annotations([u for u, p in paths.items() if FA.shard_of(p) == shard]))
        pool = FA.pick_candidates(records, SEED)["single"]
        print(f"shard {shard}: {len(pool)} candidates", flush=True)
        if len(pool) >= MAX_FETCH:
            break
    if args.dry_run:
        # The candidate order as the run saw it (audit S2): the shards read and the first MAX_FETCH uids, written beside
        # the selection record so the "first in the order of seed 20261249" can be checked.
        listed = [{"uid": uid, "faceCount": records[uid].get("faceCount"), "license": records[uid].get("license"),
                   "name": records[uid].get("name")} for uid in pool[:MAX_FETCH]]
        for c in listed:
            print(f"{c['uid']} {c['faceCount']:>7d} {c['license']:4s} {c['name']}")
        (IDEA / "configs" / "model_pool.json").write_text(json.dumps({"seed": SEED, "shards_read": shards, "pool_size": len(pool),
                                                                    "first": listed}, indent=1) + chr(10),
                                                          encoding="utf-8")
        return 0
    tried: List[Dict[str, Any]] = []
    chosen = None
    for uid in pool[:MAX_FETCH]:
        got = objaverse.load_objects([uid], download_processes=1)
        if uid not in got:
            tried.append({"uid": uid, "rejected": "not downloaded"})
            continue
        glb = Path(got[uid])
        vertices, faces, problem = FA.convert(glb, "single")
        glb_sha = FA.sha256_file(glb)
        os.remove(glb)
        if problem:
            tried.append({"uid": uid, "glb_sha256": glb_sha, "rejected": problem})
            print(f"{uid}: rejected, {problem}", flush=True)
            continue
        obj = OUT / "meshes" / f"single_{uid}.obj"
        FA.write_obj(obj, vertices, faces)
        entry = FA.entry_of(uid, records[uid], "single", obj, glb_sha, len(faces))
        entry["path"] = obj.relative_to(REPO).as_posix()
        entry.update(closed_share(obj))
        tried.append(entry)
        print(f"{uid}: {len(faces)} triangles, closed share {entry.get('closed_share', 'n/a')}", flush=True)
        if float(entry.get("closed_share", 0.0)) >= MIN_CLOSED_SHARE:
            chosen = entry
            break
        obj.unlink()  # not the model; only the chosen file is kept
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "ATTRIBUTION.md").write_text(FA.attribution_text([chosen] if chosen else []), encoding="utf-8")
    selection = {"seed": SEED, "triangles": [LOW, HIGH], "terms": list(FA.CATEGORIES["single"][0]),
                 "min_closed_share": MIN_CLOSED_SHARE, "max_fetch": MAX_FETCH, "tried": tried, "chosen": chosen}
    (IDEA / "configs" / "model_selection.json").write_text(json.dumps(selection, indent=1) + "\n", encoding="utf-8")
    print("chosen: " + (f"{chosen['uid']} ({chosen['triangles']} triangles, closed share {chosen['closed_share']:.4f})"
                        if chosen else f"none of {len(tried)}"))
    return 0 if chosen else 1


if __name__ == "__main__":
    sys.exit(main())
