"""
Idea 78 (root split over bvh-index on a wider mesh set): the pure rules of the flow. Arrays in, numbers out.
No binaries, no data, no shell. Plan: .ignore/implementation/plan_root_bvh_wider_meshes.md

    generate_scene        the uneven-detail scene (deterministic; table of section 3)
    write_obj             OBJ with v and f lines, LF endings
    mesh_table            the 24 manifest meshes (configs/meshes.json) plus the generated scene
    project_mesh_seconds  idea 72's linear-in-triangles projection, per component (datagen, tool, panel)
    fixed_arms            best constant over SAH trees and best static root over joined trees, chosen on training rows
    ratio_vs_best_fixed   pooled gated cost / the lower of the two fixed-plane pooled costs on the cap
    category_rollup       per-category means and pass counts
    load_wider_mesh      bar_core.MeshData from this idea's own dataset and poses (mirrors bar_core.load_mesh)

Imports idea 75's root_core by path (appended, never copied). bar_core and the shared helpers are imported lazily.
"""
from __future__ import annotations

import csv
import hashlib
import math
import sys
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

import numpy as np

IDEA = Path(__file__).resolve().parents[1]
_ROOT_CORE_DIR = IDEA.parent / "75_root_split_bvh_index" / "scripts"
if str(_ROOT_CORE_DIR) not in sys.path:
    sys.path.append(str(_ROOT_CORE_DIR))
import root_core as R  # noqa: E402  (idea 75, called and never edited)

PLANES = R.PLANES
DIRECTIONS = 240
SHELLS = 6
VIEWS = DIRECTIONS * SHELLS
UNIT_SHELL = 2
SCENE_NAME = "uneven_detail_scene"
SCENE_CATEGORY = "generated"
CATEGORIES: Tuple[str, ...] = ("lowpoly", "interior", "clutter", "thin", "architecture", "organic", SCENE_CATEGORY)
COMPONENTS: Tuple[str, ...] = ("datagen", "tool", "panel")
GATE_METRICS: Tuple[str, ...] = ("ratio_vs_sah", "ci_upper", "panel_beaten_fraction", "ratio_vs_bvh_index",
                                 "ratio_vs_best_fixed")
# The uneven-detail scene (plan section 3): a floor of FLOOR_CELLS x FLOOR_CELLS quads (2 triangles each) of side
# FLOOR_SIDE_D x D, centred on the origin, plus four walls of one quad (2 triangles) each, height WALL_HEIGHT_D x D.
FLOOR_CELLS = 20
FLOOR_SIDE_D = 40.0
WALL_HEIGHT_D = 2.0
SHELL_TRIANGLES = 2 * FLOOR_CELLS * FLOOR_CELLS + 4 * 2  # the floor and the walls; the bunny's faces are added to these


# -- hashing, files and the manifest -------------------------------------------------------------

def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_path(path: Path) -> str:
    return sha256_bytes(Path(path).read_bytes())


def load_manifest(path: Path) -> List[Dict[str, Any]]:
    """configs/meshes.json -> the list under "meshes". Each entry needs name, category, path, sha256, triangles."""
    import json
    doc = json.loads(Path(path).read_text(encoding="utf-8"))
    entries = doc["meshes"]
    need = ("name", "category", "path", "sha256", "triangles")
    for e in entries:
        missing = [k for k in need if k not in e]
        if missing:
            raise ValueError(f"{path}: entry {e.get('name', '?')!r} lacks {missing}")
    return entries


def mesh_table(manifest: Sequence[Mapping[str, Any]], scene: Mapping[str, Any]) -> Dict[str, Dict[str, Any]]:
    """name -> {category, path, sha256, triangles} for every manifest mesh plus the generated scene."""
    table: Dict[str, Dict[str, Any]] = {}
    for e in manifest:
        if e["name"] in table:
            raise ValueError(f"duplicate mesh name {e['name']!r}")
        table[e["name"]] = {"category": e["category"], "path": e["path"], "sha256": e["sha256"],
                            "triangles": int(e["triangles"])}
    if scene["name"] in table:
        raise ValueError(f"the scene name {scene['name']!r} is already a manifest mesh")
    table[scene["name"]] = {"category": SCENE_CATEGORY, "path": scene["path"], "sha256": scene["sha256"],
                            "triangles": int(scene["triangles"])}
    return table


