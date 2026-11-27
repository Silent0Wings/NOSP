"""Idea 217 - pure helpers: splits, the gate's legs, the go rule, the cost limit, the choice of the gated arm, the fallback
rule, the graph network's forward pass and flat file, the oracle's labels, the choice of the one oracle ratio, the
thresholds tried on validation, the time statistic with its range, and the seed lists of the earlier ideas (numpy only;
nothing is run by this file, no tool, no GPU).

Random draws happen only inside functions whose name starts with `split` (repo rule: np.random only in split_* or train_*).
"""
from __future__ import annotations

import math
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

import numpy as np

# Path ids of this idea (idea 214 used 96 to 103, idea 205 used 0 to 95). Half-open ranges [lo, hi).
SPLIT_RANGES: Dict[str, Tuple[int, int]] = {"train": (104, 116), "validation": (116, 124), "held": (124, 140)}
# A quick run (wiring only) has its own ids, above every id of the full run, so it never reads a held path.
QUICK_SPLIT_RANGES: Dict[str, Tuple[int, int]] = {"train": (140, 142), "validation": (142, 144), "held": (144, 146)}
SPLIT_COUNTS: Dict[str, int] = {"train": 12, "validation": 8, "held": 16}  # path ids in each split (shared by its meshes)
SPLIT_MESHES: Dict[str, int] = {"train": 8, "validation": 8, "held": 12}    # meshes in each split (drawn as in the plan)
TOP_NODES = 31          # the top five levels (depth 0 to 4) of the tree: 2**5 - 1 nodes, breadth-first ids
NODE_FEATURES = 12      # per-node inputs (plan section 4)
GNN_MAGIC = 217         # int32 header word of the graph network's flat weights file
GNN_HEADER_WORDS = 4    # magic, features, hidden, rounds
GATE_C_CRITERIA: Tuple[str, ...] = (
    "faster_than_growth",       # time ratio to the growth rule: median below 1 and the range's upper end below 1
    "below_engine_time",        # time ratio to the engine rule: median below 1
    "tree_within_tolerance",    # tree cost: median over meshes at most 1.0 % worse, no mesh more than 3.0 % worse
    "faster_than_tau_drift",    # time ratio to the drift-tuned plain threshold: median and upper end below 1
    "tree_no_worse_than_tau",   # tree cost against the drift-tuned plain threshold: median at most 0.0 % worse
    "aa_control_ok",            # the engine rule timed twice: ratio within 1.5 % and half-width at most 1.5 %
)


# -- splits ----------------------------------------------------------------------------------------------------------

def path_ids(split: str, quick: bool = False) -> List[int]:
    """The path ids of one split, ascending. A quick run has its own ids (QUICK_SPLIT_RANGES), outside 104 to 139, so a
    wiring run never reads a path of the full run. ValueError for an unknown split name."""
    ranges = QUICK_SPLIT_RANGES if quick else SPLIT_RANGES
    if split not in ranges:
        raise ValueError(f"unknown split {split!r}; expected one of {sorted(ranges)}")
    lo, hi = ranges[split]
    return list(range(lo, hi))


def check_quick_splits() -> List[str]:
    """Problems with the quick run's path ids: an id of the full run (104 to 139) or below it, an id in two splits, or a
    split name the full run does not have. Empty when none."""
    problems: List[str] = []
    full = {i for name in SPLIT_RANGES for i in path_ids(name)}
    seen: Dict[int, str] = {}
    if sorted(QUICK_SPLIT_RANGES) != sorted(SPLIT_RANGES):
        problems.append("the quick splits are not the full run's splits")
    for name in QUICK_SPLIT_RANGES:
        ids = path_ids(name, quick=True)
        if not ids:
            problems.append(f"quick {name}: no path id")
        for i in ids:
            if i <= max(full):
                problems.append(f"quick {name}: path id {i} is not above the full run's ids (104 to 139)")
            if i in seen:
                problems.append(f"quick path id {i} is in both {seen[i]} and {name}")
            seen[i] = name
    return problems


def top_all_inner(left: Sequence[int], right: Sequence[int], max_depth: int = 4) -> bool:
    """True when the tree's top is the layout the tool's candidates and the graph network need: every node of depth 0 to
    max_depth exists and is an inner node (31 candidates for depth 4). top_layout alone lets a leaf sit at max_depth; the
    tool does not count a leaf as a candidate, so such a top is not full for it."""
    order, full = top_layout(left, right, max_depth)
    return bool(full and all(int(left[n]) >= 0 and int(right[n]) >= 0 for n in order))


