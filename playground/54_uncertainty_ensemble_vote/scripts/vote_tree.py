"""
Idea 54: the config (configs/ensembles.json), the vote at a node, and the trees built from it.

At each node every member reads the same partial tree, walked by x38_family_tree, so a child's
features and its parent's hidden state both come from the voted parent (plan section 1.1). A member
votes to stop when its leaf head does (RecursivePredictor::StepLevel's reading) and for its argmax
axis otherwise. Stop needs a strict majority. Among the rest the most-voted axis wins, a tie goes to
the higher mean probability and then to the lowest axis, and t is the mean of the agreeing members.

Disagreement is in [0, 1]: the larger of the dissent, (members - largest option's votes) / (members - 1)
over the options stop, x, y, z, and the range of t among the agreeing members. A node at or above the
threshold takes its split from the exact sweep instead, on its own triangles (uev_node_sweep). The
sweep may leave the node a leaf, which is a decision like any other.

Rows, the walk, the step graph, the single model's rollout and the heuristic are idea 47's
(train_hybrid.py), called unchanged.
"""
from __future__ import annotations

import csv
import json
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Dict, List, Mapping, Optional, Sequence, Tuple

import numpy as np

_playground = Path(__file__).resolve().parents[2]
if str(_playground / "_shared") not in sys.path:
    sys.path.insert(0, str(_playground / "_shared"))
# Appended, not inserted: that folder holds a run_flow.py too, and this idea's own must win.
if str(_playground / "47_hybrid_global_local_split" / "scripts") not in sys.path:
    sys.path.append(str(_playground / "47_hybrid_global_local_split" / "scripts"))

import flow_common as fc  # type: ignore # noqa: E402
import train_hybrid as H  # type: ignore # noqa: E402

CONFIG = Path(__file__).resolve().parents[1] / "configs" / "ensembles.json"
SWEEP_TOOL = "uev_node_sweep.exe"
ARMS = ("member", "vote", "vote_sweep", "heuristic")
AXIS_COUNT = 3    # the graph's axis_logits
MIN_MEMBERS, MAX_MEMBERS = 3, 5  # the owner's proposal: "3 to 5 small 09 predictors"


@dataclass(frozen=True)
class Config:
    levels: int
    label_depth: int
    split_seed: int
    calibration_every: int
    ensembles: Mapping[str, Tuple[int, ...]]
    thresholds: Tuple[float, ...]
    max_ratio_vs_members: float
    below_ratio_vs_heuristic: float
    max_sweep_rate: float

    def seeds_of(self, names: Sequence[str]) -> List[int]:
        return [seed for name in names for seed in self.ensembles[name]]


def load_config(path: Path = CONFIG) -> Config:
    raw = json.loads(Path(path).read_text(encoding="utf-8"))
    if tuple(raw["arms"]) != ARMS or raw["gate_arm"] != "vote_sweep":
        raise ValueError(f"{path}: arms {raw['arms']}, gate arm {raw['gate_arm']}: the plan declares {ARMS} and gates vote_sweep")
    levels, label_depth = int(raw["levels"]), int(raw["label_depth"])
    if not 1 <= levels <= label_depth <= 3:
        raise ValueError(f"{path}: levels {levels}, label depth {label_depth}: within what the labeler and "
                         "nosp_pred_eval hold (depth 3, heap nodes 0..6)")
    ensembles = {str(name): tuple(int(s) for s in seeds) for name, seeds in raw["ensembles"].items()}
    every_seed = [seed for seeds in ensembles.values() for seed in seeds]
    if len(set(every_seed)) != len(every_seed):
        raise ValueError(f"{path}: the ensembles share a seed; the plan's ensembles are disjoint")
    if any(not MIN_MEMBERS <= len(seeds) <= MAX_MEMBERS for seeds in ensembles.values()):
        raise ValueError(f"{path}: an ensemble needs {MIN_MEMBERS} to {MAX_MEMBERS} members")
    thresholds = tuple(float(t) for t in raw["thresholds"])
    if not thresholds or list(thresholds) != sorted(set(thresholds)) or thresholds[0] <= 0.0 or thresholds[-1] > 1.0:
        raise ValueError(f"{path}: thresholds {thresholds}: rising, in (0, 1], or a unanimous node would be swept")
    every = int(raw["calibration_every"])
    if every < 2:
        raise ValueError(f"{path}: calibration_every {every} leaves no held-out view to score")
    gate = raw["gate"]
    return Config(levels, label_depth, int(raw["split"]["seed"]), every, ensembles, thresholds, float(gate["max_ratio_vs_members"]),
                  float(gate["below_ratio_vs_heuristic"]), float(gate["max_sweep_rate"]))


