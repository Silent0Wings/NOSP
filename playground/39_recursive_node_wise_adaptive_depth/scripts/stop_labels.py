"""
Idea 39: stop labels from measured whole-view cost (plan Stage 2, Item 1).

A shape is a rooted subtree of a view's deep label tree, written as a bitmask over heap nodes
0..14. x39_adaptive_tree collapse traces the whole view once per shape, with every node outside
it left to SAH, so a label never comes from summing per-node costs. The cheapest shape within a
split budget is the oracle stop policy. Enumerating shapes covers the plan's "each subtree
collapsed", and the interactions between collapses that a single-collapse table would miss.

The replay turns one oracle shape into the decisions the model is trained on: which nodes are
on the frontier at each step, with how much budget left, and which of them the oracle splits.
"""
from __future__ import annotations

import csv
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Sequence, Tuple

Table = Dict[int, Dict[int, float]]  # view -> heap mask -> measured whole-view cost


def children(slot: int) -> Tuple[int, int]:
    return 2 * slot + 1, 2 * slot + 2


def popcount(mask: int) -> int:
    return bin(mask).count("1")


def slots_of(mask: int) -> List[int]:
    """Set heap nodes, lowest first: a parent always precedes its children."""
    return [s for s in range(mask.bit_length()) if (mask >> s) & 1]


def frontier_of(mask: int, max_levels: int) -> List[int]:
    """The nodes a rooted shape could split next, lowest first. Nodes of the last level have no
    children to decide: heap nodes end at 2^levels - 2."""
    limit = (1 << max_levels) - 1
    if mask == 0:
        return [0]
    out = [c for s in slots_of(mask) for c in children(s) if c < limit and not (mask >> c) & 1]
    return sorted(out)


def enumerate_masks(max_levels: int, max_splits: int) -> List[int]:
    """Every rooted shape of at most `max_splits` splits in `max_levels` levels, the empty one
    (SAH alone) included, in ascending order."""
    seen = {0}
    layer = [0]
    for _ in range(int(max_splits)):
        layer = sorted({m | (1 << f) for m in layer for f in frontier_of(m, max_levels)})
        seen.update(layer)
    return sorted(seen)


def full_mask(levels: int) -> int:
    """The fixed-depth shape: every node of the first `levels` levels."""
    return (1 << ((1 << levels) - 1)) - 1


def write_masks(path: Path, masks: Sequence[int]) -> None:
    Path(path).write_text("".join(f"{m}\n" for m in masks), encoding="utf-8")


def read_table(path: Path) -> Table:
    table: Table = {}
    with open(path, newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            table.setdefault(int(row["view"]), {})[int(row["mask"])] = float(row["cost"])
    return table


def oracle_mask(costs: Dict[int, float], max_splits: int) -> int:
    """The cheapest shape within the budget. Ties take fewer splits, then the lower mask, so a
    mask naming nodes the view's tree does not have (it costs the same as the tree it really
    is) never wins over that tree."""
    allowed = [m for m in costs if popcount(m) <= max_splits]
    if not allowed:
        raise ValueError(f"no shape of at most {max_splits} splits in the table")
    return min(allowed, key=lambda m: (costs[m], popcount(m), m))


def oracle_gain_pct(table: Table, view_ids: Sequence[int], max_splits: int, fixed: int) -> float:
    """The pre-check: pooled gain of the oracle stop policy over the fixed-depth shape, in %."""
    base = sum(table[v][fixed] for v in view_ids)
    best = sum(table[v][oracle_mask(table[v], max_splits)] for v in view_ids)
    return 100.0 * (1.0 - best / base)


@dataclass(frozen=True)
class Decision:
    """One step of the replay: `decided` are split with the budgets they were decided at, every
    node of `frontier` is up for a decision with `remaining` splits left, and the oracle splits
    those in `split`."""
    decided: Tuple[int, ...]
    decided_budgets: Tuple[int, ...]
    frontier: Tuple[int, ...]
    remaining: int
    split: Tuple[int, ...]


def replay(mask: int, max_splits: int, max_levels: int) -> List[Decision]:
    """The steps that build `mask` top-down. The order among the oracle's own splits is a choice
    (lowest heap node first): the cost table says which shape wins, not in what order to build
    it. The last step, when budget is left, is the one where the oracle stops everywhere."""
    if popcount(mask) > max_splits:
        raise ValueError(f"mask {mask} holds {popcount(mask)} splits, over the budget of {max_splits}")
    steps: List[Decision] = []
    built = 0
    decided: List[int] = []
    budgets: List[int] = []
    for k, slot in enumerate([*slots_of(mask), None]):
        remaining = max_splits - k
        if remaining <= 0:
            break
        frontier = frontier_of(built, max_levels)
        if frontier:
            steps.append(Decision(tuple(decided), tuple(budgets), tuple(frontier), remaining,
                                  tuple(f for f in frontier if (mask >> f) & 1)))
        if slot is None:
            break
        decided.append(slot)
        budgets.append(remaining)
        built |= 1 << slot
    return steps