def member_overlap(members: Sequence[str], other: Sequence[str]) -> float:
    """Share of `members` (a list, repeats count) that also sits in `other`, as multisets: 1.0 for identical lists, 0.0
    for disjoint ones. 0.0 for an empty list."""
    mine = [str(m) for m in members]
    if not mine:
        return 0.0
    rest: Dict[str, int] = {}
    for m in other:
        rest[str(m)] = rest.get(str(m), 0) + 1
    common = 0
    for m in mine:
        if rest.get(m, 0) > 0:
            rest[m] -= 1
            common += 1
    return common / float(len(mine))


def tau_table(grid: Sequence[float], time_by_mesh: Any, sah_by_mesh: Any, cap_median: float, cap_mesh: float,
              chosen: Optional[float] = None) -> List[Dict[str, Any]]:
    """Every threshold of the grid with its numbers against the growth rule at 2.5 (time_by_mesh[i][j], sah_by_mesh[i][j]:
    threshold i on mesh j) and a status: 'chosen', 'eligible', or 'rejected: tree' when its tree cost has a median above
    cap_median or a mesh above cap_mesh (or a value that is not finite). Nothing is left out of the table."""
    t = np.asarray(time_by_mesh, np.float64)
    s = np.asarray(sah_by_mesh, np.float64)
    if t.shape != s.shape or t.ndim != 2 or t.shape[0] != len(list(grid)):
        raise ValueError("one row per threshold and one column per mesh are needed")
    rows: List[Dict[str, Any]] = []
    for i, tau in enumerate(grid):
        ok = bool(np.isfinite(s[i]).all() and np.median(s[i]) <= float(cap_median) and s[i].max() <= float(cap_mesh))
        status = "eligible" if ok else "rejected: tree"
        if chosen is not None and ok and float(tau) == float(chosen):
            status = "chosen"
        rows.append({"tau": float(tau), "median_time_ratio": float(np.median(t[i])), "median_sah_ratio": float(np.median(s[i])),
                     "min_sah_ratio": float(s[i].min()), "max_sah_ratio": float(s[i].max()), "status": status})
    return rows


def version_problems(found: Mapping[str, Any], required: Mapping[str, Any]) -> List[str]:
    """One line per library whose version is missing or is not exactly the required one. Empty when all match."""
    out: List[str] = []
    for name, want in required.items():
        got = found.get(name)
        if got is None:
            out.append(f"{name}: not found, {want} is required")
        elif str(got) != str(want):
            out.append(f"{name}: {got} is installed, {want} is required")
    return out


def params_finite(params: Mapping[str, Any]) -> bool:
    """True when every weight of a network is finite: the first layer, every round (w_self, w_parent, w_child, b), the
    output layer and its bias."""
    parts = [params["w_in"], params["b_in"], params["w_out"], [params["b_out"]]]
    for rnd in params["rounds"]:
        parts += [rnd["w_self"], rnd["w_parent"], rnd["w_child"], rnd["b"]]
    return bool(all(np.isfinite(np.asarray(p, np.float64)).all() for p in parts))


def gpu_round_trip_sentence(gpu_batch1_p50_us: Sequence[float], update_us: float) -> str:
    """One sentence comparing the measured GPU round trip of one frame (batch 1, p50, per model) with the measured update
    of the growth rule. It states only what the numbers say."""
    vals = [float(v) for v in gpu_batch1_p50_us if math.isfinite(float(v))]
    upd = float(update_us)
    if not vals or not (math.isfinite(upd) and upd > 0.0):
        return "The GPU round trip for one frame was not measured against the update."
    lo = min(vals)
    if lo > upd:
        return (f"The fastest GPU round trip for one frame ({lo:.0f} us) is {lo / upd:.1f} times the whole update of the "
                f"growth rule ({upd:.2f} us), so the CPU is where this inference belongs.")
    return (f"The fastest GPU round trip for one frame ({lo:.2f} us) is not above the whole update of the growth rule "
            f"({upd:.2f} us); the gated path is still the CPU one inside the tool (the update is CPU work).")


