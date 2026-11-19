"""
Idea 95 (the occlusion mesh across mesh sizes): the pure rules of the size tiers. Numbers in, numbers out; numpy only, no
import of another idea. Plan: .ignore/implementation/plan_occlusion_mesh_size_tiers.md (sections 2 and 3).

    GATE, DECLARED, GATE_SPEC     the gate sentence (plan section 2, verbatim), its note and its GateSpec (one row per tier)
    TIERS, tier_of                the three size tiers (name, lowest and highest triangle count, inclusive)
    group_names                   the merged mesh names of a full run (3 per tier) or of a quick run (one pair)
    draw_groups                   the member lists of every merged mesh, from a fixed seed (repeats allowed)
    tier_shortfalls               the tiers with fewer than 3 kept meshes (INCOMPLETE)
    grid_offsets                  each unit-sized member's corner on a grid with no two boxes overlapping
"""
from __future__ import annotations

import math
import sys
from pathlib import Path
from typing import Any, Dict, List, Mapping, NamedTuple, Optional, Sequence, Tuple

import numpy as np

_SHARED = Path(__file__).resolve().parents[2] / "_shared"
if str(_SHARED) not in sys.path:
    sys.path.insert(0, str(_SHARED))

from gate_spec import Criterion, GateSpec  # type: ignore # noqa: E402

# The sentence of plan section 2, verbatim (declared before any code or run; a single line of the plan). One string, split
# across literals only for line length.
GATE = ("for every size tier (T100k: 80k to 150k triangles, T250k: 200k to 300k, T500k: 400k to 600k), on 3 merged meshes "
        "per tier, on idea 89's held-out far cap views (cap_holdout at distance shells 2, 4 and 8), taking each mesh's worst "
        "of 3 seeds: pooled median GPU time on the RTX 3080 of N = 512 repeated draws per timer query of the kept mesh of "
        "idea 89's network arm / that of its exact back-face arm, the median over the tier's meshes < 1, and the upper end "
        "of its 95 % bootstrap CI over whole directions (10000 resamples, seed 20261109), resampled jointly across the "
        "tier's meshes, < 1, with two draws of one mesh never timed back to back. Per tier, a pooled A/A control (the median "
        "over the tier's meshes of two separate uploads of the full mesh) must have a CI half-width of at most 0.5 % and a "
        "ratio within 0.25 % of 1; if it does not, if a tier has fewer than 3 drawn meshes, or if the renderer is not the "
        "RTX 3080, the verdict is INCOMPLETE, recorded BLOCKED. A merged mesh is drawn only when idea 89's rules keep it "
        "(closed share at least 50 %, not demoted for back-face holes).")
DECLARED = ("Gate declared 2026-11-12 by the owner (round 46, multiple choice), before any code or run "
            "(plan_occlusion_mesh_size_tiers.md section 2)")


class Tier(NamedTuple):
    name: str
    lo: int  # inclusive
    hi: int  # inclusive


TIERS: Tuple[Tier, ...] = (Tier("T100k", 80_000, 150_000), Tier("T250k", 200_000, 300_000),
                           Tier("T500k", 400_000, 600_000))
MESHES_PER_TIER = 3
UNITS_EXPECTED = len(TIERS)
MIN_CLOSED_SHARE = 0.5
MERGE_SEED = 20261246
QUICK_TIER = "quick"           # the quick run's one unit: never a size tier, never a verdict
QUICK_NAME = "quick_pair"      # its one merged mesh, the two smallest members

GATE_SPEC = GateSpec(
    quantifier="every", unit="tier",
    criteria=(Criterion("median_ratio_vs_backface", "<", 1.0), Criterion("ci_upper_vs_backface", "<", 1.0)),
    quantifier_phrase="for every size tier",
    min_units=UNITS_EXPECTED,
    model_scored=True,
    baseline="the exact back-face kept mesh of the same entry, drawn in the same rounds on the same cap views, with the two "
             "draws of one mesh never back to back, each timer query holding N = 512 draws (idea 92's tool)",
    notes="one row per size tier (T100k, T250k, T500k): the median over the tier's 3 merged meshes of each mesh's "
          "worst-seed pooled ratio net / back-face, with a percentile CI from resampling the shared cap direction ids "
          "jointly across the tier's meshes (idea 56's draws, 10000, seed 20261109); the tier's pooled A/A control (full_b "
          "/ full, the same statistic) is read before the gate; each mesh's figures, idea 89's hole shares and the "
          "kept-triangle counts are reported, never gated")


def tier_of(triangles: int) -> Optional[str]:
    """The name of the tier whose range holds `triangles` (edges inclusive), or None between and outside the tiers."""
    for tier in TIERS:
        if tier.lo <= int(triangles) <= tier.hi:
            return tier.name
    return None


def group_names(quick: bool = False) -> List[str]:
    """The merged mesh names: T100k_1 .. T500k_3 in tier order for a full run, the one quick pair for a quick run."""
    if quick:
        return [QUICK_NAME]
    return [f"{tier.name}_{k + 1}" for tier in TIERS for k in range(MESHES_PER_TIER)]


