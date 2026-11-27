"""Idea 205 on the user's mesh: the growth rule against the engine rule at a 5 % quality limit. No network, no training.

Mirrors winning_ideas/205_growth_rule_five_percent (owner's answer 2026-11-27: "Prepare and report": the session prepares the
tree and the motion of the mesh, replays the growth rule at the frozen tau 2.5 and writes the report; nothing is trained, so the
GPU rule does not apply to this stage list). The tools are the winners' own builds: idea 79's prepare mode (build-variants/x79)
and idea 184's tau replay (build-variants/x184); idea 118's tree and motion code and idea 205's growth_core.prepare_info are
imported read only, as the other adapters import their winners' scripts.

Stages (each has a time estimate in estimate.py and a time limit of twice that; a child tool passing it is stopped):
    prepare  idea 79's prepare mode on the mesh: the groups (rig centre, three shells, idea 79's geometry arguments)
    tree     the group table into the engine's tree (idea 100's build, idea 118's refit of the boxes), the tool's tree file
    motion   96 seeded camera-motion paths of 32 frames over the group boxes (idea 118's rule, seed 20261118; chunked as 205)
    replay   the tool's tau replay on the test paths 64 to 95: the engine rule (baseline) and the growth rule at tau 2.5
    report   report.json: the time ratio (growth over the engine rule, under 1 is faster) and the SAH ratio (the tree quality:
             over 1 is a worse tree), the 5 % limit (SAH ratio at most 1.05), and whether the mesh is in the claim's range
             (80k to 130k triangles; the claim holds there only)

Quick (--quick): 3 timed rounds instead of 10; wiring only. The replay times are the tool's own (a timed run on this machine).

Layout the app opens (<m> = the mesh name; the formats are those of the recorded 205 run's 04_tree/<tree>/tree.bin and
04_motion/<tree>/motion.bin, little endian, checked by test_port_205_tables_and_tool_files):
    03_tree/<m>/tree.bin     int32 N (nodes), then int32 left[N], right[N], group[N], float32 box_min[N, 3],
                             box_max[N, 3] (per node, refit by idea 118), int32 triangles[G] (per group; G = the group count).
                             Size: 4 + 12 N + 24 N + 4 G bytes.
    04_motion/<m>/motion.bin int32 paths, frames, groups (the header, 12 bytes), then float32 [paths, frames, groups, 6]: the
                             group boxes (min xyz, max xyz) of each frame of each path. Size: 12 + 24 * paths * frames * groups.
    02_prepare/<m>/groups.csv  idea 79's group table (the tool's csv)
    05_replay/<m>/replay.json  the replay's summed block times and tree costs per arm
    report.json              the time ratio, the SAH ratio, the 5 % limit and the claim range
"""
from __future__ import annotations

import csv
import importlib.util
import json
from pathlib import Path
from typing import Any, Dict, List, Sequence, Tuple

import numpy as np

from .common import REPO, SHARED, WINNERS, Stage, StageFailed, add_paths, mesh_name_of, require_binary

IDEA_205 = WINNERS / "205_growth_rule_five_percent"
CORE_118 = REPO / "playground" / "118_refit_or_rebuild" / "scripts" / "refit_or_rebuild_core.py"
TOOL_79 = REPO / "build-variants" / "x79" / "bin" / "nosp_x79_buckets.exe"
CONFIG_79 = REPO / "playground" / "79_view_culled_imposter_buckets" / "configs" / "buckets.json"
TOOL_184_DIR = REPO / "build-variants" / "x184" / "bin"
TOOL_184 = "nosp_x184_refit_reset.exe"
TAU = 2.5                  # the frozen growth threshold (owner's answer 2026-11-27; the 205 grid's value 2.5)
DIRECTIONS = 32            # idea 79's prepare directions (205's growth_rule.json)
MAX_DEPTH = 4              # the candidate roots' depth (205's max_root_depth)
FRAMES = 32
PATHS = 96
MOTION_SEED = 20261118
MOTION = {"slab_share": 0.25, "turn": 0.6, "shift": 0.1}
CHUNK = 8
ORDER_SEED = 20261318
TEST_PATH_IDS = list(range(64, 96))
QUALITY_LIMIT = 1.05       # the SAH ratio of the growth rule against the engine rule: at most 5 % worse
CLAIM_TRIANGLES = (80000, 130000)
WARMUP = 2