def check_splits(ids_by_split: Optional[Mapping[str, Sequence[int]]] = None) -> List[str]:
    """Problems with the split plan: wrong counts, overlaps between splits, ids outside 104 to 139. Empty when none."""
    plan = {k: path_ids(k) for k in SPLIT_RANGES} if ids_by_split is None else {k: list(v) for k, v in ids_by_split.items()}
    problems: List[str] = []
    seen: Dict[int, str] = {}
    for name, ids in plan.items():
        if len(ids) != len(set(ids)):
            problems.append(f"{name}: repeated path ids")
        if name in SPLIT_COUNTS and len(ids) != SPLIT_COUNTS[name]:
            problems.append(f"{name}: {len(ids)} path ids, expected {SPLIT_COUNTS[name]}")
        for i in ids:
            if i < 104 or i > 139:
                problems.append(f"{name}: path id {i} is outside 104 to 139")
            if i in seen:
                problems.append(f"path id {i} is in both {seen[i]} and {name}")
            seen[i] = name
    return problems


def split_mesh_folds(meshes: Sequence[str], folds: int, seed: int) -> List[List[str]]:
    """Folds by mesh for validation: a seeded shuffle, then round-robin. Every mesh is in exactly one fold."""
    if folds < 1 or folds > len(meshes):
        raise ValueError("folds must be between 1 and the number of meshes")
    rng = np.random.default_rng(int(seed))
    order = [meshes[i] for i in rng.permutation(len(meshes))]
    out: List[List[str]] = [[] for _ in range(folds)]
    for i, m in enumerate(order):
        out[i % folds].append(m)
    return out


def split_bootstrap_draws(n_paths: int, resamples: int, seed: int) -> np.ndarray:
    """Bootstrap resamples over whole paths: (resamples, n_paths) indices."""
    rng = np.random.default_rng(int(seed))
    return rng.integers(0, int(n_paths), size=(int(resamples), int(n_paths)))


# -- ratios, ranges, costs -------------------------------------------------------------------------------------------

def tree_cost_pct(picker_sah: float, growth_sah: float) -> float:
    """Tree cost of the picker against a reference, in percent (positive = worse). nan when the reference is not positive."""
    if not (growth_sah > 0.0):
        return float("nan")
    return 100.0 * (float(picker_sah) / float(growth_sah) - 1.0)


def median_of(values: Sequence[float]) -> float:
    vals = [float(v) for v in values if math.isfinite(float(v))]
    if not vals:
        return float("nan")
    return float(np.median(np.asarray(vals, np.float64)))


def bootstrap_range(per_path_num: np.ndarray, per_path_den: np.ndarray, draws: np.ndarray, level: float = 0.95) -> Tuple[float, float, float]:
    """Pooled ratio sum(num)/sum(den) over paths with its bootstrap range (whole paths). Returns (point, lo, hi)."""
    num = np.asarray(per_path_num, np.float64)
    den = np.asarray(per_path_den, np.float64)
    point = float(num.sum() / den.sum())
    boot = num[draws].sum(axis=1) / den[draws].sum(axis=1)
    alpha = (1.0 - float(level)) / 2.0
    lo, hi = np.quantile(boot, [alpha, 1.0 - alpha])
    return point, float(lo), float(hi)


def predicted_net_saving(share_avoided: float, rebuild_us: float, frame_us: float, infer_us: float) -> float:
    """The count's prediction: the share of rebuilt nodes avoided times the growth rule's rebuild time, minus the picker's
    own measured cost, over the growth rule's frame. A model from measured parts, not a timed result."""
    return (float(share_avoided) * float(rebuild_us) - float(infer_us)) / float(frame_us)


def within_cost_limit(infer_us: float, limit_us: float = 1.5) -> bool:
    return bool(math.isfinite(infer_us) and infer_us <= float(limit_us))


def go_rule(net_saving: float, tree_within: bool, min_saving: float = 0.03) -> bool:
    """The count's go rule (owner accepted, 2026-11-27): the timed run starts only if the predicted net saving is at least
    min_saving of the update and the tree is inside the tolerance on validation."""
    return bool(tree_within and math.isfinite(net_saving) and net_saving >= float(min_saving))


