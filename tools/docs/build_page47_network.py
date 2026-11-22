"""Data for the live network on the idea 47 page (owner, 2026-11-22: run the real recorded model in the browser).

Idea 47's gate arm is H1: one fixed root plane for every view, then a trained step network that chooses the two splits
below it, from each node's features. This script reads, never writes, idea 47's full run
(playground/_output/47_hybrid_global_local_split/full) and writes two ES modules next to the page:
  .dsh/artifacts/nosp-47-hybrid-split/network/model47.js  the gate arm's model (06_train_below_root, seed 1337), base64 ONNX
  .dsh/artifacts/nosp-47-hybrid-split/network/views47.js  for each of the 60 held-out views: the three node records the
      run's own walker produced (24 node features + 12 camera features each, float32, the exact bytes the network was
      fed) and the recorded decisions (trees.json).

The node features need each node's triangle subset, so the run's C++ walker (build/bin/x38_family_tree.exe, `features`)
makes them. The run deletes that file after use; here the walker is called directly, with the rows the run gave it
(07_rollouts/walks/seed1337_H1_level1_rows.csv), into a temporary folder outside the repository. Then the recorded ONNX is
run in Python on those records, level by level as the run did (train_hybrid.StepSession), and every decision must equal
the recorded rows of trees.json (seed 1337, arm H1). Nothing is written unless all of them match.

Run from the repo root with the training environment:
  tools\\training\\.venv\\Scripts\\python.exe tools\\docs\\build_page47_network.py [--keep-dir SCRATCH_FOLDER]
"""
from __future__ import annotations

import argparse
import base64
import hashlib
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
RUN = ROOT / "playground" / "_output" / "47_hybrid_global_local_split" / "full"
SEED = "1337"
ARM = "H1"
WALKER = ROOT / "build" / "bin" / "x38_family_tree.exe"
MESH = ROOT / "external" / "3d" / "bunny.obj.txt"
OUT = ROOT / ".dsh" / "artifacts" / "nosp-47-hybrid-split" / "network"

LEAF_THRESHOLD = 0.5  # RecursivePredictor::StepLevel
ROOT_PARENT_INDEX = -1  # tools/training/nosp_train/models_recursive.py
NODE_MAGIC = b"NOSPX38N"
NODE_RECORD = np.dtype([("view", "<u4"), ("slot", "<u4"), ("parentRow", "<i4"), ("depth", "<u4"),
                        ("triCount", "<u4"), ("rayCount", "<u4"), ("refused", "<u4"), ("reserved", "<u4"),
                        ("features", "<f4", (24,)), ("camera", "<f4", (12,))])
assert NODE_RECORD.itemsize == 176


def read_records(path: Path) -> np.ndarray:
    raw = path.read_bytes()
    if raw[:8] != NODE_MAGIC:
        raise SystemExit(f"{path}: not a walker file")
    version, size = (int(x) for x in np.frombuffer(raw, "<u4", 2, 8))
    count = int(np.frombuffer(raw, "<u8", 1, 16)[0])
    if version != 1 or size != NODE_RECORD.itemsize or len(raw) != 24 + count * size:
        raise SystemExit(f"{path}: unexpected layout (version {version}, record {size}, {count} records)")
    return np.frombuffer(raw, NODE_RECORD, count, 24).copy()


def mesh_frame() -> tuple[list[float], float, float]:
    """(centre, longest side, half diagonal): the page's bunny is the mesh centred on its box and divided by its longest
    side; the walker's feature lanes divide by the half diagonal of the box (TreeWalk.cpp SceneFrame)."""
    v = np.array([[float(x) for x in line.split()[1:4]] for line in MESH.read_text().splitlines() if line.startswith("v ")])
    lo, hi = v.min(0), v.max(0)
    ext = hi - lo
    return ((lo + hi) / 2).tolist(), float(ext.max()), float(0.5 * np.sqrt((ext ** 2).sum()))


