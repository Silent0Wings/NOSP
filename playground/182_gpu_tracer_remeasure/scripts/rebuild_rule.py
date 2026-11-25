"""Idea 182: which trees each winner's arms trace, and the recorded numbers a rebuilt tree must reproduce.

Pure rules first (rows in, rows out; tested on made-up numbers), then thin readers of the winners' recorded files.
Nothing of a winner is edited or re-run: its records are read, and its trees are rebuilt by the tool from the recipes
written here (cpp/src/x182_rebuild.hpp names every recipe kind).

A "unit" is one mesh of one winner family:
    trees    [(id, kind, arg, ...)]                the tool's --trees file
    arms     [(view, arm, tree, fallback)]         the tool's --arms file; a view's lines are consecutive
    targets  {(view, arm, jitter): (kind, value)}  kind "counts": (box tests, triangle tests), exact;
                                                   kind "cost": the recorded counted cost, within a relative tolerance
    groups   {view: direction id}                  the bootstrap resamples whole directions

Winners and their recipes (premise table of the plan):
    75 / 81   default SAH, plain bvh-index, the joined tree of the view's picked plane (rejected plane -> plain)
    56 / 62   default SAH, the classifier's root plane + SAH below, the best constant plane (rejected -> default SAH)
    47 / 61   default SAH, H1, H0 and the heuristic: up to 7 axis planes per view + SAH below
    14        its three binary-tree entrants: flatbvh-sah, bvh-index, tinybvh
    09 / 59   not rebuilt: see NOT_FEASIBLE
"""
from __future__ import annotations

import csv
import importlib.util
import json
from pathlib import Path
from typing import Any, Dict, Iterable, List, Mapping, Sequence, Tuple

import numpy as np

PLANES = 153
CONSTANT_CELL = 73          # winner 56's best constant plane: axis 1, t = 0.44
AA_ARM, BASE_ARM = "sah_b", "sah"

NOT_FEASIBLE = {
    "09": ("its recorded cost is a ray count through boxes (RecursiveTreeCost: no closest-hit pruning), not a traversal, "
           "so no traced tree can reproduce it; the model's split planes are not stored either. Its heuristic baseline "
           "with SAH below is winner 47's heuristic arm, which is timed"),
    "59": "the same tool and cost as winner 09 on 1024 views: not a traversal; see winner 09",
    "14_oracle": "winner 14's per-view oracle root plane is not recorded, so that entrant is not rebuilt",
    "14_other": "winner 14's grid, R-tree and oriented-box entrants are not binary trees: they need other shaders (out of scope)",
}

Tree = Tuple[str, ...]
ArmRow = Tuple[int, str, str, str]


def pick_views(views: Sequence[int], cap: int) -> List[int]:
    """At most `cap` of `views`, evenly spaced over their sorted order (all of them when there are fewer)."""
    ordered = sorted({int(v) for v in views})
    if cap <= 0 or len(ordered) <= cap:
        return ordered
    idx = np.floor(np.arange(cap) * (len(ordered) / cap)).astype(int)
    return [ordered[i] for i in idx]


def cell_plane(cell: int) -> Tuple[int, str]:
    """(axis, t as text) of an AxisFamily(50) cell: cell = axis * 51 + step, t = float32(step) / float32(50)."""
    if not 0 <= int(cell) < PLANES:
        raise ValueError(f"cell {cell} is not a plane 0..{PLANES - 1}")
    axis, step = divmod(int(cell), 51)
    return axis, f"{float(np.float32(step) / np.float32(50)):.9g}"


def root75(views: Sequence[int], picks: Sequence[int], bucket: int = 4, bins: int = 16) -> Tuple[List[Tree], List[ArmRow]]:
    """Winner 75's four arms per view (idea 80's arms): sah, sah_b (a separate copy: the A/A control), plain, pick."""
    if len(views) != len(picks):
        raise ValueError("one pick per view")
    trees: List[Tree] = [("sah", "sah", str(bucket), "48", str(bins)), ("sah_b", "copy", "sah"),
                         ("plain", "plain", str(bucket), "48", str(bins))]
    for p in sorted({int(p) for p in picks}):
        if not 0 <= p < PLANES:
            raise ValueError(f"pick {p} is not a plane 0..{PLANES - 1}")
        trees.append((f"j{p}", "joined", str(p), str(bucket), str(bins)))
    arms: List[ArmRow] = []
    for i in sorted(range(len(views)), key=lambda i: (int(picks[i]), int(views[i]))):  # a tree serves a run of views
        v, p = int(views[i]), int(picks[i])
        arms += [(v, "sah", "sah", ""), (v, "sah_b", "sah_b", ""), (v, "plain", "plain", ""), (v, "pick", f"j{p}", "plain")]
    return trees, arms


