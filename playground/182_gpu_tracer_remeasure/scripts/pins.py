"""Idea 182: the pinned files (sha256) and the units of a run.

    python scripts/pins.py --write     write configs/pins.json from the files on disk (after the tool is built)
    python scripts/pins.py             check the files against configs/pins.json and print what is wrong

A unit is one mesh of one winner family (configs/remeasure.json "families"). Every file a unit reads from another
idea (a winner's record, a mesh, a poses file) and the tool itself are pinned; the flow's first stage refuses a run
whose pinned file is missing or changed. Nothing here edits another idea's file.
"""
from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

IDEA = Path(__file__).resolve().parents[1]
REPO = IDEA.parents[1]
CFG_PATH = IDEA / "configs" / "remeasure.json"
PINS_PATH = IDEA / "configs" / "pins.json"


def load_cfg() -> Dict[str, Any]:
    return json.loads(CFG_PATH.read_text(encoding="utf-8"))


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def units(cfg: Dict[str, Any], mode: str) -> List[Dict[str, Any]]:
    """The units of a quick or a full run, in run order. Each: family, mesh, name, mesh_path (None = the tool's own
    SHA-checked bunny), poses or provenance, and the family's record paths resolved for that mesh."""
    out: List[Dict[str, Any]] = []
    fams = cfg["families"]
    for fam in (cfg["quick_families"] if mode == "quick" else list(fams)):
        f = fams[fam]
        if fam == "root":
            if mode == "quick":
                q = f["quick"]
                for mesh, m in q["meshes"].items():
                    out.append({"family": fam, "mesh": mesh, "name": f"root/{mesh}", "mesh_path": m["mesh"], "poses": m["poses"],
                                "picks": f"{q['record']}/02_picks/{mesh}/picks.npz", "timing": f"{q['record']}/03_time/{mesh}/timing.csv",
                                "category": "quick", "recorded_from": "idea 80"})
            else:
                sweep = json.loads((REPO / f["sweep"]).read_text(encoding="utf-8"))
                for mesh, m in sweep["meshes"].items():
                    out.append({"family": fam, "mesh": mesh, "name": f"root/{mesh}", "mesh_path": m["path"], "mesh_sha256": m["sha256"],
                                "poses": f["poses"][str(m["source"])].format(mesh=mesh),
                                "picks": f"{f['record']}/02_picks/{mesh}/picks.npz", "timing": f"{f['record']}/03_time/{mesh}/timing.csv",
                                "category": m.get("category", ""), "triangles": int(m.get("triangles", 0)), "recorded_from": "winner 81"})
        else:
            out.append({"family": fam, "mesh": "bunny", "name": f"{fam}/bunny", "mesh_path": f.get("mesh"),
                        "poses": f.get("poses"), "provenance": f.get("provenance"), "category": "bunny"})
    return out


def pinned_paths(cfg: Dict[str, Any]) -> List[str]:
    """Every repository-relative file the flow reads from outside this idea's folder, quick and full runs together."""
    paths: List[str] = [cfg["tool"]]
    fams = cfg["families"]
    paths += [fams["root"]["sweep"], f"{fams['root']['record']}/04_score/scores.json"]
    for case in cfg["check_cases"].values():
        if isinstance(case, dict):
            paths += [p for p in (case.get("mesh"), case.get("poses")) if p]
    for mode in ("quick", "full"):
        for u in units(cfg, mode):
            paths += [p for p in (u.get("mesh_path"), u.get("poses"), u.get("provenance"), u.get("picks"), u.get("timing")) if p]
    c = fams["classifier"]
    paths += [c["arms_csv"], c["scorer_csv"]]
    for name in ("hybrid61", "hybrid47"):
        h = fams[name]
        for stem in h["stems"].values():
            s = stem.format(seed=h["seed"])
            paths += [f"{h['score_dir']}/{s}.csv", f"{h['score_dir']}/{s}_views.csv"]
    s14 = fams["structure"]
    paths += [s14["sidecar"], s14["schema_py"]]
    seen, ordered = set(), []
    for p in paths:
        if p not in seen:
            seen.add(p)
            ordered.append(p)
    return ordered


def collect(cfg: Dict[str, Any]) -> Dict[str, str]:
    """{path: sha256} of every pinned file that exists ("" for a missing one)."""
    return {p: (sha256_file(REPO / p) if (REPO / p).is_file() else "") for p in pinned_paths(cfg)}


def read_pins() -> Dict[str, str]:
    return json.loads(PINS_PATH.read_text(encoding="utf-8"))["pins"] if PINS_PATH.is_file() else {}


def problems(cfg: Dict[str, Any], pins: Optional[Dict[str, str]] = None, only: Optional[List[str]] = None) -> List[str]:
    """What is wrong: a file that is not pinned, missing, or not the pinned bytes. `only` limits the check to some
    paths (a quick run checks its own inputs)."""
    pins = read_pins() if pins is None else pins
    out: List[str] = []
    for p in (only if only is not None else pinned_paths(cfg)):
        want = pins.get(p, "")
        path = REPO / p
        if not want:
            out.append(f"not pinned yet: {p} (run scripts/pins.py --write)")
        elif not path.is_file():
            out.append(f"pinned file missing: {p}")
        elif sha256_file(path) != want:
            out.append(f"pinned file changed: {p}")
    return out


def mesh_problems(cfg: Dict[str, Any]) -> List[str]:
    """A mesh of winner 81's set must also be the bytes winner 81's own config names."""
    out = []
    for u in units(cfg, "full"):
        want = u.get("mesh_sha256")
        path = REPO / u["mesh_path"] if u.get("mesh_path") else None
        if want and path is not None and path.is_file() and sha256_file(path) != want:
            out.append(f"{u['mesh_path']} is not the mesh winner 81 recorded")
    return out


def main(argv: List[str]) -> int:
    cfg = load_cfg()
    if "--write" in argv:
        pins = collect(cfg)
        missing = [p for p, h in pins.items() if not h]
        PINS_PATH.write_text(json.dumps({"_comment": "sha256 of every file idea 182 reads from outside its folder; written by "
                                                      "scripts/pins.py --write, checked by the flow's first stage and by the tests",
                                         "pins": pins}, indent=1) + "\n", encoding="utf-8")
        print(f"{len(pins)} pins written to {PINS_PATH}; {len(missing)} files missing")
        for p in missing:
            print(f"  missing: {p}")
        return 0
    bad = problems(cfg) + mesh_problems(cfg)
    for line in bad:
        print(line)
    print(f"{len(pinned_paths(cfg))} pinned files, {len(bad)} problems")
    return 1 if bad else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
