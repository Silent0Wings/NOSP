"""
Idea 132 (bucket answer table): the mask exports of the two mask hosts, idea 100 (node pruning) and idea 106 (tiled light lists).

One table per (mesh, seed), written to out_dir / f"{mesh}__seed{S}.npz", both splits, one row per view:
    kind          ()     the string "mask"
    view          (V,)   int64, the table row 0..V-1
    direction     (V,3)  float64, unit(camera - rig centre) of the view
    direction_id  (V,)   int64, directions equal after rounding to 1e-6 share an id (np.unique order); not the host's id
    shell         (V,)   int64 distance band 0..5 (idea 100) or 0..2 (idea 106)
    split         (V,)   str, "train" (the host's training views) or "heldout" (the host's held-out views)
    keep          (V,G)  uint8, 1 = keep
    visible       (V,G)  uint8, 1 = visible in the host's labels
    extras: pose_row (idea 100) or camera_row (idea 106), tau (float), seed (int)

Keep rule. Idea 100: keep = walk(keep_prob, tau) OR NOT removable. The host draws kept | ~removable (its masks stage), so a
non-removable group is always kept; the host's removal row is therefore 1 - keep (bucket_viewmask_file). Idea 106: keep =
sigmoid(logit) >= tau for each (tile, light) pair, G = 256 tiles x 128 lights = 32768 pairs, flattened tile-major. The
contract's "(V,128) (pairs)" is read as the per-light-pair count of a (tile, light) pair; a per-light table would drop tiles.

Shell rule. Idea 100: the nearest of the mesh's shell distances (idea 96's inputs `distances`, the list the host draws with)
to the view's distance from the rig centre; breakpoints are the midpoints of neighbouring distances; band = index in that
list. No breakpoints of idea 73 are used (its shell ids are this index when the poses sit on the shells). Idea 106: the
distance in units of the mesh's unit radius (idea 95's prepare stage), nearest of 2, 4 and 8 -> bands 0, 1, 2 (owner
decision: fixed mapping, the three distances map to bands 0, 1, 2 respectively).

Timing inputs (added 2026-11-16). Per (mesh, seed): `<mesh>__seed<S>__timing.json` and its float32 features file, for the lookup
tool on the held-out views: idea 100 camera_features with the host ONNX (out_dim = its outputs, decode prob:<tau>); idea 106
tile_features (offset 0) with the MLP exported to `<mesh>__seed<S>__mlp.onnx` (out_dim = tiles x 128, decode prob:<tau>).
Timed views (added 2026-11-16): timed_views_100 / timed_views_106 return the per-held-out-view medians of the bucket arm and
of the every-frame network arm, so the gate's ratio and its whole-direction bootstrap CI are computed the same way as the
counted rows (ideas 100 and 106 used to return one number; their CI was missing).

Visible. Idea 100: the host's labels stage (visible_train, visible_cap). Idea 106: the host's labels stage for the training
views; the host has no labels for the held-out views, so the tool's --mode labels is run here on them into out_dir.

Training answers of idea 106 use offset 0 for the features (as specified); the labels stay the host's (computed with the
per-view light offsets), so the two are not from one light set per view.

Reused host code, loaded by path, never edited or copied: idea 100 node_core.py (Tree, camera_features, walk_batch); idea
106 tiled_light_lists_core.py (grid_shape, tile_rects, tile_features, LIGHTS, read_arm_csv, arm_stats, header_problems).
The MLP is rebuilt with idea 106 run_flow.py's _mlp layer order. The host states (state.json) are read, never re-run.

No random draws. Only numpy and the standard library at import time; torch and onnxruntime are imported inside functions.

cfg keys read (main session adds them to configs/bucket_answer.json):
    idea100_state          "playground/_output/100_occlusion_node_pruning/full/state.json"
    idea100_source96_state "playground/_output/96_occlusion_size_tiers_all_meshes/full/state.json" (poses per mesh)
    idea100_tool           "build-variants/x100/bin/nosp_x100_node_pruning.exe"
    draw100                {directions 32, max_group 64, margin 0.01, width 1024, height 1024, draws 512, warmup 5,
                            repeats 20, order_seed 20261300, renderer_required "RTX 3080", allow_battery false}
    idea106_state          "playground/_output/106_tiled_light_lists/full/state.json"
    idea106_tool           "build-variants/x106/bin/nosp_x106_tiled_light_lists.exe"
    idea95_state           "playground/_output/95_occlusion_mesh_size_tiers/full/state.json" (unit radius, idea 106 only)
    image                  {width 1024, height 1024, tile 64}
    mlp_hidden             [128, 128]
    time106                {warmup 5, repeats 20, inner 64, order_seed 20261113, renderer_required "RTX 3080",
                            allow_battery false}
"""
from __future__ import annotations