def settings(idea: str, quick: bool, seeds: Sequence[int] | None) -> Dict[str, Any]:
    """No seeds: nothing is trained (the runner's --seeds is ignored for 205)."""
    return {"quick": bool(quick), "tau": TAU, "directions": DIRECTIONS, "max_root_depth": MAX_DEPTH, "frames": FRAMES,
            "paths": PATHS, "motion_seed": MOTION_SEED, "motion": dict(MOTION), "motion_chunk": CHUNK,
            "test_path_ids": list(TEST_PATH_IDS), "order_seed": ORDER_SEED, "warmup": WARMUP,
            "rounds": 3 if quick else 10, "quality_limit": QUALITY_LIMIT, "claim_triangles": list(CLAIM_TRIANGLES),
            "training": "none: a CPU method (nothing is trained)", "source": "winners/205_growth_rule_five_percent"}


def expected_files(idea: str, sess) -> List[str]:
    m = mesh_name_of(sess.mesh_src)
    return [f"02_prepare/{m}/groups.csv", f"03_tree/{m}/tree.bin", f"04_motion/{m}/motion.bin",
            f"05_replay/{m}/replay_timing.csv", f"05_replay/{m}/replay_update.csv", f"05_replay/{m}/replay.json", "report.json"]


def _load_118():
    """Idea 118's core (tree boxes, group boxes, motion paths), by path, read only."""
    spec = importlib.util.spec_from_file_location("idea118_core_for_205", CORE_118)
    if spec is None or spec.loader is None:
        raise StageFailed(f"cannot load {CORE_118}")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)  # type: ignore[union-attr]
    return mod


def _num(v: Any) -> str:
    return f"{float(v):.9g}"


def read_group_table(path: Path) -> Tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """(removable, centre (G, 3), area (G,), triangles (G,)) of idea 79's groups.csv (the same columns idea 184 reads)."""
    with open(path, encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))
    if not rows or [int(r["group"]) for r in rows] != list(range(len(rows))):
        raise StageFailed(f"{path}: the group column is not 0..G-1 in order")
    removable = np.asarray([r["removable"].strip().lower() in ("1", "true") for r in rows], bool)
    centre = np.asarray([[float(r["cx"]), float(r["cy"]), float(r["cz"])] for r in rows], np.float64)
    area = np.asarray([float(r["area"]) for r in rows], np.float64)
    triangles = np.asarray([int(r["triangles"]) for r in rows], np.int64)
    return removable, centre, area, triangles


