"""
Idea 191: rebuilds the 26 timing commands of winner 81's full run, which kept no command log.

Run once by the main session:
    python -B playground/191_root_bvh_time_wider_turbo_confirm/scripts/make_commands.py

Reads only: winning_ideas/81_root_bvh_time_wider/configs/sweep.json, winning_ideas/_output/81_root_bvh_time_wider/full
(state.json, verdict.json, 03_time/<mesh>/timing.csv, the 02_picks and 03_time files) and the 26 poses files named in
state.json. Writes only configs/commands_from_81.json of this idea. Standard library only: no tool run, no torch,
no numpy, no import of any other idea.

The argument list follows playground/81_root_bvh_time_wider/scripts/sweep_core.py, time_stage (the tool call at lines
206 to 209), and the order follows the same stage's sort key: triangles, then rays. Absolute paths are written with the
tokens {REPO}, {SRC} and {OUT}. Each rebuilt command is checked against lines 4 and 5 of the frozen timing.csv of its mesh.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any, Dict, List

IDEA = Path(__file__).resolve().parents[1]
REPO = IDEA.parents[1]
WINNER = REPO / "winning_ideas" / "81_root_bvh_time_wider"
SRC = REPO / "winning_ideas" / "_output" / "81_root_bvh_time_wider" / "full"
OUT_FILE = IDEA / "configs" / "commands_from_81.json"
TOOL_REL = "build-variants/x80/bin/nosp_x80_timer.exe"
MANIFEST = WINNER / "MANIFEST.sha256"  # 81's winning_ideas manifest: `sha256  path relative to winning_ideas/`
OUT_PREFIX = "_output/81_root_bvh_time_wider/full/"


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def tokenize(path_text: str) -> str:
    """An absolute path under the repository, with the repository root replaced by {REPO}."""
    fwd = str(path_text).replace("\\", "/")
    root = str(REPO).replace("\\", "/")
    if not fwd.startswith(root + "/"):
        raise SystemExit(f"not under the repository: {path_text}")
    return "{REPO}" + fwd[len(root):]


def header_values(line: str) -> Dict[str, str]:
    """`# rays=64 warmup=20 ...` -> {rays: 64, warmup: 20, ...}."""
    out: Dict[str, str] = {}
    for tok in line[2:].split():
        if "=" in tok:
            k, v = tok.split("=", 1)
            out[k] = v
    return out


def load_manifest() -> Dict[str, str]:
    out: Dict[str, str] = {}
    for line in MANIFEST.read_text(encoding="utf-8").splitlines():
        if line.strip():
            digest, rel = line.split(maxsplit=1)
            out[rel.strip()] = digest.strip()
    return out


def check_manifest(manifest: Dict[str, str], key: str, path: Path) -> None:
    """Stop unless the file's sha256 is the one 81's manifest records under this key."""
    want = manifest.get(key)
    if want is None:
        raise SystemExit(f"not in 81's MANIFEST.sha256: {key}")
    if sha256_file(path) != want:
        raise SystemExit(f"{key} does not match 81's MANIFEST.sha256")


def main() -> None:
    manifest = load_manifest()
    check_manifest(manifest, "81_root_bvh_time_wider/configs/sweep.json", WINNER / "configs" / "sweep.json")
    for name in ("state.json", "verdict.json", "04_score/scores.json"):
        check_manifest(manifest, OUT_PREFIX + name, SRC / name)
    cfg = json.loads((WINNER / "configs" / "sweep.json").read_text(encoding="utf-8"))
    state = json.loads((SRC / "state.json").read_text(encoding="utf-8"))
    verdict_text = (SRC / "verdict.json").read_text(encoding="utf-8")
    verdict = json.loads(verdict_text)
    key_metrics = verdict["key_metrics"]
    picked = state["stages"]["picks"]["outputs"]["picked"]
    measured = state["stages"]["time"]["outputs"]["measured"]

    tool_path = REPO / TOOL_REL
    tool_sha = sha256_file(tool_path)
    if tool_sha != cfg["pins"][TOOL_REL]:
        raise SystemExit("the tool's sha256 differs from the pin in sweep.json")
    bins = list((verdict.get("provenance") or {}).get("binaries", [])) + list(verdict.get("binaries", []))
    if not any(b.get("path") == TOOL_REL and b.get("sha256") == tool_sha for b in bins):
        raise SystemExit("the tool's sha256 is not in 81's verdict provenance for " + TOOL_REL)

    units = list(cfg["units"])
    order = sorted(units, key=lambda u: (cfg["meshes"][cfg["units"][u]["mesh"]]["triangles"],
                                         cfg["units"][u]["rays"]))
    time_entries: List[Dict[str, Any]] = []
    meshes_out: Dict[str, Any] = {}
    poses_out: Dict[str, Any] = {}
    picks_out: Dict[str, Any] = {}
    frozen_seconds: Dict[str, float] = {}
    frozen_files: List[str] = []

    for unit_name in order:
        unit = cfg["units"][unit_name]
        mesh = unit["mesh"]
        if unit_name != mesh:
            raise SystemExit(f"{unit_name}: unit names are the meshes in 81's sweep (no settings)")
        m = cfg["meshes"][mesh]
        rays, seed = int(unit["rays"]), int(unit["seed"])
        tri = int(m["triangles"])

        mesh_path = REPO / m["path"]
        if not mesh_path.is_file() or sha256_file(mesh_path) != m["sha256"]:
            raise SystemExit(f"{mesh}: mesh missing or not matching sweep.json")

        pick = picked[mesh]
        poses_path = Path(pick["poses"])
        if not poses_path.is_file():
            raise SystemExit(f"{mesh}: poses file missing: {pick['poses']}")
        poses_token = tokenize(pick["poses"])

        frozen_timing = SRC / "03_time" / mesh / "timing.csv"
        lines = frozen_timing.read_text(encoding="utf-8").splitlines()
        if not lines[3].startswith("# rays=") or not lines[4].startswith("# power_start="):
            raise SystemExit(f"{mesh}: frozen timing.csv lines 4 and 5 are not the header")
        hv = header_values(lines[3])
        for key, want in (("rays", rays), ("warmup", cfg["warmup"]), ("repeats", cfg["repeats"]),
                          ("bucket", cfg["bucket"]), ("bins", cfg["bins"]), ("order_seed", seed)):
            if hv.get(key) != str(want):
                raise SystemExit(f"{mesh}: frozen header {key}={hv.get(key)} differs from {want}")
        for key in ("ct", "ci"):
            if float(hv.get(key, "nan")) != float(cfg[key]):
                raise SystemExit(f"{mesh}: frozen header {key}={hv.get(key)} differs from {cfg[key]}")

        sec = float(measured[mesh]["seconds"])
        if abs(float(key_metrics[f"seconds_{mesh}"]) - sec) > 1e-9:
            raise SystemExit(f"{mesh}: state.json seconds differ from verdict.json key_metrics")
        if int(measured[mesh]["repeats"]) != int(cfg["repeats"]):
            raise SystemExit(f"{mesh}: frozen repeats differ from sweep.json")

        args: List[str] = [
            "{REPO}/" + TOOL_REL,
            "--poses", poses_token,
            "--arms", f"{{SRC}}/03_time/{mesh}/arms.csv",
            "--out", "{OUT}",
            "--mesh", "{REPO}/" + m["path"],
            "--rays", str(rays),
            "--bucket", str(cfg["bucket"]),
            "--bins", str(cfg["bins"]),
            "--ct", str(cfg["ct"]),
            "--ci", str(cfg["ci"]),
            "--warmup", str(cfg["warmup"]),
            "--repeats", str(cfg["repeats"]),
            "--order-seed", str(seed),
        ]
        time_entries.append({"key": unit_name, "mesh": mesh, "seed": seed, "rays": rays, "triangles": tri,
                             "frozen_seconds": sec, "frozen_header": [lines[3], lines[4]], "args": args})
        meshes_out[mesh] = {"path": "{REPO}/" + m["path"], "sha256": m["sha256"], "triangles": tri}
        poses_out[mesh] = {"path": poses_token, "sha256": sha256_file(poses_path)}
        picks_out[mesh] = {"dir": f"02_picks/{mesh}", "knn": pick["knn"],
                           "fit_predict_ms_per_view": pick["fit_predict_ms_per_view"],
                           "rejected_picks": pick["rejected_picks"], "recorded_ratio": pick["recorded_ratio"]}
        frozen_seconds[unit_name] = sec
        for rel in (f"02_picks/{mesh}/picks.npz", f"03_time/{mesh}/arms.csv", f"03_time/{mesh}/timing.csv"):
            check_manifest(manifest, OUT_PREFIX + rel, SRC / rel)
            frozen_files.append(rel)

    frozen_files.extend(["state.json", "verdict.json", "04_score/scores.json"])  # re-checked by the flow at run time
    doc = {
        "_about": ("Idea 191: the 26 timing commands of winner 81's full run, rebuilt because 81 kept no command log. "
                   "Written by scripts/make_commands.py; never edited by hand. Each command follows sweep_core.time_stage "
                   "of playground/81 and was checked against lines 4 and 5 of its mesh's frozen timing.csv."),
        "tokens": {"{REPO}": "the repository root", "{SRC}": "winning_ideas/_output/81_root_bvh_time_wider/full",
                   "{OUT}": "the run's 03_time/<unit>/timing.csv (replaced by the flow)"},
        "tool": TOOL_REL,
        "tool_sha256_now": tool_sha,
        "tool_sha256_in_81_verdict": [tool_sha],
        "order": "triangles, then rays (sweep_core.time_stage)",
        "time": time_entries,
        "meshes": meshes_out,
        "poses": poses_out,
        "picks": picks_out,
        "frozen_src_files": frozen_files,
        "frozen_seconds": frozen_seconds,
    }
    OUT_FILE.write_text(json.dumps(doc, indent=1) + "\n", encoding="utf-8")
    print(f"wrote {len(time_entries)} timing commands to {OUT_FILE}")


if __name__ == "__main__":
    main()