import csv
import importlib.util
import json
import subprocess
import sys
from pathlib import Path
from types import ModuleType
from typing import Any, Dict, List, Mapping, Sequence, Tuple

import numpy as np

import bucket_answer_core as BC  # the timing-input writer (pure; no host code)

REPO = Path(__file__).resolve().parents[3]
NODE_CORE = "playground/100_occlusion_node_pruning/scripts/node_core.py"
TILED_CORE = "playground/106_tiled_light_lists/scripts/tiled_light_lists_core.py"
SHELL_BANDS_106 = (2.0, 4.0, 8.0)
DRAW_COLUMNS = ("view", "entry", "arm", "kept_triangles", "median_ns", "min_ns")
_HOST: Dict[str, ModuleType] = {}


# -- host modules and states ----------------------------------------------------------------------------------------

def _host(name: str, rel: str) -> ModuleType:
    """A host module, loaded by its path under a private name (cached). Nothing of the host is edited."""
    if name not in _HOST:
        path = REPO / rel
        if not path.is_file():
            raise ValueError(f"host module {rel} is missing")
        spec = importlib.util.spec_from_file_location(name, path)
        if spec is None or spec.loader is None:
            raise ValueError(f"cannot load host module {rel}")
        module = importlib.util.module_from_spec(spec)
        sys.modules[name] = module
        spec.loader.exec_module(module)
        _HOST[name] = module
    return _HOST[name]


def _stages(cfg: Mapping[str, Any], key: str) -> Tuple[Path, Dict[str, Any]]:
    """(the state's folder, its stages) of the host run named by cfg[key]. ValueError when the file is missing."""
    if key not in cfg:
        raise ValueError(f"cfg lacks {key!r}")
    path = REPO / str(cfg[key])
    if not path.is_file():
        raise ValueError(f"{cfg[key]} is missing: the host run must finish before the export")
    stages = json.loads(path.read_text(encoding="utf-8")).get("stages", {})
    return path.parent, stages


def _out(stages: Mapping[str, Any], name: str, host: str, *keys: Any) -> Any:
    """The outputs of one stage, then the nested keys, each checked. ValueError on the first missing one."""
    rec = stages.get(name)
    if not isinstance(rec, dict) or "outputs" not in rec:
        raise ValueError(f"{host} state has no outputs for stage {name!r}")
    cur: Any = rec["outputs"]
    for k in keys:
        key = str(k)
        if not isinstance(cur, dict) or key not in cur:
            raise ValueError(f"{host} state: stage {name!r} lacks {key!r}")
        cur = cur[key]
    return cur


def _tool(cfg: Mapping[str, Any], key: str) -> Path:
    path = REPO / str(cfg[key])
    if not path.is_file():
        raise ValueError(f"{cfg[key]} is not built")
    return path


def _repo_path(rel: Any) -> Path:
    p = Path(str(rel))
    return p if p.is_absolute() else REPO / p


def _image(cfg: Mapping[str, Any]) -> Tuple[int, int, int]:
    img = cfg["image"]
    return int(img["width"]), int(img["height"]), int(img["tile"])


def _unit_radius(cfg: Mapping[str, Any], mesh: str) -> float:
    _, stages = _stages(cfg, "idea95_state")
    r = float(_out(stages, "prepare", "idea 95", "meshes", mesh, "unit_radius"))
    if not (np.isfinite(r) and r > 0.0):
        raise ValueError(f"{mesh}: unit radius {r} is not positive")
    return r


# -- file readers and writers ---------------------------------------------------------------------------------------

def _read_poses(path: Path) -> np.ndarray:
    """(rows, 3) camera positions by the `index` column of a poses.csv (comment lines skipped)."""
    if not path.is_file():
        raise ValueError(f"{path} is missing")
    with open(path, encoding="utf-8", newline="") as f:
        lines = [line for line in f if not line.startswith("#")]
    rows = list(csv.DictReader(lines))
    if not rows:
        raise ValueError(f"{path} has no pose rows")
    index = np.asarray([int(r["index"]) for r in rows], np.int64)
    eye = np.asarray([[float(r["px"]), float(r["py"]), float(r["pz"])] for r in rows], np.float64)
    out = np.zeros((int(index.max()) + 1, 3), np.float64)
    out[index] = eye
    return out


def _read_rows(path: Path) -> np.ndarray:
    if not path.is_file():
        raise ValueError(f"{path} is missing")
    return np.asarray([int(v) for v in path.read_text(encoding="utf-8").split()], np.int64)


def _read_csv(path: Path, width: int) -> np.ndarray:
    if not path.is_file():
        raise ValueError(f"{path} is missing")
    arr = np.loadtxt(path, delimiter=",", skiprows=1, ndmin=2)
    if arr.shape[1] != width:
        raise ValueError(f"{path} has {arr.shape[1]} columns, expected {width}")
    return arr


