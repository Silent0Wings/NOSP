"""
Idea 62: the files around rjr_scorer and the arithmetic of the gate, on measured rows. No tool runs here.

  arms CSV      what the tool counts: per view, the classifier's tree, the SAH tree and the best constant cell
  scorer CSV    what the tool measured: per (view, arm, jitter seed) the counted proxy Ct * box + Ci * tri of
                that tree on that ray grid. Jitter 0 is idea 56's label grid and must reproduce its costs.
  the ratios    per arm, a view's cost is the sum over the gate's jitter seeds (1-4); then idea 56's own CI:
                a percentile bootstrap over whole directions with the same draws for every arm
                (classifier_core.ratio_ci, imported from idea 56's folder and pinned in run_flow.py)
"""
from __future__ import annotations

import csv
import sys
from pathlib import Path
from typing import Any, Dict, List, Mapping, Sequence, Tuple

import numpy as np

_idea56_scripts = Path(__file__).resolve().parents[2] / "56_classifier_vs_sah" / "scripts"
# Last on the path: that folder has a run_flow.py of its own, which must never shadow this idea's.
if str(_idea56_scripts) not in sys.path:
    sys.path.append(str(_idea56_scripts))

import classifier_core as C56  # noqa: E402

ARMS: Tuple[str, ...] = ("classifier", "sah", "constant")
SAH_CANDIDATE = -1  # rjr_scorer's id for the SAH tree
ARMS_HEADER = "view,arm,candidate"
LABEL_JITTER = 0
SCORER_COLUMNS = ("view", "arm", "candidate", "jitter", "degenerate", "box_tests", "tri_tests", "proxy", "stored_cost",
                  "stored_matches", "scorer_matches")

Key = Tuple[int, str, int]  # (view, arm, jitter)


def arms_rows(views: Sequence[int], picks: Sequence[int], constant: int) -> List[Tuple[int, str, int]]:
    """(view, arm, candidate): the classifier arm is its pick on that view, the constant arm the best
    constant cell, the SAH arm the SAH tree. Counting has no order effect, so the order is fixed."""
    if len(views) != len(picks):
        raise ValueError(f"{len(views)} views but {len(picks)} picks")
    rows = []
    for view, pick in zip(views, picks):
        tree = {"classifier": int(pick), "sah": SAH_CANDIDATE, "constant": int(constant)}
        rows += [(int(view), arm, tree[arm]) for arm in ARMS]
    return rows


def write_arms_csv(path: Path, rows: Sequence[Tuple[int, str, int]]) -> None:
    Path(path).write_text(ARMS_HEADER + "\n" + "".join(f"{v},{a},{c}\n" for v, a, c in rows), encoding="utf-8")


def read_scorer_csv(path: Path) -> Tuple[Dict[str, str], List[Dict[str, Any]]]:
    """({key: value} from the '# key=value' lines, rows with numeric columns converted)."""
    header: Dict[str, str] = {}
    body: List[str] = []
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        if line.startswith("#"):
            for token in line[1:].split():
                if "=" in token:
                    key, _, value = token.partition("=")
                    header[key] = value
        elif line.strip():
            body.append(line)
    if not body or tuple(body[0].split(",")) != SCORER_COLUMNS:
        raise ValueError(f"{path}: not an rjr_scorer v1 file")
    rows = []
    for raw in csv.DictReader(body):
        rows.append({"view": int(raw["view"]), "arm": raw["arm"], "candidate": int(raw["candidate"]),
                     "jitter": int(raw["jitter"]), "degenerate": int(raw["degenerate"]),
                     "box_tests": int(raw["box_tests"]), "tri_tests": int(raw["tri_tests"]),
                     "proxy": float(raw["proxy"]), "stored_cost": float(raw["stored_cost"]),
                     "stored_matches": int(raw["stored_matches"]), "scorer_matches": int(raw["scorer_matches"])})
    return header, rows


def scorer_problems(header: Mapping[str, str], rows: Sequence[Mapping[str, Any]], expected: Sequence[Tuple[int, str, int]],
                    jitters: Sequence[int]) -> List[str]:
    """Reasons these rows are not the counts that were asked for. Empty means usable."""
    problems = []
    if header.get("jitter_seeds") != ",".join(str(j) for j in jitters):
        problems.append(f"jitter seeds {header.get('jitter_seeds')!r}, asked for {list(jitters)}")
    want = []
    by_view: Dict[int, List[Tuple[int, str, int]]] = {}
    for v, a, c in expected:
        by_view.setdefault(int(v), []).append((int(v), a, int(c)))
    for v, group in by_view.items():
        for j in jitters:
            want += [(v, a, c, int(j)) for _, a, c in group]
    got = [(r["view"], r["arm"], r["candidate"], r["jitter"]) for r in rows]
    if got != want:
        problems.append(f"{len(got)} rows that are not the {len(want)} (view, arm, candidate, jitter) rows asked for, in order")
        return problems
    for r in rows:
        if not r["scorer_matches"]:
            problems.append(f"view {r['view']} {r['arm']} jitter {r['jitter']}: the counts are not the labeler scorer's")
        if r["jitter"] == LABEL_JITTER and r["stored_matches"] != 1:
            problems.append(f"view {r['view']} {r['arm']}: on the label grid the cost is not the dataset's stored cost")
        if r["arm"] == "sah" and r["degenerate"]:
            problems.append(f"view {r['view']}: the SAH arm is marked degenerate")
        if not (np.isfinite(r["proxy"]) and r["proxy"] > 0.0):
            problems.append(f"view {r['view']} {r['arm']} jitter {r['jitter']}: proxy {r['proxy']} is not a cost")
    return problems