def choose_gated_arm(validation: Mapping[str, Mapping[str, Any]], limit_us: float = 1.5, tree_max_pct: float = 1.0,
                     mesh_max_pct: float = 3.0) -> Optional[str]:
    """The one gated learned arm: the best on validation among the candidates (trees and networks) that fit the cost limit
    and the tree tolerance. Each row has net_saving, infer_us, tree_pct and max_mesh_pct. Ties go to the lower name.
    None when no candidate qualifies (then no arm is gated and the run stops at the count)."""
    ok = []
    for name, row in validation.items():
        if not within_cost_limit(float(row["infer_us"]), limit_us):
            continue
        if not (float(row["tree_pct"]) <= tree_max_pct and float(row["max_mesh_pct"]) <= mesh_max_pct):
            continue
        ok.append((-float(row["net_saving"]), name))
    if not ok:
        return None
    ok = [x for x in ok if math.isfinite(x[0])]
    if not ok:
        return None
    return sorted(ok)[0][1]


def gate_c_row(stats: Mapping[str, float], tree_max_pct: float = 1.0, mesh_max_pct: float = 3.0,
               aa_ratio_max: float = 0.015, aa_half_max: float = 0.015) -> Dict[str, float]:
    """The six legs of gate C as 0/1 values (the owner's pick, 2026-11-27). `stats` holds the medians and upper range ends
    named in the module docstring of run_flow.py: time_vs_growth_med, time_vs_growth_hi, time_vs_engine_med,
    time_vs_tau_med, time_vs_tau_hi, tree_vs_growth_med_pct, tree_vs_growth_max_mesh_pct, tree_vs_tau_med_pct,
    aa_ratio, aa_half_width. A missing or nan value fails its leg."""
    def val(key: str) -> float:
        return float(stats.get(key, float("nan")))

    def below_one(med_key: str, hi_key: Optional[str]) -> bool:
        m = val(med_key)
        ok = math.isfinite(m) and m < 1.0
        if hi_key is not None:
            h = val(hi_key)
            ok = ok and math.isfinite(h) and h < 1.0
        return ok

    tree_med, tree_max = val("tree_vs_growth_med_pct"), val("tree_vs_growth_max_mesh_pct")
    aa_r, aa_h = val("aa_ratio"), val("aa_half_width")
    legs = {
        "faster_than_growth": below_one("time_vs_growth_med", "time_vs_growth_hi"),
        "below_engine_time": below_one("time_vs_engine_med", None),
        "tree_within_tolerance": math.isfinite(tree_med) and tree_med <= tree_max_pct
                                 and math.isfinite(tree_max) and tree_max <= mesh_max_pct,
        "faster_than_tau_drift": below_one("time_vs_tau_med", "time_vs_tau_hi"),
        "tree_no_worse_than_tau": math.isfinite(val("tree_vs_tau_med_pct")) and val("tree_vs_tau_med_pct") <= 0.0,
        "aa_control_ok": math.isfinite(aa_r) and abs(aa_r - 1.0) <= aa_ratio_max
                         and math.isfinite(aa_h) and aa_h <= aa_half_max,
    }
    return {k: (1.0 if legs[k] else 0.0) for k in GATE_C_CRITERIA}


# -- fallbacks and the rule for one candidate node -------------------------------------------------------------------

REBUILD, KEEP = "rebuild", "keep"


def node_decision(area_ratio: float, score: float, tau: float, safety_ratio: float = 6.0,
                  growth_tau: float = 2.5) -> Tuple[str, str]:
    """What the tool does with one candidate node. Returns (decision, reason).
    * safety rule: a node whose area passed safety_ratio times its area at its last rebuild is rebuilt whatever the score says;
    * a non-finite score gives the growth rule's answer (rebuild when the area ratio is above growth_tau);
    * otherwise the picker rebuilds when the score is above tau (the learned score is a predicted log ratio)."""
    if float(area_ratio) > float(safety_ratio):
        return REBUILD, "safety"
    if not math.isfinite(float(score)):
        return (REBUILD if float(area_ratio) > float(growth_tau) else KEEP), "fallback_growth"
    return (REBUILD if float(score) > float(tau) else KEEP), "picker"


# -- the graph network (reference forward, numpy) ---------------------------------------------------------------------