def _read_u8(path: Path, rows: int, width: int) -> np.ndarray:
    if not path.is_file():
        raise ValueError(f"{path} is missing")
    raw = np.fromfile(path, np.uint8)
    if raw.size != rows * width:
        raise ValueError(f"{path} holds {raw.size} bytes, expected {rows} x {width}")
    return raw.reshape(rows, width)


def _read_f32(path: Path, count: int) -> np.ndarray:
    if not path.is_file():
        raise ValueError(f"{path} is missing")
    raw = np.fromfile(path, np.float32)
    if raw.size != count:
        raise ValueError(f"{path} holds {raw.size} floats, expected {count}")
    return raw


def _draw_rows(path: Path) -> Tuple[Dict[str, str], List[Dict[str, Any]]]:
    """PREFIX_draw.csv: (header, rows). '#' lines are the header (key=value pairs; renderer and vendor taken whole)."""
    if not path.is_file():
        raise ValueError(f"{path} was not written by the tool")
    with open(path, encoding="utf-8", newline="") as f:
        text = f.read().splitlines()
    header: Dict[str, str] = {}
    body: List[str] = []
    for line in text:
        if line.startswith("#"):
            t = line[1:].strip()
            if "=" not in t:
                continue
            key, value = t.split("=", 1)
            if key.strip() in ("renderer", "vendor"):
                header[key.strip()] = value.strip()
                continue
            for word in t.split():
                if "=" in word:
                    k, v = word.split("=", 1)
                    header[k.strip()] = v.strip()
        elif line.strip():
            body.append(line)
    reader = csv.DictReader(body)
    if tuple(reader.fieldnames or ()) != DRAW_COLUMNS:
        raise ValueError(f"{path}: columns {list(reader.fieldnames or [])} are not {list(DRAW_COLUMNS)}")
    rows = [{"view": int(r["view"]), "arm": r["arm"], "median_ns": float(r["median_ns"])} for r in reader]
    return header, rows


def _series(rows: Sequence[Mapping[str, Any]], arm: str, views: Sequence[int]) -> np.ndarray:
    """median_ns of one arm on each view (in the order of views). ValueError on a missing or repeated view."""
    seen: Dict[int, float] = {}
    for r in rows:
        if r["arm"] != arm:
            continue
        if int(r["view"]) in seen:
            raise ValueError(f"arm {arm!r} repeats view {r['view']}")
        seen[int(r["view"])] = float(r["median_ns"])
    missing = [v for v in views if int(v) not in seen]
    if missing:
        raise ValueError(f"arm {arm!r} is missing views {missing[:8]}")
    out = np.asarray([seen[int(v)] for v in views], np.float64)
    if not (np.isfinite(out).all() and (out > 0.0).all()):
        raise ValueError(f"arm {arm!r} has a median that is not finite and positive")
    return out


def _run(args: Sequence[Any], out_dir: Path, log_name: str) -> int:
    """Runs one tool command from the repo folder; stdout and stderr go to out_dir/log_name. Returns the exit code."""
    out_dir.mkdir(parents=True, exist_ok=True)
    with open(out_dir / log_name, "w", encoding="utf-8") as log:
        proc = subprocess.run([str(a) for a in args], cwd=str(REPO), stdout=log, stderr=subprocess.STDOUT, check=False)
    return int(proc.returncode)


def _num(v: Any) -> str:
    return f"{float(v):.17g}"


# -- geometry -------------------------------------------------------------------------------------------------------

def _unit(vec: np.ndarray) -> Tuple[np.ndarray, np.ndarray]:
    """(unit vectors, lengths) of (V, 3) vectors. ValueError for a zero vector (no direction)."""
    n = np.linalg.norm(vec, axis=1)
    if (n <= 0.0).any():
        raise ValueError("a view lies at the rig centre, which has no direction")
    return vec / n[:, None], n


def _nearest(values: np.ndarray, centres: Sequence[float]) -> np.ndarray:
    """Index of the nearest centre per value: the bands whose breakpoints are the midpoints of the centres."""
    c = np.asarray(centres, np.float64).reshape(-1)
    return np.argmin(np.abs(np.asarray(values, np.float64).reshape(-1)[:, None] - c[None, :]), axis=1).astype(np.int64)


def _direction_ids(dirs: np.ndarray) -> np.ndarray:
    """Same direction (rounded to 1e-6) -> same id; the ids are numbered by np.unique, so all >= 0."""
    key = np.round(np.asarray(dirs, np.float64), 6)
    _, inv = np.unique(key, axis=0, return_inverse=True)
    return np.asarray(inv).reshape(-1).astype(np.int64)


