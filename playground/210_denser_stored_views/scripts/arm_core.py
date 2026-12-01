"""
Idea 210: the arithmetic of the variant gate. Pure numpy: the arms file rows, the per-view totals (traversal time from
idea 80's tool plus the measured pick or lookup time), the pooled medians, the bootstrap over whole test directions,
the rejected-plane check and the gate text. No tool, no scikit-learn, no file access.

Plan: this folder's README. Winner 81's arm is idea 75's kNN on the level-13 store; the denser-table arm is idea 208's
refit kNN on the level-9 store; the forest arm is idea 207's random forest at level 9.
"""
from __future__ import annotations

from typing import Any, Dict, List, Mapping, Sequence, Tuple

import numpy as np

SAH_TREE = -2  # the tool's default SAH tree, as idea 77 and idea 80 name it
PLAIN_TREE = -1  # the plain bvh-index tree, as idea 77 and idea 80 name it
ARMS: Tuple[str, ...] = ("sah", "sah_b", "plain", "w81", "dense", "forest")
SAH_ARMS: Tuple[str, ...] = ("sah", "sah_b")  # both on the SAH tree (one tree object, traced twice)
NO_PICK_ARMS: Tuple[str, ...] = ("sah", "sah_b", "plain")  # fixed trees: never rejected, no pick time
PICK_ARMS: Tuple[str, ...] = ("w81", "dense", "forest")  # each takes its own plane from the picks
PLANES = 153

GATE = ("variant gate, faster or equal: for every mesh of winner 81's gate that idea 208 stored a denser view set for "
        "(three of its 26 meshes), on the held-out test views of idea 208: the denser-table "
        "arm's pooled median time ratio against winner 81's arm is at most 1.015, and the upper end of its 95 % bootstrap "
        "range over whole test directions is at most 1.015. Each arm's time counts its pick or lookup time inside the "
        "timed number. The forest arm is judged with the same function and reported. The A/A pair (two copies of the "
        "default SAH tree, sah_b over sah) is checked as validity. Store size and store build time "
        "are measured and stated, not criteria.")

DECLARED = ("Fixed before any run (README, configs/denser.json). The variant gate is faster or equal with a 1.5 % "
            "allowance. Validity: the pins match, the tool's rejected planes equal the stored costs, the A/A pair "
            "(sah_b over sah) is clean, and the refit picks equal the stored picks.")


def arm_rows(views: Sequence[int], picks: Mapping[str, Sequence[int]], order_arm: str = "w81") -> List[Tuple[int, str, int]]:
    """(view, arm, tree) lines for idea 80's tool, the arms of one view consecutive: sah and sah_b on the SAH tree (-2),
    plain on plain bvh-index (-1), then w81, dense and forest on their picked planes. `picks` holds PICK_ARMS only. The
    tool's own rule keeps any two arms of one tree apart in its order, also across rounds (checked by its header), so the
    order here is only a tree-building order: the views are sorted by the w81 plane first. Every pick must be a plane
    0..152. With six arms, three equal picks plus SAH, SAH and plain, a valid order exists."""
    n = len(views)
    for arm in PICK_ARMS:
        if len(picks[arm]) != n:
            raise ValueError(f"arm {arm}: {len(picks[arm])} picks for {n} views")
        for p in picks[arm]:
            if not 0 <= int(p) < PLANES:
                raise ValueError(f"arm {arm}: pick {p} is not a plane 0..{PLANES - 1}")
    order = sorted(range(n), key=lambda i: (int(picks[order_arm][i]), int(views[i])))
    rows: List[Tuple[int, str, int]] = []
    for i in order:
        v = int(views[i])
        rows += [(v, "sah", SAH_TREE), (v, "sah_b", SAH_TREE), (v, "plain", PLAIN_TREE)]
        rows += [(v, arm, int(picks[arm][i])) for arm in PICK_ARMS]
    return rows


def rejected_flags(joined: np.ndarray, views: Sequence[int], picks: Sequence[int]) -> np.ndarray:
    """A pick is rejected when idea 188's counted cost for it is not finite, the same rule idea 81 checks against the tool."""
    v = np.asarray(views, np.int64)
    p = np.asarray(picks, np.int64)
    return ~np.isfinite(np.asarray(joined, np.float64)[v, p])