def split_heldout(heldout: Sequence[int], every: int) -> Tuple[List[int], List[int]]:
    """(calibration fold, scored views): every `every`-th held-out view by index, and the others.
    Both are held out from training, since a member is surer of a view it has trained on, and
    no scored view can move a threshold."""
    ordered = sorted(int(v) for v in heldout)
    calibration, scored = ordered[::int(every)], [v for i, v in enumerate(ordered) if i % int(every)]
    if not calibration or not scored:
        raise ValueError(f"{len(ordered)} held-out views do not make both folds at every {every}")
    return calibration, scored


# -- the vote ---------------------------------------------------------------------------

@dataclass(frozen=True)
class Vote:
    """One node's vote. axis None: the members stop here."""
    axis: Optional[int]
    t: float
    disagreement: float


def vote_node(logits: np.ndarray, t: np.ndarray, leaf: np.ndarray) -> Vote:
    """One node, one row per member. A single member reads as H.decode_split does."""
    logits, t, leaf = np.asarray(logits, np.float64), np.asarray(t, np.float64), np.asarray(leaf, np.float64)
    if not (np.all(np.isfinite(logits)) and np.all(np.isfinite(t)) and np.all(np.isfinite(leaf))):
        raise ValueError("a step graph emitted a non-finite value")
    members = len(logits)
    stops = leaf >= H.LEAF_THRESHOLD
    axes = np.argmax(logits, axis=1)  # ties to the lowest axis
    votes = np.bincount(axes[~stops], minlength=AXIS_COUNT)
    largest = max(int(stops.sum()), int(votes.max()))
    dissent = (members - largest) / (members - 1) if members > 1 else 0.0
    if 2 * int(stops.sum()) > members:
        return Vote(None, 0.0, float(dissent))

    tied = np.flatnonzero(votes == votes.max())
    if len(tied) > 1:
        shifted = logits[~stops] - np.max(logits[~stops], axis=1, keepdims=True)
        probabilities = np.exp(shifted) / np.sum(np.exp(shifted), axis=1, keepdims=True)
        axis = int(tied[np.argmax(np.mean(probabilities, axis=0)[tied])])  # argmax: ties to the lowest axis
    else:
        axis = int(tied[0])
    agreeing = np.clip(t[~stops & (axes == axis)], 0.0, 1.0)
    spread = float(agreeing.max() - agreeing.min())
    return Vote(axis, float(np.mean(agreeing)), float(max(dissent, spread)))


def vote_level(members: Sequence, records: np.ndarray, frontier: Sequence[int],
               member_us: Optional[List[float]] = None) -> Dict[int, Vote]:
    """Every member runs on the same voted tree, and the frontier's rows are voted on. `member_us`,
    one entry per member, gets each graph's wall time added."""
    logits, ts, leaves = [], [], []
    for index, member in enumerate(members):
        begin = time.perf_counter()
        one_logits, one_t, one_leaf = member.run(records)
        if member_us is not None:
            member_us[index] += (time.perf_counter() - begin) * 1e6
        logits.append(one_logits)
        ts.append(one_t)
        leaves.append(one_leaf)
    return {row: vote_node(np.array([m[row] for m in logits]), np.array([m[row] for m in ts]), np.array([m[row] for m in leaves]))
            for row in frontier}


# -- the sweep --------------------------------------------------------------------------

@dataclass(frozen=True)
class SweepAnswer:
    """uev_node_sweep's line for one node. axis None: the labeler leaves it a leaf."""
    axis: Optional[int]
    t: float
    tri_count: int
    ray_count: int
    micros: float


#: sweep(rows so far, [(view, slot), ...], tag) -> {(view, slot): its answer}.
Sweep = Callable[[Sequence[Sequence[float]], Sequence[Tuple[int, int]], str], Mapping[Tuple[int, int], SweepAnswer]]


def node_sweeper(exe: Path, dataset: Path, work_dir: Path) -> Sweep:
    work_dir.mkdir(parents=True, exist_ok=True)

    def sweep(rows: Sequence[Sequence[float]], requests: Sequence[Tuple[int, int]], tag: str) -> Dict[Tuple[int, int], SweepAnswer]:
        rows_path, requests_path, out = work_dir / f"{tag}_rows.csv", work_dir / f"{tag}_requests.txt", work_dir / f"{tag}_sweep.csv"
        H.write_rows(rows_path, rows)
        requests_path.write_text("".join(f"{int(v)} {int(s)}\n" for v, s in requests), encoding="utf-8")
        fc.run([exe, "--dataset", dataset, "--rows", rows_path, "--requests", requests_path, "--out", out], log=work_dir / f"{tag}.log")
        with open(out, newline="", encoding="utf-8") as f:
            return {(int(r["view"]), int(r["slot"])): SweepAnswer(int(r["axis"]) if int(r["valid"]) else None, float(r["t"]),
                                                                  int(r["tri_count"]), int(r["ray_count"]), float(r["micros"]))
                    for r in csv.DictReader(f)}

    return sweep


# -- the trees --------------------------------------------------------------------------