def _save(out_dir: Any, mesh: str, seed: int, arrays: Dict[str, Any]) -> Path:
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    path = out / f"{mesh}__seed{int(seed)}.npz"
    np.savez(path, kind=np.asarray("mask"), **arrays)
    return path


def _mlp(torch: Any, inputs: int, outputs: int, hidden: Sequence[int]) -> Any:
    """idea 106 run_flow.py's _mlp: Linear and ReLU per hidden width, then the output Linear."""
    layers: List[Any] = []
    width = inputs
    for h in hidden:
        layers += [torch.nn.Linear(width, int(h)), torch.nn.ReLU()]
        width = int(h)
    layers.append(torch.nn.Linear(width, outputs))
    return torch.nn.Sequential(*layers)


def _export_mlp_onnx(torch: Any, net: Any, tiles: int, path: Path) -> Path:
    """The idea 106 MLP as an ONNX file for the lookup tool's every-frame arm: input (1, tiles x 7) features, output
    (1, tiles x L) probabilities (sigmoid of the logits, as keep = sigmoid(logit) >= tau). CPU export, the legacy exporter
    (dynamo=False), opset 17. Written in the export folder; nothing of the host is edited."""
    feats = int(net[0].in_features)

    class _Batch1(torch.nn.Module):
        def __init__(self, inner: Any):
            super().__init__()
            self.inner = inner

        def forward(self, x: Any) -> Any:
            z = self.inner(x.reshape(-1, feats))  # (tiles, L) logits
            return torch.sigmoid(z).reshape(1, -1)

    module = _Batch1(net).eval()
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with torch.no_grad():
        torch.onnx.export(module, torch.zeros(1, tiles * feats), str(path), input_names=["features"],
                          output_names=["keep_prob"], opset_version=17, dynamo=False)
    if not path.is_file():
        raise ValueError(f"the ONNX export wrote no file: {path}")
    return path


# -- idea 100 -------------------------------------------------------------------------------------------------------

def export_idea100(cfg: dict, out_dir: Path, mesh: str, seed: int) -> Path:
    """Training and held-out answers of idea 100's network for one mesh and seed.

    Training views: the host's training rows (labels stage), camera_features -> ONNX (CPU, one thread) -> walk_batch at the
    host's tau -> keep = kept | ~removable. Held-out views: the host's cap_far_rows, the same way. visible: the host's
    labels stage (visible_train, visible_cap). shell: the nearest of the mesh's distances (see the module docstring).
    Reads cfg: idea100_state, idea100_source96_state. ValueError on missing files or shape mismatches.
    """
    import onnxruntime as ort  # CPU provider, one thread, as idea 100's train_nodes.predict_keep

    Q = _host("bucket_host_node_core", NODE_CORE)
    seed = int(seed)
    root, stages = _stages(cfg, "idea100_state")
    info = _out(stages, "source", "idea 100", "meshes", mesh)
    tree_rec = _out(stages, "tree", "idea 100", "trees", mesh)
    lab = _out(stages, "labels", "idea 100", "labels", mesh)
    trained = _out(stages, "train", "idea 100", "trained", mesh)
    if str(seed) not in trained:
        raise ValueError(f"idea 100 has no network for seed {seed} on {mesh}")
    rec = trained[str(seed)]
    _, stages96 = _stages(cfg, "idea100_source96_state")
    poses_rel = _out(stages96, "inputs", "idea 96", "meshes", mesh, "poses")

    with np.load(root / tree_rec["file"]) as z:
        tree = Q.Tree(left=z["left"], right=z["right"], group=z["group"], box_min=z["box_min"], box_max=z["box_max"],
                      triangles=z["triangles"])
        removable = np.asarray(z["removable"], bool)
    groups = int(removable.size)
    onnx_path = root / rec["onnx"]
    if not onnx_path.is_file():
        raise ValueError(f"{onnx_path} is missing")
    tau = float(rec["tau"])
    rig = np.asarray(info["rig_centre"], np.float64).reshape(3)
    unit_radius = float(info["unit_radius"])
    dists = np.asarray(info["distances"], np.float64).reshape(-1)
    if not (1 <= dists.size <= 6):
        raise ValueError(f"{mesh}: {dists.size} shell distances, the bands are 0..5")

    rows_tr = _read_rows(root / lab["rows_train"])
    rows_ho = _read_rows(root / lab["rows_cap"])
    if rows_tr.size == 0 or rows_ho.size == 0:
        raise ValueError(f"{mesh}: no training or no held-out rows")
    if not np.array_equal(rows_ho, np.asarray(info["cap_far_rows"], np.int64)):
        raise ValueError(f"{mesh}: the labelled held-out rows differ from idea 96's cap_far_rows")
    vis_tr = _read_u8(root / lab["visible_train"], rows_tr.size, groups)
    vis_ho = _read_u8(root / lab["visible_cap"], rows_ho.size, groups)

    poses = _read_poses(_repo_path(poses_rel))
    if max(int(rows_tr.max()), int(rows_ho.max())) >= poses.shape[0]:
        raise ValueError(f"{mesh}: a row is past the end of its poses.csv")
    cam_tr, cam_ho = poses[rows_tr], poses[rows_ho]

    opts = ort.SessionOptions()
    opts.intra_op_num_threads = 1
    opts.inter_op_num_threads = 1
    sess = ort.InferenceSession(str(onnx_path), opts, providers=["CPUExecutionProvider"])

    def keep_decision(cams: np.ndarray) -> np.ndarray:
        feats = Q.camera_features(cams, rig, unit_radius)
        prob = np.asarray(sess.run(["keep_prob"], {"camera": feats})[0], np.float32).reshape(feats.shape[0], -1)
        kept, _ = Q.walk_batch(prob, tau, tree)  # ValueError when the node count does not match the tree
        return (kept | ~removable[None, :]).astype(np.uint8)

    keep = np.vstack([keep_decision(cam_tr), keep_decision(cam_ho)])
    # Timing inputs (2026-11-16): the held-out cameras' features and the ONNX file; out_dim = the network's outputs (nodes).
    feats_ho = np.asarray(Q.camera_features(cam_ho, rig, unit_radius), np.float32)
    out_dim = int(np.asarray(sess.run(["keep_prob"], {"camera": feats_ho[:1]})[0]).reshape(1, -1).shape[1])
    BC.write_timing_inputs(out_dir, mesh, seed, "mask", onnx=onnx_path.resolve(), features=feats_ho, out_dim=out_dim,
                           decode=f"prob:{tau!r}")
    visible = np.vstack([vis_tr, vis_ho])
    cams = np.vstack([cam_tr, cam_ho])
    dirs, dist = _unit(cams - rig)
    split = np.asarray(["train"] * rows_tr.size + ["heldout"] * rows_ho.size, dtype=str)
    n_views = cams.shape[0]
    arrays = {
        "view": np.arange(n_views, dtype=np.int64),
        "direction": dirs.astype(np.float64),
        "direction_id": _direction_ids(dirs),
        "shell": _nearest(dist, dists),
        "split": split,
        "keep": keep,
        "visible": visible,
        "pose_row": np.concatenate([rows_tr, rows_ho]).astype(np.int64),
        "tau": np.float64(tau),
        "seed": np.int64(seed),
    }
    return _save(out_dir, mesh, seed, arrays)