def mesh_file_problem(repo: Path, entry: Mapping[str, Any]) -> Optional[str]:
    """None when the mesh file is present and its sha256 is the recorded one; else the reason (missing or mismatch)."""
    path = Path(repo) / entry["path"]
    if not path.is_file():
        return f"mesh file not present: {entry['path']}"
    digest = sha256_path(path)
    if digest != entry["sha256"]:
        return f"{entry['path']}: sha256 {digest}, expected {entry['sha256']}"
    return None


def dataset_tag(mesh: str, views: int, rays: int, seed: int, shells: str, sha256: str) -> str:
    """Shared-cache tag: the mesh name, 8 hex digits of its sha256 (a changed file cannot reuse an old dataset)."""
    return f"{mesh}_{sha256[:8]}_v{views}_r{rays}_seed{seed}_shells" + shells.replace(",", "-")


# -- the generated scene -------------------------------------------------------------------------

def generate_scene(bunny_vertices: np.ndarray, bunny_faces: np.ndarray) -> Tuple[np.ndarray, np.ndarray, float]:
    """(vertices, faces (0-based), D) of the uneven-detail scene. D is the bunny's bounding-box diagonal. The bunny is
    translated so its bbox centre is at x = 0, z = 0 and its minimum y is 0, and sits inside a floor of side 40 D with
    four walls of height 2 D, open on top. Deterministic: no randomness, no clock. Order: floor (y = 0), walls, bunny."""
    bv = np.asarray(bunny_vertices, np.float64)
    bf = np.asarray(bunny_faces, np.int64)
    d = bbox_diagonal(bv)
    if not (math.isfinite(d) and d > 0.0):
        raise ValueError(f"the bunny's diagonal must be a finite positive length, got {d!r}")
    if bf.ndim != 2 or bf.shape[1] != 3 or (bf < 0).any() or (bf >= len(bv)).any():
        raise ValueError("the bunny's faces must be triangles that index its vertices")
    half = FLOOR_SIDE_D * d / 2.0
    height = WALL_HEIGHT_D * d
    n = FLOOR_CELLS
    xs = np.linspace(-half, half, n + 1)
    verts: List[Tuple[float, float, float]] = []
    for j in range(n + 1):
        for i in range(n + 1):
            verts.append((float(xs[i]), 0.0, float(xs[j])))
    faces: List[Tuple[int, int, int]] = []

    def at(i: int, j: int) -> int:
        return j * (n + 1) + i

    for j in range(n):
        for i in range(n):
            a, b, c, e = at(i, j), at(i + 1, j), at(i + 1, j + 1), at(i, j + 1)
            faces.append((a, b, c))
            faces.append((a, c, e))
    # walls: each is one quad (two triangles) from the floor edge up to WALL_HEIGHT_D x D
    edges = (((-half, -half), (half, -half)), ((half, -half), (half, half)),
             ((half, half), (-half, half)), ((-half, half), (-half, -half)))
    for (x0, z0), (x1, z1) in edges:
        base = len(verts)
        verts += [(x0, 0.0, z0), (x1, 0.0, z1), (x1, height, z1), (x0, height, z0)]
        faces.append((base, base + 1, base + 2))
        faces.append((base, base + 2, base + 3))
    lo, hi = bv.min(axis=0), bv.max(axis=0)
    shift = np.array([-(lo[0] + hi[0]) / 2.0, -lo[1], -(lo[2] + hi[2]) / 2.0])
    base_b = len(verts)
    verts += [(float(x), float(y), float(z)) for x, y, z in bv + shift]
    faces += [(int(a) + base_b, int(b) + base_b, int(c) + base_b) for a, b, c in bf]
    v = np.asarray(verts, np.float64)
    f = np.asarray(faces, np.int64)
    if f.shape != (SHELL_TRIANGLES + len(bf), 3):
        raise AssertionError(f"scene has {f.shape[0]} triangles, expected {SHELL_TRIANGLES + len(bf)}")
    return v, f, d