def total_ns(median_ns: Sequence[float], pick_ns: float) -> np.ndarray:
    """Per-view time of one arm: the tool's median traversal time for the view plus the arm's pick or lookup time per view
    (the same value for every view of the arm, measured in its own stage)."""
    return np.asarray(median_ns, np.float64) + float(pick_ns)


def pooled_median(values: Sequence[float]) -> float:
    return float(np.median(np.asarray(values, np.float64)))


def pooled_ratio(num: Sequence[float], den: Sequence[float]) -> float:
    return pooled_median(num) / pooled_median(den)


def split_bootstrap_draws(clusters: int, resamples: int, seed: int) -> np.ndarray:
    """Seeded index draws of the direction bootstrap (resamples x clusters), as in idea 56. The only random draws here."""
    rng = np.random.default_rng(int(seed))
    return rng.integers(0, int(clusters), size=(int(resamples), int(clusters)))


def bootstrap_ratio(num: Sequence[float], den: Sequence[float], groups: Sequence[int], resamples: int, seed: int,
                    low_pct: float = 2.5, high_pct: float = 97.5) -> Tuple[float, float, float]:
    """Point ratio of pooled medians, and its percentile range from resampling whole directions with replacement. The
    same resampled views are used for both arms, so the pairing of the views is kept."""
    a = np.asarray(num, np.float64)
    b = np.asarray(den, np.float64)
    g = np.asarray(groups, np.int64)
    if not (len(a) == len(b) == len(g)):
        raise ValueError("num, den and groups must have one entry per view")
    point = pooled_ratio(a, b)
    uniq = np.unique(g)
    members = [np.flatnonzero(g == d) for d in uniq]
    draws = split_bootstrap_draws(len(uniq), int(resamples), int(seed))
    out = np.empty(int(resamples), np.float64)
    for r in range(int(resamples)):
        sel = np.concatenate([members[k] for k in draws[r]])
        out[r] = np.median(a[sel]) / np.median(b[sel])
    lo, hi = np.percentile(out, [low_pct, high_pct])
    return point, float(lo), float(hi)


def gate_row(mesh: str, dense: Mapping[str, float], forest: Mapping[str, float], aa: Mapping[str, float],
             vs_sah: Mapping[str, float]) -> Dict[str, Any]:
    """One unit row for GateSpec: the denser-table arm against winner 81's arm (gated), the forest arm and the A/A pair
    sah_b over sah (reported; the pair is checked separately as validity). Each mapping has point, lo and hi, except
    vs_sah, which holds the point ratio of plain, w81, dense and forest against the default SAH tree (reported only)."""
    return {"unit": mesh,
            "ratio_vs_w81": float(dense["point"]), "ci_upper_vs_w81": float(dense["hi"]),
            "ci_lower_vs_w81": float(dense["lo"]),
            "forest_ratio_vs_w81": float(forest["point"]), "forest_ci_upper_vs_w81": float(forest["hi"]),
            "aa_ratio": float(aa["point"]), "aa_lower": float(aa["lo"]), "aa_upper": float(aa["hi"]),
            "plain_vs_sah": float(vs_sah["plain"]), "w81_vs_sah": float(vs_sah["w81"]),
            "dense_vs_sah": float(vs_sah["dense"]), "forest_vs_sah": float(vs_sah["forest"])}


def store_summary(levels: Mapping[str, Mapping[str, Any]], baseline: str, denser: str) -> Dict[str, float]:
    """Store size and growth from idea 208's stored state, read by the flow: bytes of the kNN table at both levels and the
    extra views stored at the denser level. Forest size is the node count of its stored setting (the model itself is not
    stored in idea 208)."""
    base, dense = levels[baseline], levels[denser]
    return {"table_bytes_baseline": float(base["table_bytes"]), "table_bytes_denser": float(dense["table_bytes"]),
            "table_bytes_ratio": float(dense["table_bytes"]) / float(base["table_bytes"]),
            "extra_views_denser": float(dense["extra_views"]),
            "stored_rows_denser": float(dense["stored_rows_refit_all"])}


def shares(seconds_by_part: Mapping[str, float]) -> Dict[str, float]:
    """Share of the total for each part, in percent."""
    total = float(sum(seconds_by_part.values()))
    if total <= 0:
        return {k: 0.0 for k in seconds_by_part}
    return {k: 100.0 * float(v) / total for k, v in seconds_by_part.items()}