def bucket_viewmask_file(keep_per_view: np.ndarray, path: Path) -> Path:
    """Writes the bucket's keep rows of the held-out views as idea 100's viewmask: raw uint8 (views, G) row-major, 1 = REMOVE
    (node_core.viewmask_rows marks the removed groups with 1). remove = 1 - keep, so a non-removable group (kept 1) is never
    removed. Pass the held-out rows of the table, in the order of idea 96's cap_far_rows. ValueError on a non-binary array."""
    keep = np.asarray(keep_per_view)
    if keep.ndim != 2:
        raise ValueError(f"keep must be (views, G), got {keep.shape}")
    if not np.isin(keep, (0, 1)).all():
        raise ValueError("keep must hold only 0 and 1")
    remove = np.where(keep > 0, 0, 1).astype(np.uint8)
    out = Path(path)
    out.parent.mkdir(parents=True, exist_ok=True)
    np.ascontiguousarray(remove).tofile(out)
    return out


def timed_views_100(cfg: dict, mesh: str, seed: int, bucket_viewmask: Path, out_dir: Path) -> Tuple[np.ndarray, np.ndarray]:
    """Per held-out view (idea 96's cap_far_rows order): (bucket draw median_ns, every-frame network draw median_ns) of idea
    100, for the mesh. The caller sums them (the ratio) and bootstraps over whole directions (added 2026-11-16).

    Runs idea 100's tool in draw mode with the host's draw arms (the host's tool_arguments form).

    Runs idea 100's tool in draw mode with the host's draw arms: backface=backface_point, net_seed<S>=viewmask:<host file> for
    every host seed, and bucket_seed<S>=viewmask:<bucket_viewmask>, with the host's arguments (idea 92's tool_arguments form,
    copied). Ratio = sum over held-out views of the bucket arm's median_ns / the same sum of the host's net_seed<S> arm (the
    every-frame network of the same seed). Output in out_dir: tool.log, view_rows.txt, run_draw.csv. ValueError on missing
    rows, a wrong renderer or no AC power.
    """
    seed = int(seed)
    root, stages = _stages(cfg, "idea100_state")
    info = _out(stages, "source", "idea 100", "meshes", mesh)
    groups = int(_out(stages, "tree", "idea 100", "trees", mesh, "groups"))
    masks = _out(stages, "masks", "idea 100", "masks", mesh)
    if str(seed) not in masks:
        raise ValueError(f"idea 100 has no viewmask for seed {seed} on {mesh}")
    _, stages96 = _stages(cfg, "idea100_source96_state")
    poses = _repo_path(_out(stages96, "inputs", "idea 96", "meshes", mesh, "poses"))
    cap = [int(v) for v in info["cap_far_rows"]]
    bucket = Path(bucket_viewmask)
    if not bucket.is_file() or bucket.stat().st_size != len(cap) * groups:
        raise ValueError(f"{bucket} must be {len(cap)} x {groups} uint8 bytes (held-out views x groups)")
    tool = _tool(cfg, "idea100_tool")
    d = cfg["draw100"]
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    rows_file = out / "view_rows.txt"
    rows_file.write_text("".join(f"{v}\n" for v in cap), encoding="utf-8")
    prefix = out / "run"

    arms: List[str] = ["--arm", "backface=backface_point"]
    for s in sorted(masks, key=int):
        arms += ["--arm", f"net_seed{int(s)}=viewmask:{root / masks[s]['viewmask']}"]
    arms += ["--arm", f"bucket_seed{seed}=viewmask:{bucket}"]
    args = [tool, *[str(a) for a in info["mesh_args"]],
            "--target", ",".join(_num(v) for v in info["rig_centre"]),
            "--shell-distances", ",".join(_num(v) for v in info["distances"]),
            "--directions", str(int(d["directions"])), "--max-group", str(int(d["max_group"])),
            "--margin", _num(d["margin"]), "--poses", str(poses), "--view-rows", str(rows_file), "--out", str(prefix),
            "--width", str(int(d["width"])), "--height", str(int(d["height"])), "--fovy", _num(info["fovy"]),
            "--warmup", str(int(d["warmup"])), "--repeats", str(int(d["repeats"])),
            "--order-seed", str(int(d["order_seed"])), *arms, "--draws", str(int(d["draws"]))]
    rc = _run(args, out, "tool.log")
    if rc == 3:
        raise ValueError(f"{mesh}: the tool reports no AC power; plug in and re-run")
    header, rows = _draw_rows(out / "run_draw.csv")
    renderer = header.get("renderer", "")
    if str(d["renderer_required"]) not in renderer:
        raise ValueError(f"{mesh}: renderer {renderer!r} does not contain {d['renderer_required']!r}")
    if not d["allow_battery"] and (header.get("power_start") != "1" or header.get("power_end") != "1"):
        raise ValueError(f"{mesh}: the run was not on AC power")
    bucket_draw = _series(rows, f"bucket_seed{seed}", cap)
    net_draw = _series(rows, f"net_seed{seed}", cap)
    return bucket_draw, net_draw