def write_obj(path: Path, vertices: np.ndarray, faces: np.ndarray) -> str:
    """Writes `v` and `f` lines (faces 1-based), LF endings, no timestamp. Returns the file's sha256."""
    lines = ["# uneven detail scene, generated by playground/78_root_bvh_wider_meshes/scripts/wider_core.py",
             f"# vertex count = {len(vertices)}", f"# face count = {len(faces)}"]
    lines += [f"v {x:.9e} {y:.9e} {z:.9e}" for x, y, z in np.asarray(vertices, np.float64)]
    lines += [f"f {a + 1} {b + 1} {c + 1}" for a, b, c in np.asarray(faces, np.int64)]
    data = ("\n".join(lines) + "\n").encode("utf-8")
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_bytes(data)
    return sha256_bytes(data)


def obj_vertices(path: Path) -> np.ndarray:
    """The `v` lines of an OBJ text file as (n, 3) float64."""
    rows: List[Tuple[float, float, float]] = []
    with open(path, encoding="utf-8", errors="replace") as f:
        for line in f:
            if line.startswith("v "):
                p = line.split()
                rows.append((float(p[1]), float(p[2]), float(p[3])))
    if not rows:
        raise ValueError(f"{path} has no v lines")
    return np.asarray(rows, np.float64)


def obj_mesh(path: Path) -> Tuple[np.ndarray, np.ndarray]:
    """The v and f lines of an OBJ text file: vertices (n, 3) float64, triangles (m, 3) int64, 0-based.
    Polygons are fan-triangulated; texture and normal indices are dropped. Negative indices are refused."""
    verts: List[Tuple[float, float, float]] = []
    faces: List[Tuple[int, int, int]] = []
    with open(path, encoding="utf-8", errors="replace") as f:
        for line in f:
            if line.startswith("v "):
                p = line.split()
                verts.append((float(p[1]), float(p[2]), float(p[3])))
            elif line.startswith("f "):
                idx = [int(tok.split("/")[0]) for tok in line.split()[1:]]
                if len(idx) < 3 or min(idx) < 1:
                    raise ValueError(f"{path}: a face needs three positive vertex indices: {line.strip()}")
                idx = [i - 1 for i in idx]
                for k in range(1, len(idx) - 1):
                    faces.append((idx[0], idx[k], idx[k + 1]))
    if not verts or not faces:
        raise ValueError(f"{path} has no v or f lines")
    return np.asarray(verts, np.float64), np.asarray(faces, np.int64)


def bbox_diagonal(vertices: np.ndarray) -> float:
    v = np.asarray(vertices, np.float64)
    return float(np.linalg.norm(v.max(axis=0) - v.min(axis=0)))


# -- order, budget and projection ----------------------------------------------------------------

def ordered_mesh_names(table: Mapping[str, Mapping[str, Any]]) -> List[str]:
    """Cheapest first, by triangles (stable for ties, in table order)."""
    return sorted(table, key=lambda m: int(table[m]["triangles"]))


def quick_mesh_names(table: Mapping[str, Mapping[str, Any]], count: int) -> List[str]:
    return ordered_mesh_names(table)[:int(count)]


def disk_problem(free_bytes: float, min_free_gb: float, mesh: str) -> Optional[str]:
    """None when the free space is enough; else the INCOMPLETE reason, naming the free GB."""
    free_gb = float(free_bytes) / float(1024 ** 3)
    if free_gb < float(min_free_gb):
        return f"disk: {free_gb:.2f} GB free before {mesh}, below min_free_gb {min_free_gb:g}; stopped"
    return None