def write_tool_tree(path: Path, tree: Any, box_min: np.ndarray, box_max: np.ndarray, group_triangles: np.ndarray) -> Path:
    """The tool's tree file: node count, left, right and group arrays, the boxes, the triangles per group (little endian)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "wb") as f:
        np.array([int(tree.left.shape[0])], "<i4").tofile(f)
        for arr in (tree.left, tree.right, tree.group):
            np.asarray(arr, "<i4").tofile(f)
        np.asarray(box_min, "<f4").reshape(-1).tofile(f)
        np.asarray(box_max, "<f4").reshape(-1).tofile(f)
        np.asarray(group_triangles, "<i4").reshape(-1).tofile(f)
    return path


def stages(idea: str, s: Dict[str, Any]) -> List[Stage]:
    def groups_of(sess) -> Path:
        return sess.out / "02_prepare" / mesh_name_of(sess.mesh_src) / "groups.csv"

    def timeout(sess, name: str) -> float:
        from estimate import timeout_of  # the runner's estimate module (on sys.path)
        return timeout_of(sess.idea, name, bool(sess.settings["quick"]), int(sess.info.get("triangles", 0)), sess.settings)

    def prepare(sess) -> None:
        if not TOOL_79.is_file():
            raise StageFailed(f"{TOOL_79} is not built; build it with the x79 build")
        # growth_core imports gate_spec from playground/_shared, but its own path rule looks in winning_ideas/_shared (absent),
        # so the shared folder is put on the path first
        add_paths(SHARED, IDEA_205 / "scripts")
        import growth_core as G  # type: ignore  (winner 205's prepare inputs: the box centre and three shells, read only)
        m = mesh_name_of(sess.mesh_src)
        info = G.prepare_info(sess.mesh)
        cfg = json.loads(CONFIG_79.read_text(encoding="utf-8"))
        folder = sess.stage_dir(f"02_prepare/{m}")
        out = sess.run([TOOL_79, "--mode", "prepare", "--out-dir", folder, "--mesh", sess.mesh,
                        "--target", ",".join(_num(v) for v in info["rig_centre"]),
                        "--shell-distances", ",".join(_num(v) for v in info["distances"]),
                        "--directions", DIRECTIONS, "--max-group", int(cfg["max_group"]), "--margin", _num(cfg["margin"]),
                        "--bucket", int(cfg["bucket"]), "--bins", int(cfg["bins"]), "--ct", _num(cfg["ct"]), "--ci", _num(cfg["ci"])],
                       timeout=timeout(sess, "prepare"))
        if not (folder / "groups.csv").is_file():
            raise StageFailed("idea 79's tool wrote no groups.csv")
        with open(folder / "groups.csv", encoding="utf-8") as f:
            groups = sum(1 for _ in f) - 1   # one header line
        sess.info["groups"] = groups
        sess.log(f"prepare: {groups} groups")

    def tree(sess) -> None:
        Q = _load_118()
        _, centre, area, triangles = read_group_table(groups_of(sess))
        boxes = Q.group_boxes_from_table(centre, area)
        tr = Q.build_tree(centre, triangles)                      # idea 100's build (through idea 118's core)
        bmin, bmax = Q.refit_boxes(tr, boxes[:, :3], boxes[:, 3:])  # idea 118's refit: the boxes move, the topology stays
        m = mesh_name_of(sess.mesh_src)
        path = write_tool_tree(sess.stage_dir(f"03_tree/{m}") / "tree.bin", tr, bmin, bmax, triangles)
        sess.log(f"tree: {centre.shape[0]} groups, {tr.left.shape[0]} nodes -> {path.name}")

    def motion(sess) -> None:
        Q = _load_118()
        _, centre, area, _ = read_group_table(groups_of(sess))
        boxes0 = Q.group_boxes_from_table(centre, area)
        m = mesh_name_of(sess.mesh_src)
        path = sess.stage_dir(f"04_motion/{m}") / "motion.bin"
        with open(path, "wb") as f:
            np.array((PATHS, FRAMES, int(boxes0.shape[0])), "<i4").tofile(f)
            for start in range(0, PATHS, CHUNK):   # path p is seeded MOTION_SEED + p, as in one call with all paths
                block = Q.split_motion_paths(boxes0, min(CHUNK, PATHS - start), FRAMES, MOTION_SEED + start,
                                             slab_share=float(MOTION["slab_share"]), turn=float(MOTION["turn"]),
                                             shift=float(MOTION["shift"]))
                block.astype("<f4").reshape(-1).tofile(f)
        sess.log(f"motion: {PATHS} paths of {FRAMES} frames")

    def replay(sess) -> None:
        exe = require_binary(TOOL_184, TOOL_184_DIR)
        m = mesh_name_of(sess.mesh_src)
        d = sess.stage_dir(f"05_replay/{m}")
        prefix = d / "replay"
        arms = ["--arm", "baseline=baseline", "--arm", f"growth=growth:{TAU:.9g}"]
        sess.run([exe, "--tau-replay", "--tree", sess.out / "03_tree" / m / "tree.bin",
                  "--motion", sess.out / "04_motion" / m / "motion.bin", *arms,
                  "--path-ids", ",".join(str(i) for i in TEST_PATH_IDS), "--warmup", WARMUP, "--repeats", int(sess.settings["rounds"]),
                  "--order-seed", ORDER_SEED, "--max-root-depth", MAX_DEPTH, "--out", prefix], timeout=timeout(sess, "replay"))
        _, trows = read_tool_csv(Path(f"{prefix}_timing.csv"))
        _, urows = read_tool_csv(Path(f"{prefix}_update.csv"))
        t: Dict[str, float] = {"baseline": 0.0, "growth": 0.0}
        u: Dict[str, float] = {"baseline": 0.0, "growth": 0.0}
        for r in trows:
            t[r["arm"]] = t.get(r["arm"], 0.0) + float(r["block_ns_median"])
        for r in urows:
            u[r["arm"]] = u.get(r["arm"], 0.0) + float(r["sah_sum"])
        if not (t["baseline"] > 0.0 and u["baseline"] > 0.0):
            raise StageFailed("the replay printed no baseline timing or tree cost")
        (d / "replay.json").write_text(json.dumps({"block_ns_median_sum": t, "sah_sum": u, "tau": TAU,
                                                    "rounds": int(sess.settings["rounds"])}, indent=1), encoding="utf-8")
        sess.log(f"replay: growth at tau {TAU:g}, {len(TEST_PATH_IDS)} test paths")

    def report(sess) -> None:
        m = mesh_name_of(sess.mesh_src)
        rep = json.loads((sess.out / "05_replay" / m / "replay.json").read_text(encoding="utf-8"))
        t, u = rep["block_ns_median_sum"], rep["sah_sum"]
        time_ratio = t["growth"] / t["baseline"]
        sah_ratio = u["growth"] / u["baseline"]
        tris = int(sess.info.get("triangles", 0))
        doc = {"idea": "205", "mesh": m, "triangles": tris, "groups": int(sess.info.get("groups", 0)), "tau": TAU,
               "engine_rule": "baseline (the engine's own rule)", "time_ratio": time_ratio, "sah_ratio": sah_ratio,
               "quality_limit_sah_ratio": QUALITY_LIMIT, "within_quality_limit": bool(sah_ratio <= QUALITY_LIMIT),
               "in_claim_range": bool(CLAIM_TRIANGLES[0] <= tris <= CLAIM_TRIANGLES[1]), "claim_triangles": list(CLAIM_TRIANGLES),
               "test_path_ids": list(TEST_PATH_IDS), "rounds": rep["rounds"], "trained": False,
               "note": "a session reports one mesh at a frozen tau; the claim (winner 205) is over fresh small meshes"}
        (sess.out / "report.json").write_text(json.dumps(doc, indent=1), encoding="utf-8")
        verdict = "within" if doc["within_quality_limit"] else "over"
        sess.info["summary"] = [
            f"Growth rule at tau {TAU:g} against the engine rule on your mesh: time ratio {time_ratio:.3f} "
            f"(under 1 is faster), tree quality (SAH) ratio {sah_ratio:.3f}, {verdict} the 5 % limit.",
            "No network is trained: this is a CPU method, measured by the tool's own timer." +
            ("" if doc["in_claim_range"] else " Your mesh is outside 80k to 130k triangles, where the claim holds.")]
        sess.log(sess.info["summary"][0])

    # prepare (its geometry), tree, motion and report run in this process: watched by the runner (replay is a child tool with
    # its own limit)
    return [Stage("prepare", prepare, watch=True), Stage("tree", tree, watch=True), Stage("motion", motion, watch=True),
            Stage("replay", replay), Stage("report", report, watch=True)]


def read_tool_csv(path: Path) -> Tuple[Dict[str, str], List[Dict[str, str]]]:
    """(header, rows) of one of the tool's CSV files: '#' lines are key=value, the rest is a CSV table."""
    header: Dict[str, str] = {}
    body: List[str] = []
    with open(path, encoding="utf-8", newline="") as f:
        for line in f:
            if line.startswith("#"):
                if "=" in line:
                    k, v = line[1:].strip().split("=", 1)
                    header[k.strip()] = v.strip()
            else:
                body.append(line)
    return header, list(csv.DictReader(body))