def tree_neighbours(n_nodes: int = TOP_NODES) -> Tuple[np.ndarray, np.ndarray]:
    """Parent index (-1 for the root) and child index matrix (-1 where absent) of the fixed top of the tree, breadth-first
    ids: the children of node i are 2i+1 and 2i+2."""
    parent = np.full(n_nodes, -1, np.int64)
    children = np.full((n_nodes, 2), -1, np.int64)
    for i in range(n_nodes):
        for k, c in enumerate((2 * i + 1, 2 * i + 2)):
            if c < n_nodes:
                children[i, k] = c
                parent[c] = i
    return parent, children


def top_layout(left: Sequence[int], right: Sequence[int], max_depth: int = 4) -> Tuple[List[int], bool]:
    """The nodes of depth at most max_depth of a tree given by its child arrays (idea 184's layout: -1 for no child), in
    breadth-first order from the root (node 0), and whether that top is FULL: exactly 2**(max_depth+1) - 1 nodes, with every
    node at depths below max_depth an inner node. Only a full top has the complete-binary neighbour layout the graph network
    assumes (node i has children 2i+1 and 2i+2 in the list). A tree that is not full gets no network score (growth rule)."""
    order: List[int] = [0]
    depth = {0: 0}
    head = 0
    while head < len(order):
        node = order[head]
        head += 1
        if depth[node] >= max_depth:
            continue
        for c in (int(left[node]), int(right[node])):
            if c >= 0:
                depth[c] = depth[node] + 1
                order.append(c)
    full_count = 2 ** (max_depth + 1) - 1
    if len(order) != full_count:
        return order, False
    inner_ok = all(int(left[n]) >= 0 and int(right[n]) >= 0 for n in order if depth[n] < max_depth)
    return order, inner_ok


def check_seed_overlap(held: Mapping[str, Sequence[int]], earlier: Mapping[str, Sequence[int]]) -> List[str]:
    """Problems when a held seed equals a seed of an earlier idea (earlier: idea name -> its seeds). Empty when none."""
    out: List[str] = []
    for name, seeds in held.items():
        if len(set(seeds)) != len(list(seeds)):
            out.append(f"{name}: repeated seeds")
        for idea, old in earlier.items():
            both = sorted(set(int(s) for s in seeds) & set(int(s) for s in old))
            if both:
                out.append(f"{name} shares seeds {both} with {idea}")
    return out


def gnn_forward(x: np.ndarray, params: Mapping[str, Any]) -> np.ndarray:
    """Scores of the 31 nodes. x (31, 12) float. params: w_in (H, 12), b_in (H,), rounds: list of dicts with w_self (H, H),
    w_parent (H, H), w_child (H, H), b (H,); w_out (H,), b_out (float). Each round: h <- relu(h W_self + h[parent] W_parent
    + mean(h[children]) W_child + b); a root's parent term and a leaf's child term are zero."""
    parent, children = tree_neighbours(int(np.asarray(x).shape[0]))
    h = np.maximum(np.asarray(x, np.float64) @ np.asarray(params["w_in"], np.float64).T + np.asarray(params["b_in"], np.float64), 0.0)
    has_parent = parent >= 0
    cnt = (children >= 0).sum(axis=1)
    for rnd in params["rounds"]:
        hp = np.zeros_like(h)
        hp[has_parent] = h[parent[has_parent]]
        hc = np.zeros_like(h)
        for i in range(h.shape[0]):
            kids = children[i][children[i] >= 0]
            if kids.size:
                hc[i] = h[kids].sum(axis=0) / float(cnt[i])
        h = np.maximum(h @ np.asarray(rnd["w_self"], np.float64).T + hp @ np.asarray(rnd["w_parent"], np.float64).T
                       + hc @ np.asarray(rnd["w_child"], np.float64).T + np.asarray(rnd["b"], np.float64), 0.0)
    return h @ np.asarray(params["w_out"], np.float64) + float(params["b_out"])


def gnn_fold_standardise(params: Mapping[str, Any], mean: Sequence[float], std: Sequence[float]) -> Dict[str, Any]:
    """The same network taking RAW inputs: the training standardisation z = (x - mean) / std is folded into the first
    layer (w_in / std, b_in - w_in @ (mean / std)), so the C++ tool needs no extra step. std must be positive."""
    mu = np.asarray(mean, np.float64).reshape(-1)
    sd = np.asarray(std, np.float64).reshape(-1)
    if (sd <= 0.0).any() or not np.isfinite(sd).all() or not np.isfinite(mu).all():
        raise ValueError("the standard deviations must be positive and finite")
    w = np.asarray(params["w_in"], np.float64)
    if w.shape[1] != mu.size or mu.size != sd.size:
        raise ValueError("mean and std must have one value per input")
    out = dict(params)
    out["w_in"] = w / sd[None, :]
    out["b_in"] = np.asarray(params["b_in"], np.float64) - w @ (mu / sd)
    return out