# -- idea 106 -------------------------------------------------------------------------------------------------------

def export_idea106(cfg: dict, out_dir: Path, mesh: str, seed: int) -> Path:
    """Training and held-out answers of idea 106's network for one mesh and seed (pairs = 256 tiles x 128 lights).

    Training views: the host's train cameras with offset 0 (tile_features around the rig centre) -> the host's .pt MLP
    (torch, CPU) -> keep = sigmoid(logit) >= tau. tau: the host's calibrate output for net_seed<S> (state.json of idea 106).
    Held-out views: the host's probs_net_seed<S>.bin (float32 (views, 256, 128)) >= tau. visible: the host's labels for the
    training views; the held-out labels are made by the tool's --mode labels into out_dir (the host has none).
    shell: distance / unit radius, nearest of 2, 4, 8 -> 0, 1, 2. Reads cfg: idea106_state, idea106_tool, idea95_state, image,
    mlp_hidden. ValueError on missing files or shape mismatches.
    """
    import torch  # training weights, CPU

    Q = _host("bucket_host_tiled_core", TILED_CORE)
    seed = int(seed)
    root, stages = _stages(cfg, "idea106_state")
    info = _out(stages, "source", "idea 106", "meshes", mesh)
    scene = _out(stages, "scene", "idea 106", "scene", mesh)
    model_rel = _out(stages, "train", "idea 106", "models", mesh, str(seed))
    tau = float(_out(stages, "calibrate", "idea 106", "calibration", mesh, "taus", f"net_seed{seed}"))
    probs = _out(stages, "probs", "idea 106", "probs", mesh)
    lab = _out(stages, "labels", "idea 106", "labels", mesh)
    W, H, TILE = _image(cfg)
    rects = Q.tile_rects(W, H, TILE)
    tiles = int(rects.shape[0])
    L = int(Q.LIGHTS)
    rig = np.asarray(info["rig_centre"], np.float64).reshape(3)
    region = float(scene["region_radius"])
    unit_radius = _unit_radius(cfg, mesh)

    cam_tr = _read_csv(root / scene["train"]["cameras"], 7)
    cam_ho = _read_csv(root / scene["held_out"]["cameras"], 7)
    n_tr, n_ho = int(cam_tr.shape[0]), int(cam_ho.shape[0])
    if n_tr == 0 or n_ho == 0:
        raise ValueError(f"{mesh}: no training or no held-out views")

    # training answers: offset 0, the host's network, the host's tau
    feats = Q.tile_features(cam_tr, rects, W, H, rig, region)
    net = _mlp(torch, 7, L, [int(h) for h in cfg["mlp_hidden"]])
    net.load_state_dict(torch.load(root / model_rel, map_location="cpu"))
    net.eval()
    with torch.no_grad():
        p_tr = torch.sigmoid(net(torch.from_numpy(feats.reshape(-1, feats.shape[-1])))).numpy()
    keep_tr = (np.asarray(p_tr, np.float32).reshape(n_tr, tiles * L) >= tau).astype(np.uint8)

    # held-out answers: the host's probabilities of the same network
    p_ho = _read_f32(root / probs["probs"][f"net_seed{seed}"], n_ho * tiles * L).reshape(n_ho, tiles * L)
    keep_ho = (p_ho >= tau).astype(np.uint8)

    # Timing inputs (2026-11-16): the held-out cameras' tile features (offset 0, as the training answers), and the MLP as an
    # ONNX file taking one row of tiles x 7 features and giving the tiles x L probabilities (the tool's batch 1).
    feats_ho = Q.tile_features(cam_ho, rects, W, H, rig, region).reshape(n_ho, tiles * 7).astype(np.float32)

    # visible: training from the host's labels; held-out from the tool's labels mode
    if int(lab["train"]["views"]) != n_tr:
        raise ValueError(f"{mesh}: the host's train labels cover {lab['train']['views']} views, the cameras {n_tr}")
    vis_tr = _read_u8(root / lab["train"]["labels"], n_tr, tiles * L)
    out = Path(out_dir)
    tool = _tool(cfg, "idea106_tool")
    prefix = out / "held_out"
    args = [tool, "--lights", root / scene["lights"], "--cameras", root / scene["held_out"]["cameras"],
            "--offsets", root / scene["held_out"]["offsets"], "--out", prefix, "--mode", "labels",
            "--width", str(W), "--height", str(H), "--tile", str(TILE)]
    if _run(args, out, "held_out_labels.log") != 0:
        raise ValueError(f"{mesh}: the tool's labels mode failed for the held-out views (see held_out_labels.log)")
    vis_ho = _read_u8(Path(f"{prefix}_labels.bin"), n_ho, tiles * L)
    onnx_path = _export_mlp_onnx(torch, net, tiles, out / f"{mesh}__seed{seed}__mlp.onnx")
    BC.write_timing_inputs(out, mesh, seed, "mask", onnx=onnx_path.resolve(), features=feats_ho, out_dim=tiles * L,
                           decode=f"prob:{tau!r}")

    dirs, _ = _unit(np.vstack([cam_tr[:, :3], cam_ho[:, :3]]) - rig)
    dist = np.linalg.norm(np.vstack([cam_tr[:, :3], cam_ho[:, :3]]) - rig, axis=1)
    arrays = {
        "view": np.arange(n_tr + n_ho, dtype=np.int64),
        "direction": dirs.astype(np.float64),
        "direction_id": _direction_ids(dirs),
        "shell": _nearest(dist / unit_radius, SHELL_BANDS_106),
        "split": np.asarray(["train"] * n_tr + ["heldout"] * n_ho, dtype=str),
        "keep": np.vstack([keep_tr, keep_ho]),
        "visible": np.vstack([vis_tr, vis_ho]),
        "camera_row": np.concatenate([np.arange(n_tr), np.arange(n_ho)]).astype(np.int64),
        "tau": np.float64(tau),
        "seed": np.int64(seed),
    }
    return _save(out_dir, mesh, seed, arrays)