def main() -> None:
    import onnxruntime as ort

    ap = argparse.ArgumentParser()
    ap.add_argument("--keep-dir", help="folder (outside the repository) that keeps the walker's node file")
    args = ap.parse_args()

    state = json.loads((RUN / "state.json").read_text(encoding="utf-8"))
    dataset = Path(state["stages"]["dataset"]["outputs"]["dataset"])
    heldout = [int(v) for v in state["stages"]["train_control"]["outputs"]["heldout"]]
    root = state["stages"]["choose_root"]["outputs"]["root"]
    model_path = RUN / "06_train_below_root" / f"seed{SEED}" / "model.onnx"
    walks = RUN / "07_rollouts" / "walks"
    rows_src, views_src = walks / f"seed{SEED}_{ARM}_level1_rows.csv", walks / f"seed{SEED}_{ARM}_level1_views.txt"
    trees = json.loads((RUN / "07_rollouts" / "trees.json").read_text(encoding="utf-8"))[SEED][ARM]

    if [int(x) for x in views_src.read_text().split()] != heldout:
        raise SystemExit("the recorded walk views are not the held-out views; nothing written")
    recorded = {}  # (view, node) -> (axis, t)
    for r in trees:
        recorded[(int(r[0]), int(r[1]))] = (int(r[3]), float(r[4]))
    for v in heldout:
        if recorded.get((v, 0)) != (root["axis"], root["t"]):
            raise SystemExit(f"view {v}: the recorded root is not the fixed root; nothing written")

    work = Path(args.keep_dir) if args.keep_dir else Path(tempfile.mkdtemp(prefix="page47_walk_"))
    if ROOT in work.resolve().parents:
        raise SystemExit("the scratch folder must be outside the repository")
    work.mkdir(parents=True, exist_ok=True)
    try:
        rows, views, nodes = work / rows_src.name, work / views_src.name, work / "nodes.bin"
        shutil.copyfile(rows_src, rows)
        shutil.copyfile(views_src, views)
        proc = subprocess.run([str(WALKER), "features", "--dataset", str(dataset), "--rows", str(rows), "--views", str(views),
                               "--out", str(nodes)], capture_output=True, text=True)
        if proc.returncode != 0:
            raise SystemExit(f"the walker failed ({proc.returncode}): {proc.stderr.strip()[-300:]}")
        records = read_records(nodes)
    finally:
        if not args.keep_dir:
            shutil.rmtree(work, ignore_errors=True)

    session = ort.InferenceSession(str(model_path), providers=["CPUExecutionProvider"])
    batch = int({i.name: i.shape for i in session.get_inputs()}["node_features"][0])

    feats, cams, rec_axis, rec_t, py_axis, py_t = [], [], [], [], [], []
    matched = total = 0
    worst = 0.0
    for v in heldout:
        rec = records[records["view"] == v]
        if list(rec["slot"]) != [0, 1, 2] or list(rec["parentRow"]) != [-1, 0, 0] or list(rec["depth"]) != [0, 1, 1]:
            raise SystemExit(f"view {v}: the walk is not a root and its two children; nothing written")
        features = np.zeros((batch, 24), np.float32)
        camera = np.zeros((batch, 12), np.float32)
        parents = np.full(batch, ROOT_PARENT_INDEX, np.int64)
        n = len(rec)
        features[:n], camera[:n], parents[:n] = rec["features"], rec["camera"], rec["parentRow"]
        logits, toff, leaf = session.run(["axis_logits", "t_offset", "is_leaf"],
                                         {"node_features": features, "camera_features": camera, "parent_index": parents})
        for i in (1, 2):
            total += 1
            stop = bool(leaf.reshape(-1)[i] >= LEAF_THRESHOLD)
            axis = -1 if stop else int(np.argmax(logits[i]))
            t = 0.0 if stop else float(min(max(float(toff.reshape(-1)[i]), 0.0), 1.0))
            want = recorded.get((v, i))
            want = (-1, 0.0) if want is None else want
            if axis == want[0] and abs(t - want[1]) <= 1e-6:
                matched += 1
                worst = max(worst, abs(t - want[1]))
            py_axis.append(axis)
            py_t.append(t)
            rec_axis.append(want[0])
            rec_t.append(want[1])
        feats.append(rec["features"][:3])
        cams.append(rec["camera"][:3])
    if matched != total:
        raise SystemExit(f"the recorded model reproduces {matched} of {total} recorded decisions; nothing written")

    # The page draws each node's box from its feature lanes: centre = lanes 0-2 * R, extent = lanes 3-5 * R, in the
    # frame centred on the mesh box. Check that frame on the root (it is the whole mesh) and the child order.
    centre, scale, radius = mesh_frame()
    feats_a = np.stack(feats)  # [views, 3, 24]
    cams_a = np.stack(cams)    # [views, 3, 12]
    v0 = np.array([[float(x) for x in line.split()[1:4]] for line in MESH.read_text().splitlines() if line.startswith("v ")])
    ext = v0.max(0) - v0.min(0)
    root_box_err = float(np.abs(feats_a[:, 0, 3:6] * radius - ext).max())
    root_centre_err = float(np.abs(feats_a[:, 0, 0:3] * radius).max())
    if root_box_err > 1e-4 or root_centre_err > 1e-4:
        raise SystemExit(f"the root's box is not the mesh box (extent error {root_box_err}, centre error {root_centre_err})")
    a = int(root["axis"])
    child1_low = bool((feats_a[:, 1, a] < feats_a[:, 2, a]).all())
    if not child1_low and not (feats_a[:, 1, a] > feats_a[:, 2, a]).all():
        raise SystemExit("the two children are not on opposite sides of the root plane on every view; nothing written")

    model_bytes = model_path.read_bytes()
    OUT.mkdir(parents=True, exist_ok=True)
    header = "// generated by tools/docs/build_page47_network.py from idea 47's full run; do not edit by hand\n"
    (OUT / "model47.js").write_text(
        header
        + f"// {model_path.relative_to(ROOT).as_posix()}, sha256 {hashlib.sha256(model_bytes).hexdigest()}\n"
        + f"export const MODEL_B64 = '{base64.b64encode(model_bytes).decode()}'\n",
        encoding="utf-8")
    meta = {
        "seed": int(SEED), "arm": ARM, "views": len(heldout), "nodes": 3, "batch": batch,
        "held": heldout, "rootAxis": a, "child1Low": child1_low, "rootT": float(root["t"]),
        "radius": radius, "meshScale": scale, "meshCenter": centre,
        "recAxis": rec_axis, "recT": rec_t,  # per view, nodes 1 and 2: the recorded split (axis -1: no split)
        "pythonMatches": matched, "pythonTotal": total,
    }
    (OUT / "views47.js").write_text(
        header
        + f"// {dataset.name}: {len(heldout)} held-out views; per view 3 node records (root, child 1, child 2) as the walker wrote them\n"
        + f"export const META = {json.dumps(meta, separators=(',', ':'))}\n"
        + f"export const FEAT_B64 = '{base64.b64encode(feats_a.astype('<f4').tobytes()).decode()}'\n"
        + f"export const CAM_B64 = '{base64.b64encode(cams_a.astype('<f4').tobytes()).decode()}'\n",
        encoding="utf-8")
    print(f"python check: {matched} of {total} recorded decisions (largest t difference {worst:.2e}); "
          f"root box vs mesh {root_box_err:.1e}; wrote {OUT.relative_to(ROOT)} "
          f"(model {len(model_bytes)} B, views {(OUT / 'views47.js').stat().st_size} B)")


if __name__ == "__main__":
    main()