# -- labels, ratios and choices of the count ----------------------------------------------------------------------------

def choice_labels(log_ratio: Any, parent: Sequence[int], log_r: float) -> Tuple[np.ndarray, np.ndarray]:
    """The oracle's choice per candidate, from the dumped log(refit SAH / fresh-split SAH). log_ratio is (S, n): S states,
    n candidates in the tool's order (a parent comes before its children). Returns (label, mask), both (S, n):
    label 1 where the ratio is above log_r; mask False where an ancestor's ratio is above log_r (the oracle rebuilds the
    ancestor, so this node's answer changes nothing and the row is left out of the fit). On the kept rows the label is
    exactly 'the oracle rebuilds this node as a root'."""
    lr = np.asarray(log_ratio, np.float64)
    par = [int(p) for p in parent]
    if lr.ndim != 2 or lr.shape[1] != len(par):
        raise ValueError("log_ratio must be (states, candidates) with one parent per candidate")
    over = lr > float(log_r)
    covered = np.zeros_like(over)
    for c, p in enumerate(par):
        if p >= c:
            raise ValueError("a parent candidate must come before its children")
        if p >= 0:
            covered[:, c] = covered[:, p] | over[:, p]
    return over.astype(np.float32), ~covered


def choose_r_star(ratios: Sequence[float], nodes_by_mesh: Any, sah_by_mesh: Any) -> Optional[int]:
    """ONE oracle ratio for all meshes (plan section 4). nodes_by_mesh[i][j] and sah_by_mesh[i][j]: rebuilt nodes and tree
    cost of the oracle at ratio i on training mesh j, both over the growth rule's. Among the ratios whose tree is no worse
    than the growth rule on EVERY mesh (sah <= 1), the one that avoids the most rebuilt nodes (lowest median over meshes of
    the node ratio; ties go to the smaller ratio). None when no ratio qualifies."""
    nodes = np.asarray(nodes_by_mesh, np.float64)
    sah = np.asarray(sah_by_mesh, np.float64)
    if nodes.shape != sah.shape or nodes.ndim != 2 or nodes.shape[0] != len(list(ratios)) or nodes.shape[1] < 1:
        raise ValueError("one row per ratio and one column per mesh are needed")
    best: Optional[int] = None
    best_key: Tuple[float, float] = (float("inf"), float("inf"))
    for i, r in enumerate(ratios):
        if not (np.isfinite(sah[i]).all() and np.isfinite(nodes[i]).all()) or (sah[i] > 1.0).any():
            continue
        key = (float(np.median(nodes[i])), float(r))
        if key < best_key:
            best, best_key = i, key
    return best


def neighbour_ratios(ratios: Sequence[float], index: int) -> List[float]:
    """The chosen ratio and one grid step each side (fewer at an edge of the grid), ascending."""
    grid = sorted(float(r) for r in ratios)
    if not 0 <= int(index) < len(grid):
        raise ValueError("index outside the grid")
    return grid[max(0, int(index) - 1): int(index) + 2]


def tau_candidates(scores: Any, quantiles: Sequence[float], natural: float) -> List[float]:
    """The thresholds tried for one model on validation: its natural threshold (0.5 for a 0/1 target fitted by a tree model,
    0 for a logit, log R* for a ratio) and the given quantiles of its validation scores. Distinct, ascending, finite."""
    s = np.asarray(scores, np.float64).reshape(-1)
    s = s[np.isfinite(s)]
    out = {float(natural)}
    if s.size and quantiles:
        out |= {float(v) for v in np.quantile(s, [float(q) for q in quantiles])}
    return sorted(v for v in out if math.isfinite(v))