def cls62(rows: Iterable[Tuple[int, str, int]], views: Sequence[int]) -> Tuple[List[Tree], List[ArmRow]]:
    """Winner 62's arms (view, arm, candidate) for the chosen views: classifier and constant are a root plane with SAH
    below; a rejected plane is traced as the default SAH tree (the winner's rule); sah is candidate -1."""
    want = {int(v) for v in views}
    by_view: Dict[int, Dict[str, int]] = {}
    for v, arm, cand in rows:
        if int(v) in want:
            by_view.setdefault(int(v), {})[arm] = int(cand)
    trees: List[Tree] = [("sah", "sah", "4", "48", "16"), ("sah_b", "copy", "sah")]
    cells = sorted({c for arms in by_view.values() for a, c in arms.items() if a != "sah"})
    for c in cells:
        axis, t = cell_plane(c)
        trees.append((f"c{c}", "rootsplit", str(axis), t))
    arms: List[ArmRow] = []
    for v in sorted(by_view):
        got = by_view[v]
        if set(got) != {"classifier", "sah", "constant"} or got["sah"] != -1:
            raise ValueError(f"view {v}: expected the arms classifier, sah (-1) and constant, got {got}")
        arms += [(v, "sah", "sah", ""), (v, "sah_b", "sah_b", ""), (v, "classifier", f"c{got['classifier']}", "sah"),
                 (v, "constant", f"c{got['constant']}", "sah")]
    return trees, arms


def planes_text(rows: Sequence[Tuple[int, int, str]]) -> str:
    """`node:axis:t;...` of one view's prediction rows (node in label heap order, t as the text of the record)."""
    seen = set()
    parts = []
    for node, axis, t in sorted(rows, key=lambda r: int(r[0])):
        if not 0 <= int(node) < 7 or int(axis) not in (0, 1, 2) or int(node) in seen:
            raise ValueError(f"bad or repeated node {node} (axis {axis})")
        seen.add(int(node))
        parts.append(f"{int(node)}:{int(axis)}:{t}")
    for node in seen:
        if node and (node - 1) // 2 not in seen:
            raise ValueError(f"node {node} sits under an absent parent")
    return ";".join(parts)


def hyb61(pred: Mapping[str, Mapping[int, Sequence[Tuple[int, int, str]]]], views: Sequence[int]) -> Tuple[List[Tree], List[ArmRow]]:
    """Winners 47 and 61: per view, one tree per arm of `pred` ({arm: {view: [(node, axis, t), ...]}}), SAH below."""
    trees: List[Tree] = [("sah", "sah", "4", "48", "16"), ("sah_b", "copy", "sah")]
    arms: List[ArmRow] = []
    names = sorted(pred)
    for v in sorted(int(v) for v in views):
        if any(v not in pred[a] for a in names):
            raise ValueError(f"view {v} has no prediction for one of {names}")
        arms += [(v, "sah", "sah", ""), (v, "sah_b", "sah_b", "")]
        for a in names:
            trees.append((f"{a}_v{v}", "planes", str(v), planes_text(pred[a][v])))
            arms.append((v, a, f"{a}_v{v}", "sah"))
    return trees, arms


def struct14(views: Sequence[int]) -> Tuple[List[Tree], List[ArmRow]]:
    """Winner 14's binary-tree entrants, built once (bucket 8, depth 12, 16 bins, as its flow passed them)."""
    trees: List[Tree] = [("sah", "sah", "8", "12", "16"), ("sah_b", "copy", "sah"), ("bvh_index", "plain", "8", "12", "16"),
                         ("tinybvh", "tiny")]
    arms: List[ArmRow] = []
    for v in sorted(int(v) for v in views):
        arms += [(v, "sah", "sah", ""), (v, "sah_b", "sah_b", ""), (v, "bvh_index", "bvh_index", ""), (v, "tinybvh", "tinybvh", "")]
    return trees, arms


def check_case(views: Sequence[int], plane: int = CONSTANT_CELL) -> Tuple[List[Tree], List[ArmRow]]:
    """The plan's picture-check trees: default SAH, plain bvh-index and one joined tree."""
    trees: List[Tree] = [("sah", "sah", "4", "48", "16"), ("plain", "plain", "4", "48", "16"), (f"j{plane}", "joined", str(plane), "4", "16")]
    arms: List[ArmRow] = []
    for v in sorted(int(v) for v in views):
        arms += [(v, "sah", "sah", ""), (v, "plain", "plain", ""), (v, "joined", f"j{plane}", "plain")]
    return trees, arms