@dataclass
class VotedTree:
    """One view's tree and how it was made."""
    splits: List[H.Split] = field(default_factory=list)
    decided: int = 0                  # nodes a decision was made at
    swept: int = 0                    # of those, nodes the exact sweep decided
    disagreements: List[float] = field(default_factory=list)  # one per decided node
    member_us: List[float] = field(default_factory=list)      # graph wall time per member, over the tree
    sweep_us: List[float] = field(default_factory=list)       # labeler wall time per swept node


def build_trees(view_ids: Sequence[int], members: Sequence, threshold: Optional[float], sweep: Optional[Sweep], levels: int,
                walk: H.Walk, tag: str) -> Dict[int, VotedTree]:
    """Every view's tree, one walk per level, so each level's vote is the next level's parent.
    threshold None: the vote alone, which never calls the sweep. A refused plane creates no children
    and stays in the rows: nosp_pred_eval counts it as degenerate and builds SAH there."""
    if threshold is not None and sweep is None:
        raise ValueError("a threshold needs a sweep")
    trees = {int(v): VotedTree(member_us=[0.0] * len(members)) for v in view_ids}
    for level in range(int(levels)):
        rows = H.rows_of({v: tree.splits for v, tree in trees.items() if tree.splits})
        walked = walk(rows, list(trees), f"{tag}_level{level}")
        requests: Dict[Tuple[int, int], np.void] = {}
        for view, records in walked.items():
            tree = trees[view]
            frontier = [i for i, rec in enumerate(records) if int(rec["depth"]) == level and not int(rec["refused"])]
            if not frontier:
                continue
            for row, vote in vote_level(members, records, frontier, tree.member_us).items():
                tree.decided += 1
                tree.disagreements.append(vote.disagreement)
                slot = int(records[row]["slot"])
                if threshold is not None and vote.disagreement >= threshold:
                    tree.swept += 1
                    requests[(view, slot)] = records[row]
                elif vote.axis is not None:
                    tree.splits.append(H.Split(slot, vote.axis, vote.t))
        if requests:
            answers = sweep(rows, list(requests), f"{tag}_level{level}")
            for (view, slot), record in requests.items():
                answer = answers[(view, slot)]
                if (answer.tri_count, answer.ray_count) != (int(record["triCount"]), int(record["rayCount"])):
                    raise H.TreeMismatch(f"view {view} slot {slot}: the sweep saw {answer.tri_count} triangles and {answer.ray_count} "
                                         f"rays, the walk {int(record['triCount'])} and {int(record['rayCount'])}")
                trees[view].sweep_us.append(answer.micros)
                if answer.axis is not None:
                    trees[view].splits.append(H.Split(slot, answer.axis, answer.t))
    return trees


def splits_of(trees: Mapping[int, VotedTree]) -> Dict[int, List[H.Split]]:
    return {view: tree.splits for view, tree in trees.items()}


def sweep_rate(trees: Mapping[int, VotedTree]) -> float:
    """Swept nodes / decided nodes, pooled over the views."""
    decided = sum(tree.decided for tree in trees.values())
    return sum(tree.swept for tree in trees.values()) / decided if decided else 0.0


def share_at_or_above(disagreements: Sequence[float], thresholds: Sequence[float]) -> Dict[float, float]:
    """The share of decided nodes each threshold would send to the sweep."""
    values = np.asarray(disagreements, np.float64)
    return {float(t): float(np.mean(values >= t)) if values.size else 0.0 for t in thresholds}


# -- calibration ------------------------------------------------------------------------

@dataclass(frozen=True)
class Trial:
    """One threshold on the calibration fold."""
    threshold: float
    pooled_cost: float
    sweep_rate: float


def select_threshold(trials: Sequence[Trial], max_sweep_rate: float) -> Tuple[Trial, bool]:
    """(the chosen trial, whether it is within the rate). The cheapest within the gate's sweep rate; a
    tie takes the higher threshold, which sweeps less. If none is within it, the highest threshold:
    the rate is then the gate's to refuse on the scored views, not this step's to hide."""
    if not trials:
        raise ValueError("no thresholds tried")
    within = [trial for trial in trials if trial.sweep_rate <= max_sweep_rate]
    if not within:
        return max(trials, key=lambda trial: trial.threshold), False
    return min(within, key=lambda trial: (trial.pooled_cost, -trial.threshold)), True


def mean_member_costs(member_costs: Sequence[Mapping[int, float]]) -> Dict[int, float]:
    """{view: the members' mean cost}, refused unless every member covers exactly the same views."""
    if not member_costs or any(set(one) != set(member_costs[0]) for one in member_costs):
        raise ValueError("the members were not scored on the same views")
    return {view: float(np.mean([one[view] for one in member_costs])) for view in member_costs[0]}


def percentiles_us(values: Sequence[float]) -> Tuple[float, float]:
    """(p50, p99), or zeros for nothing measured."""
    if not len(values):
        return 0.0, 0.0
    return float(np.percentile(values, 50)), float(np.percentile(values, 99))