def avoided_share(nodes: float, growth_nodes: float) -> float:
    """Share of the growth rule's rebuilt nodes an arm does not rebuild (negative when it rebuilds more). nan when the
    growth rule rebuilt nothing."""
    if not (float(growth_nodes) > 0.0):
        return float("nan")
    return 1.0 - float(nodes) / float(growth_nodes)


def usable_picker(roots_by_mesh: Sequence[float], frames_rebuilt_by_mesh: Sequence[float],
                  frames_by_mesh: Sequence[float]) -> bool:
    """The guard before timing (plan section 6): a picker that never rebuilds, or rebuilds on every frame, on any
    validation mesh is not usable."""
    for roots, hit, total in zip(roots_by_mesh, frames_rebuilt_by_mesh, frames_by_mesh):
        if not (float(roots) > 0.0) or float(hit) >= float(total):
            return False
    return len(list(roots_by_mesh)) > 0


def frame_bins(bins: Sequence[Sequence[int]], frames: int) -> List[Tuple[str, int, int]]:
    """(label, first, last) per bin with 0-based inclusive frame indexes, clipped to the run's frames; the config's bins
    are 1-based and inclusive. Bins that start past the last frame are dropped."""
    out: List[Tuple[str, int, int]] = []
    for lo, hi in bins:
        a, b = int(lo) - 1, min(int(hi), int(frames)) - 1
        if a <= b:
            out.append((f"{int(lo)}-{min(int(hi), int(frames))}", a, b))
    return out


def split_bootstrap_mesh_draws(n_meshes: int, resamples: int, seed: int) -> np.ndarray:
    """Bootstrap resamples over whole meshes: (resamples, n_meshes) indices. The seed is offset by 1 from the path draws'."""
    rng = np.random.default_rng(int(seed) + 1)
    return rng.integers(0, int(n_meshes), size=(int(resamples), int(n_meshes)))


def split_subsample(n: int, cap: int, seed: int) -> np.ndarray:
    """Row indexes of a seeded subsample without replacement: all rows when n <= cap, else cap sorted indexes."""
    n, cap = int(n), int(cap)
    if n <= cap:
        return np.arange(n, dtype=np.int64)
    rng = np.random.default_rng(int(seed))
    return np.sort(rng.choice(n, size=cap, replace=False)).astype(np.int64)


def median_ratio_range(num: Any, den: Any, path_draws: Optional[np.ndarray] = None,
                       mesh_draws: Optional[np.ndarray] = None, level: float = 0.95) -> Dict[str, Any]:
    """The gate's time statistic. num and den are (meshes, paths): the time of one run of each path. Per mesh the ratio is
    sum(num) / sum(den) over its paths; the statistic is the median over meshes. With draws: resample b takes the paths
    path_draws[b] (the same for every mesh) and the meshes mesh_draws[b]; (lo, hi) are the quantiles of the resampled medians.
    Returns median, lo, hi, half_width and the per-mesh ratios."""
    a = np.asarray(num, np.float64)
    b = np.asarray(den, np.float64)
    if a.shape != b.shape or a.ndim != 2 or a.size == 0:
        raise ValueError("num and den must be (meshes, paths) and not empty")
    per_mesh = a.sum(axis=1) / b.sum(axis=1)
    out: Dict[str, Any] = {"median": float(np.median(per_mesh)), "per_mesh": [float(v) for v in per_mesh],
                           "lo": float("nan"), "hi": float("nan"), "half_width": float("nan")}
    if path_draws is None or mesh_draws is None:
        return out
    pd, md = np.asarray(path_draws), np.asarray(mesh_draws)
    if pd.shape[0] != md.shape[0]:
        raise ValueError("path and mesh draws must have the same number of resamples")
    meds = np.empty(pd.shape[0])
    for i in range(pd.shape[0]):
        ra = a[:, pd[i]].sum(axis=1) / b[:, pd[i]].sum(axis=1)
        meds[i] = np.median(ra[md[i]])
    alpha = (1.0 - float(level)) / 2.0
    lo, hi = np.quantile(meds, [alpha, 1.0 - alpha])
    out.update(lo=float(lo), hi=float(hi), half_width=float(0.5 * (hi - lo)))
    return out