def write_unit(folder: Path, trees: Sequence[Tree], arms: Sequence[ArmRow]) -> Tuple[Path, Path]:
    folder.mkdir(parents=True, exist_ok=True)
    ids = [t[0] for t in trees]
    if len(set(ids)) != len(ids):
        raise ValueError("a tree id appears twice")
    known = set(ids)
    for v, arm, tree, fallback in arms:
        if tree not in known or (fallback and fallback not in known):
            raise ValueError(f"view {v} arm {arm}: unknown tree {tree!r} or fallback {fallback!r}")
    tp, ap = folder / "trees.csv", folder / "arms.csv"
    tp.write_text("id,kind,args\n" + "".join(",".join(t) + "\n" for t in trees), encoding="utf-8")
    ap.write_text("view,arm,tree,fallback\n" + "".join(f"{v},{a},{t},{f}\n" for v, a, t, f in arms), encoding="utf-8")
    return tp, ap


# ---- parity: a rebuilt tree against the winner's record ---------------------------------------------------------------

def parity(count_rows: Sequence[Mapping[str, Any]], targets: Mapping[Tuple[int, str, int], Tuple[str, Any]],
           tolerance: float) -> Dict[str, Dict[str, Any]]:
    """Per arm: how its CPU-kernel counts (the tool's count mode, layout n32 rows) compare with the record.
    {arm: {"rows", "missing", "bad", "worst_rel", "ok", "example"}}. An arm is ok when every recorded (view, jitter)
    has a row and none is off: counts exactly, a cost within `tolerance` (relative). A target without a row counts as
    missing; a row without a target is not judged."""
    got: Dict[Tuple[int, str, int], Mapping[str, Any]] = {}
    for r in count_rows:
        if r["layout"] == "n32":
            got[(int(r["view"]), str(r["arm"]), int(r["jitter"]))] = r
    out: Dict[str, Dict[str, Any]] = {}
    for (view, arm, jitter), (kind, want) in sorted(targets.items()):
        s = out.setdefault(arm, {"rows": 0, "missing": 0, "bad": 0, "worst_rel": 0.0, "ok": True, "example": ""})
        r = got.get((view, arm, jitter))
        if r is None:
            s["missing"] += 1
            continue
        s["rows"] += 1
        if kind == "counts":
            have = (int(r["cpu_box"]), int(r["cpu_tri"]))
            off = have != (int(want[0]), int(want[1]))
            rel = 0.0 if not off else float("inf")
        else:
            have = float(r["cpu_composite"])
            rel = abs(have / float(want) - 1.0) if float(want) > 0.0 else float("inf")
            off = not rel <= tolerance
        if kind == "cost":
            s["worst_rel"] = max(s["worst_rel"], rel)
        if off:
            s["bad"] += 1
            if not s["example"]:
                s["example"] = f"view {view} jitter {jitter}: rebuilt {have}, recorded {want}"
    for s in out.values():
        s["ok"] = s["rows"] > 0 and s["missing"] == 0 and s["bad"] == 0
    return out


def drop_arms(arms: Sequence[ArmRow], failed: Iterable[str]) -> List[ArmRow]:
    """The arms file without the arms that did not reproduce their record (they are not timed)."""
    bad = set(failed)
    return [row for row in arms if row[1] not in bad]


# ---- readers of the winners' records (read only) ------------------------------------------------------------------------

def read_counts(path: Path) -> List[Dict[str, str]]:
    """The tool's PREFIX_count.csv, PREFIX_verify.csv or PREFIX_shot.csv rows."""
    lines = [ln for ln in Path(path).read_text(encoding="utf-8").splitlines() if ln and not ln.startswith("#")]
    return list(csv.DictReader(lines))


def load_root75(picks_npz: Path, timing_csv: Path, cap: int):
    """Winners 75/81 (and idea 80's bunny and dragons): the recorded picks of the held-out views and the counted cost
    idea 80's timer wrote for every (view, arm)."""
    z = np.load(picks_npz)
    views, picks, dirs = [int(v) for v in z["cap"]], [int(p) for p in z["picks"]], [int(d) for d in z["direction_id"]]
    keep = set(pick_views(views, cap))
    sel = [i for i, v in enumerate(views) if v in keep]
    trees, arms = root75([views[i] for i in sel], [picks[i] for i in sel])
    targets: Dict[Tuple[int, str, int], Tuple[str, Any]] = {}
    lines = [ln for ln in Path(timing_csv).read_text(encoding="utf-8").splitlines() if ln and not ln.startswith("#")]
    for r in csv.DictReader(lines):
        if int(r["view"]) in keep:
            targets[(int(r["view"]), r["arm"], 0)] = ("cost", float(r["composite"]))
    groups = {views[i]: dirs[i] for i in sel}
    return trees, arms, targets, groups