def bucket_probs_file(keep_per_view: np.ndarray, path: Path) -> Path:
    """Writes the bucket's keep rows of the held-out views as idea 106's probs file: raw float32 (views, 256, 128), the
    same layout as the host's probs_net_seed<S>.bin. The bucket decision is written as 1.0 (keep) and 0.0 (drop), so the
    learned arm keeps a pair exactly when it is 1.0 at any tau in (0, 1]; use tau 0.5 in timed_ratio_106. Rows in the order
    of idea 96's cap_far_rows. ValueError on a non-binary array or a column count other than 256 x 128."""
    keep = np.asarray(keep_per_view)
    if keep.ndim != 2:
        raise ValueError(f"keep must be (views, pairs), got {keep.shape}")
    if not np.isin(keep, (0, 1)).all():
        raise ValueError("keep must hold only 0 and 1")
    Q = _host("bucket_host_tiled_core", TILED_CORE)
    across, down = Q.grid_shape(1024, 1024, 64)  # the host's image and tile (configs/tiled_light_lists.json)
    L = int(Q.LIGHTS)
    if keep.shape[1] != across * down * L:
        raise ValueError(f"keep has {keep.shape[1]} pairs per view, expected {across * down} tiles x {L} lights")
    probs = keep.astype(np.float32).reshape(keep.shape[0], across * down, L)
    out = Path(path)
    out.parent.mkdir(parents=True, exist_ok=True)
    np.ascontiguousarray(probs).tofile(out)
    return out