def reference_costs(arms56: Mapping[str, Mapping], split: str, seed: Any, views: Sequence[int]) -> Dict[Tuple[int, str], Tuple[float, int]]:
    """Idea 56's measured proxy per (view, arm) and whether its pick was rejected, from its arms.json."""
    constant = arms56[f"{split}_constant"]["views"]
    classifier = arms56[f"{split}_seed{seed}_classifier"]["views"]
    out: Dict[Tuple[int, str], Tuple[float, int]] = {}
    for v in views:
        c, k = classifier[str(v)], constant[str(v)]
        out[(int(v), "classifier")] = (float(c["cost"]), int(c["degenerate"]))
        out[(int(v), "constant")] = (float(k["cost"]), int(k["degenerate"]))
        out[(int(v), "sah")] = (float(k["sah"]), 0)
    return out


def label_grid_problems(rows: Sequence[Mapping[str, Any]], reference: Mapping[Tuple[int, str], Tuple[float, int]],
                        max_rel_error: float) -> List[str]:
    """Label-grid rows whose proxy or rejected flag is not idea 56's: then the tree is not the tree idea 56
    scored. The tolerance only absorbs the 9 digits arms.json was printed with."""
    problems = []
    for r in rows:
        if r["jitter"] != LABEL_JITTER:
            continue
        key = (int(r["view"]), str(r["arm"]))
        if key not in reference:
            problems.append(f"view {key[0]} {key[1]}: idea 56 has no cost for it")
            continue
        cost, degenerate = reference[key]
        if int(r["degenerate"]) != degenerate:
            problems.append(f"view {key[0]} {key[1]}: rejected {r['degenerate']} here, {degenerate} in idea 56")
        if not cost > 0.0 or abs(float(r["proxy"]) - cost) / cost > max_rel_error:
            problems.append(f"view {key[0]} {key[1]}: proxy {r['proxy']!r}, idea 56 measured {cost!r}")
    return problems


def pooled_costs(rows: Sequence[Mapping[str, Any]], views: Sequence[int], jitters: Sequence[int]) -> Dict[str, np.ndarray]:
    """Per arm, each view's cost summed over `jitters`, in `views` order. Every (view, arm, jitter) once."""
    table: Dict[Key, float] = {}
    for r in rows:
        key = (int(r["view"]), str(r["arm"]), int(r["jitter"]))
        if key in table:
            raise ValueError(f"view {key[0]} {key[1]} jitter {key[2]} counted twice")
        table[key] = float(r["proxy"])
    return {arm: np.array([sum(table[(int(v), arm, int(j))] for j in jitters) for v in views], np.float64) for arm in ARMS}


def bootstrap_draws(views: Sequence[int], directions: int, resamples: int, seed: int) -> np.ndarray:
    """Idea 56's draws: whole directions, with replacement, one set for every seed and arm."""
    return C56.split_bootstrap_draws(len(np.unique(C56.direction_ids(np.asarray(views), directions))), resamples, seed)


def measure_seed(rows: Sequence[Mapping[str, Any]], views: Sequence[int], directions: int, jitters: Sequence[int], *,
                 draws: np.ndarray, level: float) -> Dict[str, Any]:
    """Every ratio of one seed on the gate's grids (and, reported, on the label grid). Nothing chooses anything."""
    order = sorted(int(v) for v in views)
    dirs = C56.direction_ids(np.array(order, np.int64), directions)
    cost = pooled_costs(rows, order, jitters)
    label = pooled_costs(rows, order, [LABEL_JITTER])
    per_grid = {int(j): C56.pooled_ratio(*(pooled_costs(rows, order, [j])[a] for a in ("classifier", "sah"))) for j in jitters}
    return {
        "views": len(order), "directions": int(draws.shape[1]),
        "vs_sah": C56.ratio_ci(cost["classifier"], cost["sah"], dirs, draws, level),
        "vs_constant": C56.ratio_ci(cost["classifier"], cost["constant"], dirs, draws, level),
        "constant_vs_sah": C56.ratio_ci(cost["constant"], cost["sah"], dirs, draws, level),
        "label_vs_sah": C56.pooled_ratio(label["classifier"], label["sah"]),
        "label_vs_constant": C56.pooled_ratio(label["classifier"], label["constant"]),
        "vs_sah_per_grid": per_grid,
        "rejected_picks": int(sum(int(r["degenerate"]) for r in rows if r["arm"] == "classifier" and r["jitter"] == jitters[0])),
    }


def gate_rows(measured: Mapping[str, Mapping[str, Any]], seeds: Sequence[Any]) -> List[Dict[str, Any]]:
    """One row per seed. A seed with no measurement gets no row, so the gate counts it missing."""
    rows = []
    for seed in seeds:
        if str(seed) not in measured:
            continue
        point, _, upper = measured[str(seed)]["vs_sah"]
        rows.append({"unit": str(seed), "ratio_vs_sah": point, "ratio_vs_sah_ci_upper": upper,
                     "ratio_vs_constant_ci_upper": measured[str(seed)]["vs_constant"][2]})
    return rows