def earlier_seed_lists(c184: Mapping[str, Any], c95: Mapping[str, Any], c194: Mapping[str, Any], c205: Mapping[str, Any],
                       c214: Mapping[str, Any]) -> Dict[str, List[int]]:
    """Every mesh seed and path seed the earlier ideas used, read from their configs (path p is seeded motion_seed + p in all
    of them). Idea 184's meshes are idea 95's (its merge_seed); idea 184 used path ids 0 to split.paths - 1, idea 194 ids 0
    to split.paths - 1, idea 205 ids 0 to split.paths - 1, idea 214 ids path_id_offset to path_id_offset + paths - 1."""
    def path_seeds(cfg: Mapping[str, Any], first: int, count: int) -> List[int]:
        return [int(cfg["motion_seed"]) + i for i in range(int(first), int(first) + int(count))]

    return {
        "idea 184 mesh seed (idea 95's merge seed)": [int(c95["merge_seed"])],
        "idea 194 mesh seeds": [int(s) for s in c194["fresh_merge_seeds"]],
        "idea 205 mesh seeds": [int(s) for s in list(c205["fresh_merge_seeds"]) + list(c205["calibration_merge_seeds"])],
        "idea 184 path seeds": path_seeds(c184, 0, c184["split"]["paths"]),
        "idea 194 path seeds": path_seeds(c194, 0, c194["split"]["paths"]),
        "idea 205 path seeds": path_seeds(c205, 0, c205["split"]["paths"]),
        "idea 214 path seeds": path_seeds(c214, c214["path_id_offset"], c214["paths"]),
    }


def gnn_flat_size(hidden: int, rounds: int, features: int = NODE_FEATURES) -> int:
    """Number of float32 values after the int32 header of the flat weights file."""
    per_round = 3 * hidden * hidden + hidden
    return hidden * features + hidden + rounds * per_round + hidden + 1


def gnn_pack(params: Mapping[str, Any]) -> Tuple[np.ndarray, np.ndarray]:
    """(int32 header, float32 body) in the order the C++ reader expects: w_in, b_in, then per round w_self, w_parent,
    w_child, b, then w_out, b_out."""
    hidden, features = np.asarray(params["w_in"]).shape
    rounds = len(params["rounds"])
    header = np.array([GNN_MAGIC, features, hidden, rounds], dtype="<i4")
    parts = [np.asarray(params["w_in"], "<f4").reshape(-1), np.asarray(params["b_in"], "<f4").reshape(-1)]
    for rnd in params["rounds"]:
        for key in ("w_self", "w_parent", "w_child"):
            parts.append(np.asarray(rnd[key], "<f4").reshape(-1))
        parts.append(np.asarray(rnd["b"], "<f4").reshape(-1))
    parts += [np.asarray(params["w_out"], "<f4").reshape(-1), np.asarray([params["b_out"]], "<f4")]
    body = np.concatenate(parts).astype("<f4")
    if body.size != gnn_flat_size(hidden, rounds, features):
        raise ValueError("gnn_pack: body size does not match the layout")
    return header, body


def gnn_unpack(header: np.ndarray, body: np.ndarray) -> Dict[str, Any]:
    """The inverse of gnn_pack. ValueError on a wrong magic, a short body or trailing values."""
    h = [int(v) for v in np.asarray(header, np.int64).reshape(-1)]
    if len(h) != GNN_HEADER_WORDS or h[0] != GNN_MAGIC:
        raise ValueError(f"not a graph network file (header {h})")
    _, features, hidden, rounds = h
    body = np.asarray(body, np.float64).reshape(-1)
    if body.size != gnn_flat_size(hidden, rounds, features):
        raise ValueError(f"body has {body.size} values, expected {gnn_flat_size(hidden, rounds, features)}")
    pos = 0

    def take(n: int, shape: Tuple[int, ...]) -> np.ndarray:
        nonlocal pos
        out = body[pos:pos + n].reshape(shape)
        pos += n
        return out

    params: Dict[str, Any] = {"w_in": take(hidden * features, (hidden, features)), "b_in": take(hidden, (hidden,)),
                              "rounds": []}
    for _ in range(rounds):
        params["rounds"].append({"w_self": take(hidden * hidden, (hidden, hidden)),
                                 "w_parent": take(hidden * hidden, (hidden, hidden)),
                                 "w_child": take(hidden * hidden, (hidden, hidden)),
                                 "b": take(hidden, (hidden,))})
    params["w_out"] = take(hidden, (hidden,))
    params["b_out"] = float(take(1, (1,))[0])
    return params