def _scaled(basis: Mapping[str, Any], key: str, triangles: float) -> float:
    return float(basis[key]) * float(triangles) / float(basis["triangles"])


def project_mesh_seconds(previous: Optional[Mapping[str, Any]], generated: Optional[Mapping[str, Any]],
                         triangles: float) -> Optional[Dict[str, Any]]:
    """Seconds projected per component (datagen, tool, panel), each scaled linearly in triangles from its own basis:
      tool, panel   the previous measured mesh (mesh, triangles, tool_seconds, panel_seconds)
      datagen       the most recent mesh whose dataset was generated, not cached (mesh, triangles, datagen_seconds);
                    0 when no mesh has generated one yet, and the evidence says so.
    None without a previous measured mesh."""
    if previous is None or not previous.get("triangles") or previous["triangles"] <= 0:
        return None
    parts = {"tool": _scaled(previous, "tool_seconds", triangles),
             "panel": _scaled(previous, "panel_seconds", triangles)}
    evidence: Dict[str, Any] = {"previous_mesh": previous["mesh"], "previous_triangles": previous["triangles"],
                                "previous_tool_seconds": round(float(previous["tool_seconds"]), 1),
                                "previous_panel_seconds": round(float(previous["panel_seconds"]), 1)}
    if generated is not None and generated.get("triangles") and generated["triangles"] > 0:
        parts["datagen"] = _scaled(generated, "datagen_seconds", triangles)
        evidence.update({"datagen_basis_mesh": generated["mesh"], "datagen_basis_triangles": generated["triangles"],
                         "datagen_basis_seconds": round(float(generated["datagen_seconds"]), 1)})
    else:
        parts["datagen"] = 0.0
        evidence.update({"datagen_basis_mesh": None, "datagen_note":
                         "no mesh has generated a dataset yet (all cached), so datagen is projected as 0 s"})
    total = sum(parts[c] for c in COMPONENTS)
    return {"total": total, **{f"{c}_seconds": parts[c] for c in COMPONENTS}, **evidence}


def skip_record(mesh: str, triangles: float, projection: Mapping[str, Any], max_seconds: float) -> Dict[str, Any]:
    """A skipped mesh (projected over the limit) with the evidence for each component."""
    p = projection
    return {"mesh": mesh, "triangles": triangles, "projected_seconds": round(float(p["total"]), 1),
            "components_seconds": {c: round(float(p[f"{c}_seconds"]), 1) for c in COMPONENTS},
            "evidence": {k: v for k, v in p.items() if k not in ("total",) and not k.endswith("_seconds")},
            "max_projected_seconds": max_seconds,
            "reason": f"projected {p['total']:.0f} s exceeds {max_seconds:g} s: tool {p['tool_seconds']:.0f} s and "
                      f"panel {p['panel_seconds']:.0f} s from {p['previous_mesh']}, datagen {p['datagen_seconds']:.0f} s "
                      f"from {p.get('datagen_basis_mesh') or 'no basis (all cached)'}, each scaled linearly in triangles"}


def over_budget(projection: Optional[Mapping[str, Any]], max_seconds: float) -> bool:
    return projection is not None and float(projection["total"]) > float(max_seconds)


# -- pins ----------------------------------------------------------------------------------------

def pin_problems(pins: Mapping[str, str], repo: Path) -> List[str]:
    """One line per imported file that is missing, unrecorded (empty pin) or no longer matches its pin."""
    problems: List[str] = []
    for rel, pinned in pins.items():
        path = Path(repo) / rel
        if not path.is_file():
            problems.append(f"{rel}: missing")
            continue
        digest = sha256_path(path)
        if not pinned:
            problems.append(f"{rel}: sha256 {digest} is not recorded in configs/wider.json yet")
        elif digest != pinned:
            problems.append(f"{rel}: sha256 {digest}, pinned {pinned}")
    return problems