def _check_members(members: Mapping[str, Tuple[int, int]]) -> None:
    if len(members) < 2:
        raise ValueError(f"{len(members)} members; the quick pair alone needs two")
    for name, (triangles, closed) in members.items():
        if int(triangles) < 1 or not 0 <= int(closed) <= int(triangles):
            raise ValueError(f"{name}: {closed} closed triangles of {triangles}")


def _one_list(rng: Any, names: Sequence[str], triangles: Mapping[str, int], lo: int, hi: int) -> Optional[List[str]]:
    """Members drawn uniformly among those that still fit under `hi`, until the sum reaches `lo`; None when nothing fits."""
    picked: List[str] = []
    total = 0
    while total < lo:
        fits = [m for m in names if total + triangles[m] <= hi]
        if not fits:
            return None
        member = fits[int(rng.integers(len(fits)))]
        picked.append(member)
        total += triangles[member]
    return picked


def split_members_into_groups(members: Mapping[str, Tuple[int, int]], seed: int, per_tier: int = MESHES_PER_TIER,
                              min_closed_share: float = MIN_CLOSED_SHARE, attempts: int = 1000) -> Dict[str, List[str]]:
    """Group name -> member list for every size tier. Rule 9 keeps random draws in functions named split*: this picks
    which members form a merged mesh, never a measured value. Names are drawn in sorted order from one generator, tier by
    tier, so the lists depend on the seed and the member set only. A list is kept when its triangle count is inside the
    tier, its summed closed share is at least `min_closed_share` and it differs from the tier's earlier lists."""
    _check_members(members)
    names = sorted(members)
    triangles = {m: int(members[m][0]) for m in names}
    rng = np.random.default_rng(int(seed))
    out: Dict[str, List[str]] = {}
    for tier in TIERS:
        seen: set = set()
        for k in range(per_tier):
            for _ in range(attempts):
                picked = _one_list(rng, names, triangles, tier.lo, tier.hi)
                if picked is None:
                    continue
                total = sum(triangles[m] for m in picked)
                closed = sum(int(members[m][1]) for m in picked)
                key = tuple(sorted(picked))
                if closed / total >= min_closed_share and key not in seen:
                    break
            else:
                raise ValueError(f"{tier.name}: no member list found in {attempts} draws")
            seen.add(key)
            out[f"{tier.name}_{k + 1}"] = picked
    return out


def draw_groups(members: Mapping[str, Tuple[int, int]], seed: int = MERGE_SEED) -> Dict[str, Dict[str, Any]]:
    """`members` maps a member name to (triangles, closed triangles), as idea 89's topology.json records them. Returns, per
    merged mesh name, its tier, member list (in grid order; repeats are separate copies), triangle count and closed
    triangles: 3 per size tier, then the quick pair (the two members with the fewest triangles, ties by name)."""
    lists = split_members_into_groups(members, seed)
    smallest = sorted(members, key=lambda m: (int(members[m][0]), m))[:2]
    lists[QUICK_NAME] = smallest
    out: Dict[str, Dict[str, Any]] = {}
    for name, picked in lists.items():
        out[name] = {"tier": QUICK_TIER if name == QUICK_NAME else name.rsplit("_", 1)[0], "members": list(picked),
                     "triangles": sum(int(members[m][0]) for m in picked),
                     "closed_triangles": sum(int(members[m][1]) for m in picked)}
    return out


def tier_shortfalls(tier_by_mesh: Mapping[str, str], kept: Sequence[str], per_tier: int = MESHES_PER_TIER) -> List[str]:
    """One line per size tier with fewer than `per_tier` of `kept` (a full run with any is INCOMPLETE); empty when none."""
    out: List[str] = []
    for tier in TIERS:
        have = sorted(m for m in kept if tier_by_mesh.get(m) == tier.name)
        if len(have) < per_tier:
            out.append(f"{tier.name}: {len(have)} of {per_tier} merged meshes kept ({', '.join(have) or 'none'})")
    return out


def grid_offsets(extents: Any, gap: float = 0.10) -> np.ndarray:
    """(n, 3) corners for boxes of the given (n, 3) extents, on a square grid in x and z (y = 0, the members stand on one
    floor). Every cell is the largest extent plus `gap` times it, so two boxes are at least that gap apart."""
    ext = np.asarray(extents, np.float64)
    if ext.ndim != 2 or ext.shape[1] != 3 or ext.shape[0] < 1 or not np.isfinite(ext).all() or (ext < 0.0).any():
        raise ValueError(f"extents must be (n, 3), finite and not negative; got shape {ext.shape}")
    if gap <= 0.0:
        raise ValueError(f"gap {gap} must be positive")
    largest = float(ext.max())
    if largest <= 0.0:
        raise ValueError("every extent is zero")
    cell = largest * (1.0 + float(gap))
    cols = int(math.ceil(math.sqrt(ext.shape[0])))
    index = np.arange(ext.shape[0])
    out = np.zeros((ext.shape[0], 3), np.float64)
    out[:, 0] = (index % cols) * cell
    out[:, 2] = (index // cols) * cell
    return out