def timed_views_106(cfg: dict, mesh: str, seed: int, bucket_probs: Path, tau: float,
                    out_dir: Path) -> Tuple[np.ndarray, np.ndarray]:
    """Per held-out view: (bucket build median_ns, every-frame network build median_ns) of idea 106 (added 2026-11-16; the
    caller sums them and bootstraps over whole directions).

    Runs idea 106's tool in --mode time with the host's learned arms (every net_seed<S> of the host, const and dist, each
    with its calibrated tau, copied from the host's probs and calibrate outputs) plus bucket=learned:<bucket_probs>:<tau>,
    with the host's arguments (the time command of run_flow.py's time_stage). Ratio = sum over held-out views of the bucket
    arm's median_ns / the same sum of the host's net_seed<S> arm (the every-frame network of the same seed). The exact
    baseline arms (full, full_b) are drawn by the tool itself. Output in out_dir: tool.log, run_lights.csv.
    ValueError on missing rows, a wrong renderer, no AC power or a header problem.
    """
    Q = _host("bucket_host_tiled_core", TILED_CORE)
    seed = int(seed)
    root, stages = _stages(cfg, "idea106_state")
    scene = _out(stages, "scene", "idea 106", "scene", mesh)
    probs = _out(stages, "probs", "idea 106", "probs", mesh)
    taus = _out(stages, "calibrate", "idea 106", "calibration", mesh, "taus")
    W, H, TILE = _image(cfg)
    tiles = int(Q.grid_shape(W, H, TILE)[0] * Q.grid_shape(W, H, TILE)[1])
    L = int(Q.LIGHTS)
    V = int(probs["views"])
    bucket = Path(bucket_probs)
    if not bucket.is_file() or bucket.stat().st_size != V * tiles * L * 4:
        raise ValueError(f"{bucket} must be float32 ({V}, {tiles}, {L})")
    tool = _tool(cfg, "idea106_tool")
    t = cfg["time106"]
    arms: List[str] = []
    for key, rel in probs["probs"].items():  # the host's learned arms: net_seed<S>, const, dist
        arms += ["--arm", f"{key}=learned:{root / rel}:{float(taus[key])!r}"]
    arms += ["--arm", f"bucket=learned:{bucket}:{float(tau)!r}"]
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    prefix = out / "run"
    args = [tool, "--lights", root / scene["lights"], "--cameras", root / scene["held_out"]["cameras"],
            "--offsets", root / scene["held_out"]["offsets"], "--out", prefix, "--mode", "time",
            "--width", str(W), "--height", str(H), "--tile", str(TILE),
            "--warmup", str(int(t["warmup"])), "--repeats", str(int(t["repeats"])), "--inner", str(int(t["inner"])),
            "--order-seed", str(int(t["order_seed"])), *arms]
    rc = _run(args, out, "tool.log")
    if rc == 3:
        raise ValueError(f"{mesh}: the tool reports no AC power; plug in and re-run")
    csv_path = Path(f"{prefix}_lights.csv")
    if not csv_path.is_file():
        raise ValueError(f"{mesh}: the tool wrote no {csv_path.name} (exit {rc})")
    header, rows = Q.read_arm_csv(csv_path)
    renderer = header.get("renderer", "")
    if str(t["renderer_required"]) not in renderer:
        raise ValueError(f"{mesh}: renderer {renderer!r} does not contain {t['renderer_required']!r}")
    problems = Q.header_problems(header, order_seed=int(t["order_seed"]), warmup=int(t["warmup"]),
                                 repeats=int(t["repeats"]), inner=int(t["inner"]),
                                 allow_battery=bool(t["allow_battery"]))
    if problems:
        raise ValueError(f"{mesh}: lights.csv header: " + "; ".join(problems))
    bucket_ns = np.asarray(Q.arm_stats(rows, "bucket", V)["median"], np.float64)
    net_ns = np.asarray(Q.arm_stats(rows, f"net_seed{seed}", V)["median"], np.float64)
    return bucket_ns, net_ns