# -- the fixed-plane arms (chosen on training rows only) -----------------------------------------

def guard_fit(fit_rows: Sequence[int], held_rows: Sequence[int]) -> None:
    """Raises ValueError when a held-out row would reach a fit (the fit rows and the held-out rows must be disjoint)."""
    overlap = np.intersect1d(np.asarray(fit_rows, np.int64), np.asarray(held_rows, np.int64))
    if overlap.size:
        raise ValueError(f"{overlap.size} held-out rows would reach a fit, e.g. {overlap[:8].tolist()}")


def best_constant_plane(cost: np.ndarray, sah: np.ndarray, train_rows: Sequence[int]) -> int:
    """The single costVector cell with the lowest pooled cost over the training rows. A rejected cell (+inf) costs
    the default SAH tree of that view. Ties go to the lowest index. Reads training rows only."""
    rows = np.asarray(train_rows, np.int64)
    block = np.asarray(cost, np.float64)[rows]
    chosen = np.where(np.isfinite(block), block, np.asarray(sah, np.float64)[rows][:, None])
    return int(np.argmin(chosen.sum(axis=0)))


def fixed_arms(joined: np.ndarray, plain: np.ndarray, cost: np.ndarray, sah: np.ndarray,
               train_rows: Sequence[int], cap_rows: Sequence[int]) -> Dict[str, Any]:
    """The two fixed-plane arms, each chosen on training rows only and then scored on the cap rows.
      constant  best_constant_plane over the costVector (SAH trees; rejected cells cost SAH)
      static    R.static_best_root over the joined trees (rejected planes cost plain bvh-index)
    Pooled = mean over the cap rows. No cap row enters a choice."""
    train = np.asarray(train_rows, np.int64)
    cap = np.asarray(cap_rows, np.int64)
    guard_fit(train, cap)
    const = best_constant_plane(cost, sah, train)
    c_block = np.asarray(cost, np.float64)[cap, const]
    const_cost = np.where(np.isfinite(c_block), c_block, np.asarray(sah, np.float64)[cap])
    static = R.static_best_root(joined, plain, train)
    static_cost = R.pick_cost(joined, plain, cap, [static] * cap.size)
    const_pooled, static_pooled = float(np.mean(const_cost)), float(np.mean(static_cost))
    return {"constant_plane": const, "static_plane": static,
            "constant_pooled": const_pooled, "static_pooled": static_pooled,
            "best_fixed_pooled": min(const_pooled, static_pooled),
            "constant_cost": const_cost, "static_cost": static_cost}


def ratio_vs_best_fixed(gated_pooled: float, arms: Mapping[str, Any]) -> float:
    """Pooled gated cost / the lower of the two fixed-plane pooled costs on the cap. NaN when undefined."""
    return R.ratio(float(gated_pooled), float(arms["best_fixed_pooled"]))


def ratio_vs_bvh_index(gated_pooled: float, plain_pooled: float) -> float:
    return R.ratio(float(gated_pooled), float(plain_pooled))


# -- panel, parity and reporting helpers ---------------------------------------------------------

def masked_panel(costs: Mapping[str, np.ndarray], members: Sequence[str], rows: Sequence[int]) -> Dict[str, np.ndarray]:
    """member -> its per-row cost on `rows`. A member with a NaN view is an error: a member must count every view."""
    rows = np.asarray(rows, np.int64)
    out: Dict[str, np.ndarray] = {}
    for m in members:
        if m not in costs:
            raise KeyError(f"panel member {m!r} has no cost array")
        col = np.asarray(costs[m], np.float64)
        if not np.isfinite(col).all():
            raise ValueError(f"panel column {m} has a non-finite cost; a member must count every view")
        out[m] = col[rows]
    return out