def load_cls62(arms_csv: Path, scorer_csv: Path, cap: int):
    """Winners 56/62: seed 1337's arms and the scorer's box and triangle tests for every jitter (56's own costs are
    the jitter 0 rows: the scorer checked them equal to 56's stored costs, column stored_matches)."""
    rows = [(int(r["view"]), r["arm"], int(r["candidate"])) for r in csv.DictReader(Path(arms_csv).read_text(encoding="utf-8").splitlines())]
    views = pick_views([v for v, _, _ in rows], cap)
    trees, arms = cls62(rows, views)
    keep = set(views)
    targets: Dict[Tuple[int, str, int], Tuple[str, Any]] = {}
    lines = [ln for ln in Path(scorer_csv).read_text(encoding="utf-8").splitlines() if ln and not ln.startswith("#")]
    for r in csv.DictReader(lines):
        if int(r["view"]) in keep:
            targets[(int(r["view"]), r["arm"], int(r["jitter"]))] = ("counts", (int(r["box_tests"]), int(r["tri_tests"])))
            if r["arm"] == "sah":
                targets[(int(r["view"]), AA_ARM, int(r["jitter"]))] = ("counts", (int(r["box_tests"]), int(r["tri_tests"])))
    return trees, arms, targets, {v: v for v in views}


def read_predictions(path: Path) -> Dict[int, List[Tuple[int, int, str]]]:
    """A nosp_pred_eval tree-mode CSV (`viewId,node,familyId,p0,p1,p2,p3`, axis family only): {view: [(node, axis, t)]}."""
    out: Dict[int, List[Tuple[int, int, str]]] = {}
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        if not line or line.startswith("#"):
            continue
        f = line.split(",")
        if len(f) != 7 or int(f[2]) != 0:
            raise ValueError(f"{path}: not an axis-family tree row: {line!r}")
        out.setdefault(int(f[0]), []).append((int(f[1]), int(float(f[3])), f[4]))
    return out


def load_hyb(score_dir: Path, seed: int, cap: int, arms: Mapping[str, str]):
    """Winners 47/61: `arms` maps this idea's arm names to the record's file stems (h1 -> seed1337_H1, ...). The
    recorded cost is pred_cost of the stem's _views.csv; the default SAH's is sah_cost_rebuilt."""
    pred = {a: read_predictions(Path(score_dir) / f"{stem.format(seed=seed)}.csv") for a, stem in arms.items()}
    common = set.intersection(*(set(p) for p in pred.values()))
    views = pick_views(sorted(common), cap)
    trees, rows = hyb61(pred, views)
    keep = set(views)
    targets: Dict[Tuple[int, str, int], Tuple[str, Any]] = {}
    for a, stem in arms.items():
        with open(Path(score_dir) / f"{stem.format(seed=seed)}_views.csv", newline="", encoding="utf-8") as f:
            for r in csv.DictReader(f):
                v = int(r["view_id"])
                if v not in keep:
                    continue
                if int(r["degenerate"]) == 0:
                    targets[(v, a, 0)] = ("cost", float(r["pred_cost"]))
                targets[(v, BASE_ARM, 0)] = ("cost", float(r["sah_cost_rebuilt"]))
                targets[(v, AA_ARM, 0)] = ("cost", float(r["sah_cost_rebuilt"]))
    return trees, rows, targets, {v: v for v in views}


def load_struct14(sidecar: Path, schema_py: Path, cap: int):
    """Winner 14: the sidecar's node and triangle tests per view for its three binary-tree entrants (ids 3, 1, 2)."""
    spec = importlib.util.spec_from_file_location("x182_nosp_struct_schema", schema_py)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    ds = mod.read_nospstruct(sidecar)
    recs = ds["views"]
    all_views = [int(v) for v in recs["viewIndex"]]
    views = pick_views(all_views, cap)
    keep = set(views)
    trees, arms = struct14(views)
    entrant = {"sah": 3, AA_ARM: 3, "bvh_index": 1, "tinybvh": 2}
    targets: Dict[Tuple[int, str, int], Tuple[str, Any]] = {}
    for rec in recs:
        v = int(rec["viewIndex"])
        if v not in keep:
            continue
        for arm, eid in entrant.items():
            c = rec["costs"][eid]
            targets[(v, arm, 0)] = ("counts", (int(c["nodeTests"]), int(c["triTests"])))
    return trees, arms, targets, {v: v for v in views}


def recorded_81(scores_json: Path) -> Dict[str, Dict[str, float]]:
    """Winner 81's recorded ratios per mesh: CPU time pick / default SAH with its range, and the counted cost ratio."""
    sc = json.loads(Path(scores_json).read_text(encoding="utf-8"))
    return {m: {"time_ratio": float(s["ratio_vs_sah"]), "time_lower": float(s["ci_lower_vs_sah"]),
                "time_upper": float(s["ci_upper_vs_sah"]), "cost_ratio": float(s["counted_ratio_vs_sah"])}
            for m, s in sc.items() if isinstance(s, dict) and "ratio_vs_sah" in s}