def sah_parity_error(default_costs: np.ndarray, sah: np.ndarray) -> float:
    """|pooled(default-sah) / pooled(sahCost) - 1|. NaN if undefined (R.parity_error)."""
    return R.parity_error(np.asarray(default_costs, np.float64), np.asarray(sah, np.float64))


def per_shell_ratios(shell_id: np.ndarray, sah: np.ndarray, rows: Sequence[int], cost: np.ndarray) -> Dict[str, float]:
    """Pooled cost / pooled default SAH per distance shell, over `rows` (cost aligned with rows)."""
    rows = np.asarray(rows, np.int64)
    shell = np.asarray(shell_id)[rows]
    base = np.asarray(sah, np.float64)[rows]
    return {str(int(s)): R.ratio(float(np.mean(cost[shell == s])), float(np.mean(base[shell == s])))
            for s in np.unique(shell)}


def _nanmean(values: Sequence[float]) -> float:
    v = [float(x) for x in values if x is not None and math.isfinite(float(x))]
    return float(sum(v) / len(v)) if v else math.nan


def missing_files_problem(measured: int, expected: int, skipped: Sequence[Mapping[str, Any]]) -> Optional[str]:
    """A missing mesh file is INCOMPLETE, not a FAIL: when fewer than `expected` meshes were measured and a skip reason
    says a file is not present, the reason names the missing files. None otherwise."""
    absent = [str(x["reason"]) for x in skipped if "not present" in str(x.get("reason", ""))]
    if absent and int(measured) < int(expected):
        return (f"{measured} of {expected} meshes measured; mesh files not present, so the gate cannot be decided: "
                + "; ".join(absent))
    return None


ROLLUP_BASE: Tuple[str, ...] = ("ratio_vs_sah", "ci_upper", "panel_beaten_fraction", "ratio_vs_bvh_index",
                                "ratio_vs_best_fixed", "constant_vs_sah", "oracle_sah_vs_sah", "oracle_joined_vs_plain",
                                "rank_among_panel", "ratio_vs_best_member", "interleaved_ratio_vs_sah",
                                "interleaved_ratio_vs_plain")


def rollup_metrics(shells: Sequence[str]) -> Tuple[str, ...]:
    """The per-category columns (plan section 4): the gate's ratios, the fixed arm, the oracles, the rank against the
    panel, the result against the best member, the interleaved ratios, and one per-shell ratio per shell key."""
    return ROLLUP_BASE + tuple(f"shell_{k}" for k in shells)


def category_rollup(scores: Mapping[str, Mapping[str, Any]], categories: Mapping[str, str],
                    passed: Mapping[str, bool], metrics: Sequence[str]) -> Dict[str, Dict[str, Any]]:
    """Per category (in CATEGORIES order, then any other label): meshes measured, meshes passing the gate, and the
    mean of each metric over the category's meshes (NaN values left out). Labels are approximate (plan section 5)."""
    labels = [c for c in CATEGORIES if c in set(categories.get(m) for m in scores)]
    labels += sorted({categories.get(m) for m in scores} - set(labels))
    out: Dict[str, Dict[str, Any]] = {}
    for cat in labels:
        members = [m for m in scores if categories.get(m) == cat]
        out[cat] = {"meshes": members, "count": len(members),
                    "passed": sum(1 for m in members if passed.get(m)),
                    **{k: _nanmean([scores[m].get(k) for m in members]) for k in metrics}}
    return out


# -- this idea's own mesh data (mirrors playground/73 bar_core.load_mesh and key_poses) ----------

def key_poses_from(poses_csv: Path, mesh: str) -> Tuple[np.ndarray, np.ndarray]:
    """(key_direction (views, 3), radius (views,)) from this idea's poses.csv (rig target, view order)."""
    with open(poses_csv, newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(line for line in f if not line.startswith("#")))
    if len(rows) != VIEWS:
        _fail(f"{mesh}: poses.csv has {len(rows)} rows, expected {VIEWS}")
    eye = np.array([[float(r[k]) for k in ("px", "py", "pz")] for r in rows], np.float64)
    target = np.array([[float(r[k]) for k in ("tx", "ty", "tz")] for r in rows], np.float64)
    radius = np.array([float(r["radius"]) for r in rows], np.float64)
    rel = eye - target
    norms = np.linalg.norm(rel, axis=1)
    if (norms <= 1e-12).any() or not (radius > 0.0).all():
        _fail(f"{mesh}: a pose has a zero offset or a non-positive radius")
    direction = rel / norms[:, None]
    by_shell = direction.reshape(SHELLS, DIRECTIONS, 3)
    drift = float(np.linalg.norm(by_shell - by_shell[:1], axis=2).max())
    if drift > 1e-4:
        _fail(f"{mesh}: the poses are not in view order (a direction differs by {drift:.2e} across shells)")
    return direction, radius


def _fail(message: str) -> None:
    import flow_common as fc  # type: ignore
    raise fc.StepFailed(message)


def load_wider_mesh(dataset: Path, poses_csv: Path, mesh: str) -> Any:
    """A bar_core.MeshData built from this idea's own dataset and poses. Same checks as bar_core.load_mesh: view ids
    are the row numbers, costVector shape, sahCost finite and positive, the cap split, direction-disjoint splits.
    Reads no panel file and no cost of a cap view for any choice."""
    import bar_core as BAR  # type: ignore  (idea 73, imported by path in run_flow)
    from nosp_schema import load_nosp_dataset  # type: ignore
    from dataset_preprocessor import compute_norm_stats, make_splits  # type: ignore

    _, records = load_nosp_dataset(Path(dataset))
    if len(records) != VIEWS:
        _fail(f"{mesh}: the dataset has {len(records)} views, expected {VIEWS}")
    ids = np.asarray(records["pose"]["viewpointId"], np.int64)
    if not np.array_equal(ids, np.arange(VIEWS)):
        _fail(f"{mesh}: the view ids are not the row numbers; costs would be read against the wrong views")
    cost = np.asarray(records["costVector"], np.float64).copy()
    if cost.shape != (VIEWS, PLANES):
        _fail(f"{mesh}: costVector is {cost.shape}, expected {(VIEWS, PLANES)}")
    cost[~np.isfinite(cost)] = np.inf
    sah = np.asarray(records["sahCost"], np.float64)
    if not np.isfinite(sah).all() or (sah <= 0.0).any():
        _fail(f"{mesh}: sahCost has a non-finite or non-positive value")
    parts = make_splits(records, "cap_holdout", stats=compute_norm_stats(records))
    train_rows = np.sort(np.concatenate([np.asarray(parts.train, np.int64), np.asarray(parts.val, np.int64)]))
    cap_rows = np.sort(np.asarray(parts.test, np.int64))
    if not len(train_rows) or not len(cap_rows):
        _fail(f"{mesh}: {len(train_rows)} training and {len(cap_rows)} cap views")
    shared = BAR.K.shared_directions(train_rows, cap_rows, DIRECTIONS)
    if shared:
        _fail(f"{mesh}: {len(shared)} cap directions are also training directions, e.g. {shared[:8]}")
    direction, radius = key_poses_from(Path(poses_csv), mesh)
    direction_id = np.arange(VIEWS, dtype=np.int64) % DIRECTIONS
    shell_id = np.arange(VIEWS, dtype=np.int64) // DIRECTIONS
    base = radius.reshape(SHELLS, DIRECTIONS)[UNIT_SHELL]
    key_log_radius = np.log(radius) - np.log(base)[direction_id]
    return BAR.MeshData(records=records, cost=cost, sah=sah, direction_id=direction_id, shell_id=shell_id,
                        key_direction=direction, key_log_radius=key_log_radius, train_rows=train_rows,
                        cap_rows=cap_rows, dataset_path=Path(dataset))
